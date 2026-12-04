"""Ethereum node telemetry simulator (digital twin of a Geth execution node).

Each episode is a 15-minute trace (90 windows of 10 s). It contains a normal
phase and, optionally, one event: an attack (eclipse, P2P DoS, RPC flood) or a
benign operational anomaly (restart, network degradation, legit tx burst,
indexer backfill, honest churn). Benign anomalies are what make false
positives possible: they look abnormal to a detector but are not attacks.

Two families of signals are produced per window:
  * ML_FEATURES          passive monitoring stream (Prometheus-like metrics)
  * EVIDENCE_OBSERVABLES deep observables only reachable through active
                         confirmation tools (peer audit, reference nodes,
                         packet capture, RPC proxy logs, external probes)

Orders of magnitude follow a Geth full node with default --maxpeers 50 and
12 s slots. They are documented in the report (section "Plateforme").
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C


def _ar1(rng, n, mu, sigma, phi=0.6):
    """Auto-correlated Gaussian noise around mu (AR(1) process)."""
    e = np.zeros(n)
    eps = rng.normal(0, sigma * np.sqrt(1 - phi ** 2), n)
    e[0] = rng.normal(0, sigma)
    for i in range(1, n):
        e[i] = phi * e[i - 1] + eps[i]
    return mu + e


def _envelope(n, start, end, ramp=3, tau=2.0):
    """0 before the event, ramps to 1, plateau, exponential decay after."""
    r = np.zeros(n)
    if start is None:
        return r
    for t in range(n):
        if start <= t < end:
            r[t] = min(1.0, (t - start + 1) / ramp)
        elif t >= end:
            r[t] = np.exp(-(t - end + 1) / tau)
    return r


def _baseline(rng, n):
    cpu_base = rng.uniform(18, 30)
    mem_base = rng.uniform(40, 50)
    rpc_base = rng.uniform(10, 30)
    d = {
        "peer_count": _ar1(rng, n, 48, 1.2),
        "inbound_ratio": _ar1(rng, n, 0.35, 0.04),
        "peer_churn": rng.poisson(1.5, n).astype(float),
        "dial_failures": rng.poisson(3, n).astype(float),
        "p2p_msg_rate": _ar1(rng, n, 900, 90),
        "p2p_ingress_kbps": _ar1(rng, n, 1500, 150),
        "tx_announce_rate": _ar1(rng, n, 600, 70),
        "getheaders_rate": _ar1(rng, n, 15, 4),
        "cpu_pct": _ar1(rng, n, cpu_base, 4),
        "mem_pct": _ar1(rng, n, mem_base, 1.5, phi=0.9),
        "tcp_conns": _ar1(rng, n, 60, 4),
        "rpc_rate": _ar1(rng, n, rpc_base, 4),
        "rpc_latency_p95_ms": _ar1(rng, n, 40, 7),
        "rpc_error_rate": np.abs(rng.normal(0.005, 0.003, n)),
        "rpc_heavy_ratio": _ar1(rng, n, 0.10, 0.03),
        # deep observables
        "obs_unique_subnet_ratio": _ar1(rng, n, 0.90, 0.03),
        "obs_top_subnet_share": _ar1(rng, n, 0.06, 0.02),
        "obs_known_peer_share": _ar1(rng, n, 0.85, 0.04),
        "obs_head_lag_blocks": rng.poisson(0.15, n).astype(float),
        "obs_block_age_s": np.clip(rng.normal(6, 3.5, n), 0, None),
        "obs_block_import_ms": _ar1(rng, n, 150, 35),
        "obs_top_src_ip_share": _ar1(rng, n, 0.05, 0.015),
        "obs_dominant_msg_share": _ar1(rng, n, 0.65, 0.04),
        "obs_getheaders_share": np.abs(_ar1(rng, n, 0.015, 0.005)),
        "obs_probe_latency_ms": _ar1(rng, n, 30, 6),
        "obs_probe_fail_rate": rng.binomial(20, 0.002, n) / 20.0,
        "obs_rpc_top_client_share": _ar1(rng, n, 0.30, 0.06),
        "obs_rpc_known_client_share": _ar1(rng, n, 0.90, 0.04),
    }
    return d


# --------------------------------------------------------------------------
# Scenario effects. r = envelope (0..1), s = intensity (0..1)
# --------------------------------------------------------------------------
def _eclipse(d, rng, r, s, start, end):
    n = len(r)
    t = np.arange(n)
    takeover = (t >= start) & (t < start + 5)
    # attacker infrastructure: 1.0 = few subnets (easy to see), 0.3 = botnet spread
    # over many /24 subnets, which hides the subnet-concentration evidence
    div = rng.uniform(0.3, 1.0)
    d["peer_churn"] = d["peer_churn"] * (1 - 0.7 * r) + takeover * rng.poisson(10 * s, n)
    d["inbound_ratio"] += 0.45 * s * r
    d["p2p_msg_rate"] *= (1 - 0.35 * s * r)
    d["p2p_ingress_kbps"] *= (1 - 0.30 * s * r)
    d["tx_announce_rate"] *= (1 - 0.45 * s * r)
    d["dial_failures"] += rng.poisson(4 * s * r)
    d["cpu_pct"] *= (1 - 0.10 * s * r)
    d["obs_unique_subnet_ratio"] -= 0.70 * s * r * div
    d["obs_top_subnet_share"] += 0.65 * s * r * div
    d["obs_known_peer_share"] *= (1 - 0.85 * s * r)
    d["obs_top_src_ip_share"] += 0.55 * s * r * div
    # attacker withholds blocks: victim's head lags behind reference nodes
    growth = 0.83 * s ** 2
    lag = np.zeros(n)
    for i in range(n):
        if start + 3 <= i < end:
            lag[i] = lag[i - 1] + growth
        elif i >= end:
            lag[i] = max(0.0, lag[i - 1] - 3)
    d["obs_head_lag_blocks"] += np.floor(lag)
    d["obs_block_age_s"] += 8 * np.floor(lag)
    return "concentrated" if div >= 0.6 else "distributed"


def _p2p_dos(d, rng, r, s, start, end):
    n = len(r)
    variant = rng.choice(["announce", "getheaders"])
    distributed = rng.random() < 0.3
    d["p2p_msg_rate"] *= (1 + 7 * s * r)
    d["p2p_ingress_kbps"] *= (1 + 9 * s * r)
    if variant == "announce":
        d["tx_announce_rate"] *= (1 + 10 * s * r)
        d["obs_dominant_msg_share"] += 0.30 * s * r
    else:
        d["getheaders_rate"] += 250 * s * r
        d["obs_getheaders_share"] += 0.35 * s * r
        d["obs_dominant_msg_share"] = np.maximum(
            d["obs_dominant_msg_share"] * (1 - 0.35 * s * r), d["obs_getheaders_share"])
    d["cpu_pct"] += 50 * s * r
    d["mem_pct"] += 18 * s * r
    d["tcp_conns"] += 25 * s * r
    d["peer_count"] -= 8 * s * r
    d["peer_churn"] += rng.poisson(3 * s * r)
    d["rpc_latency_p95_ms"] *= (1 + 1.5 * s * r)
    d["rpc_error_rate"] += 0.01 * s * r
    d["obs_block_import_ms"] *= (1 + 3 * s * r)
    d["obs_head_lag_blocks"] += rng.poisson(1.5 * s * r)
    d["obs_block_age_s"] += 10 * s * r
    d["obs_top_src_ip_share"] += (0.10 if distributed else 0.55) * s * r
    d["obs_probe_latency_ms"] *= (1 + 4 * s * r)
    d["obs_probe_fail_rate"] = np.maximum(
        d["obs_probe_fail_rate"], rng.binomial(20, np.clip(0.12 * s * r, 0, 1)) / 20.0)
    return f"{variant}-distributed" if distributed else str(variant)


def _rpc_flood(d, rng, r, s, start, end):
    variant = rng.choice(["heavy", "light"])
    rotating = rng.random() < 0.3
    if variant == "heavy":       # eth_getLogs / debug_trace* abuse
        d["rpc_rate"] *= (1 + 25 * s * r)
        d["rpc_heavy_ratio"] += 0.65 * s * r
        d["rpc_latency_p95_ms"] *= (1 + 16 * s * r)
    else:                        # eth_blockNumber / eth_call spam
        d["rpc_rate"] *= (1 + 50 * s * r)
        d["rpc_latency_p95_ms"] *= (1 + 9 * s * r)
    d["rpc_error_rate"] += 0.18 * s * r
    d["cpu_pct"] += 45 * s * r
    d["mem_pct"] += 14 * s * r
    d["tcp_conns"] += 90 * s * r
    d["obs_rpc_top_client_share"] += (0.15 if rotating else 0.60) * s * r
    d["obs_rpc_known_client_share"] *= (1 - 0.80 * s * r)
    d["obs_probe_latency_ms"] *= (1 + 10 * s * r)
    d["obs_probe_fail_rate"] = np.maximum(
        d["obs_probe_fail_rate"], rng.binomial(20, np.clip(0.30 * s * r, 0, 1)) / 20.0)
    d["obs_block_import_ms"] *= (1 + 1.2 * s * r)
    d["obs_head_lag_blocks"] += rng.poisson(0.6 * s * r)
    return f"{variant}-rotating" if rotating else str(variant)


def _node_restart(d, rng, r, s, start, end):
    n = len(r)
    down = int(rng.integers(1, 3))
    recon = np.zeros(n)                      # 0 = no peers, 1 = fully reconnected
    for i in range(n):
        if i < start:
            recon[i] = 1
        elif i < start + down:
            recon[i] = 0
        else:
            recon[i] = min(1.0, 0.1 + (i - start - down + 1) / 8)
    after = np.arange(n) >= start + down
    decay = np.where(after, np.exp(-(np.arange(n) - start - down) / 2.5), 0)
    downtime = (np.arange(n) >= start) & (np.arange(n) < start + down)
    prev = d["peer_count"].copy()
    d["peer_count"] = prev * recon
    gain = np.clip(np.diff(d["peer_count"], prepend=d["peer_count"][0]), 0, None)
    d["peer_churn"] += np.round(gain) + downtime * 30
    d["inbound_ratio"] = np.where(after & (recon < 1), 0.08 + 0.27 * recon, d["inbound_ratio"])
    d["inbound_ratio"] = np.where(downtime, 0, d["inbound_ratio"])
    for f in ["p2p_msg_rate", "p2p_ingress_kbps", "tx_announce_rate"]:
        d[f] *= recon
    d["getheaders_rate"] += 80 * decay
    d["dial_failures"] += rng.poisson(10 * np.where(after, recon < 1, 0))
    d["cpu_pct"] = np.where(downtime, 2, d["cpu_pct"] + 50 * decay)
    d["mem_pct"] += 10 * decay
    d["rpc_error_rate"] = np.where(downtime, 1.0, d["rpc_error_rate"])
    d["rpc_rate"] = np.where(downtime, 0, d["rpc_rate"])
    d["rpc_latency_p95_ms"] *= (1 + 1.0 * decay)
    # deep observables: honest reconnection, node catching up
    missed = down * 10 / 12 + 2
    lag = np.where(after, np.maximum(0, missed - 2 * (np.arange(n) - start - down)), 0)
    lag = np.where(downtime, missed, lag)
    d["obs_head_lag_blocks"] += np.ceil(lag)
    d["obs_block_age_s"] += np.where(downtime, 15, 0) + 5 * decay
    d["obs_block_import_ms"] *= (1 + 1.0 * decay)
    d["obs_known_peer_share"] = np.minimum(0.98, d["obs_known_peer_share"] + 0.05 * (recon < 1))
    d["obs_probe_fail_rate"] = np.where(downtime, 1.0, d["obs_probe_fail_rate"])
    d["obs_probe_latency_ms"] *= (1 + 1.0 * decay)
    d["obs_rpc_error_rate_override"] = d["rpc_error_rate"].copy()


def _network_degradation(d, rng, r, s, start, end):
    d["dial_failures"] += rng.poisson(12 * r)
    d["peer_churn"] += rng.poisson(4 * r)
    d["peer_count"] -= 7 * r
    for f in ["p2p_msg_rate", "p2p_ingress_kbps", "tx_announce_rate"]:
        d[f] *= (1 - 0.2 * r)
    d["inbound_ratio"] -= 0.05 * r
    d["obs_probe_latency_ms"] += 300 * r
    d["obs_probe_fail_rate"] = np.maximum(
        d["obs_probe_fail_rate"], rng.binomial(20, np.clip(0.05 * r, 0, 1)) / 20.0)
    d["obs_block_age_s"] += 4 * r
    d["obs_head_lag_blocks"] += rng.poisson(0.5 * r)


def _legit_tx_burst(d, rng, r, s, start, end):
    # 30 % of bursts are relayed mostly by a few large peers (builders, relays)
    relay_heavy = rng.random() < 0.3
    if relay_heavy:
        d["obs_top_src_ip_share"] += 0.09 * r
    d["tx_announce_rate"] *= (1 + 3.5 * r)
    d["p2p_msg_rate"] *= (1 + 2.5 * r)
    d["p2p_ingress_kbps"] *= (1 + 2.8 * r)
    d["cpu_pct"] += 22 * r
    d["mem_pct"] += 7 * r
    d["rpc_rate"] *= (1 + 1.5 * r)
    d["rpc_latency_p95_ms"] *= (1 + 0.6 * r)
    d["tcp_conns"] += 8 * r
    d["obs_dominant_msg_share"] += 0.18 * r
    d["obs_block_import_ms"] *= (1 + 0.5 * r)
    d["obs_probe_latency_ms"] *= (1 + 0.5 * r)
    return "relay-heavy" if relay_heavy else "spread"


def _indexer_backfill(d, rng, r, s, start, end):
    d["rpc_rate"] *= (1 + 9 * r)
    d["rpc_heavy_ratio"] += 0.6 * r
    d["rpc_latency_p95_ms"] *= (1 + 2.5 * r)
    d["rpc_error_rate"] += 0.008 * r
    d["cpu_pct"] += 22 * r
    d["mem_pct"] += 6 * r
    d["tcp_conns"] += 4 * r
    d["obs_rpc_top_client_share"] += 0.6 * r
    # 20 % of backfills come from a new indexer whose key is not yet allow-listed
    new_client = rng.random() < 0.2
    if new_client:
        d["obs_rpc_known_client_share"] *= (1 - 0.35 * r)
    else:
        d["obs_rpc_known_client_share"] = np.maximum(d["obs_rpc_known_client_share"], 0.92)
    d["obs_probe_latency_ms"] *= (1 + 0.8 * r)
    d["obs_block_import_ms"] *= (1 + 0.3 * r)
    return "new-client" if new_client else "known-client"


def _honest_churn(d, rng, r, s, start, end):
    d["peer_churn"] += rng.poisson(7 * r)
    d["peer_count"] -= 4 * r
    d["dial_failures"] += rng.poisson(3 * r)
    d["inbound_ratio"] += 0.08 * r
    d["obs_known_peer_share"] -= 0.15 * r


EFFECTS = {
    "eclipse": _eclipse, "p2p_dos": _p2p_dos, "rpc_flood": _rpc_flood,
    "node_restart": _node_restart, "network_degradation": _network_degradation,
    "legit_tx_burst": _legit_tx_burst, "indexer_backfill": _indexer_backfill,
    "honest_churn": _honest_churn,
}


def _finalize(d, rng):
    n = len(d["peer_count"])
    d["peer_count"] = np.clip(np.round(d["peer_count"]), 0, 50)
    for f in ["inbound_ratio", "rpc_heavy_ratio", "obs_unique_subnet_ratio",
              "obs_top_subnet_share", "obs_known_peer_share", "obs_dominant_msg_share",
              "obs_getheaders_share", "obs_rpc_top_client_share",
              "obs_rpc_known_client_share", "obs_top_src_ip_share"]:
        d[f] = np.clip(d[f], 0, 1)
    # concentration rises naturally when the node has few peers
    d["obs_top_src_ip_share"] = np.clip(
        np.maximum(d["obs_top_src_ip_share"], 1.3 / np.maximum(d["peer_count"], 1)), 0, 1)
    for f in ["peer_churn", "dial_failures", "p2p_msg_rate", "p2p_ingress_kbps",
              "tx_announce_rate", "getheaders_rate", "tcp_conns", "rpc_rate",
              "rpc_latency_p95_ms", "obs_block_import_ms", "obs_probe_latency_ms",
              "obs_head_lag_blocks", "obs_block_age_s"]:
        d[f] = np.clip(d[f], 0, None)
    d["cpu_pct"] = np.clip(d["cpu_pct"], 0, 100)
    d["mem_pct"] = np.clip(d["mem_pct"], 0, 100)
    d["rpc_error_rate"] = np.clip(d["rpc_error_rate"], 0, 1)
    # per-process view of the geth process (subset of host CPU/mem)
    d["obs_geth_cpu_pct"] = np.clip(d["cpu_pct"] * 0.85 + rng.normal(0, 2, n), 0, 100)
    d["obs_geth_mem_pct"] = np.clip(d["mem_pct"] * 0.9 + rng.normal(0, 1, n), 0, 100)
    # RPC proxy logs see the same errors as the node, with log sampling noise
    base_err = d.pop("obs_rpc_error_rate_override", d["rpc_error_rate"])
    d["obs_rpc_error_rate"] = np.clip(base_err + rng.normal(0, 0.002, n), 0, 1)
    # evidence tools are not always reachable: ~4 % missing samples per observable
    for f in C.EVIDENCE_OBSERVABLES:
        d[f] = np.where(rng.random(n) < C.OBS_MISSING_RATE, np.nan, d[f])
    return d


def simulate_episode(episode_id: int, scenario: str, intensity: str | None,
                     rng: np.random.Generator) -> pd.DataFrame:
    n = C.EPISODE_WINDOWS
    d = _baseline(rng, n)
    start = end = None
    variant = ""
    s = C.INTENSITIES.get(intensity, 1.0) if intensity else 1.0
    if scenario != "normal":
        start = int(rng.integers(*C.EVENT_START_RANGE))
        length = int(rng.integers(*C.EVENT_LEN_RANGE))
        if scenario == "node_restart":
            length = 12
        end = min(n, start + length)
        r = _envelope(n, start, end)
        if scenario in C.BENIGN:      # benign events come in all sizes
            s = float(rng.uniform(*C.BENIGN_STRENGTH_RANGE))
            r = r * s
        v = EFFECTS[scenario](d, rng, r, s, start, end)
        variant = v or ""
    d = _finalize(d, rng)
    df = pd.DataFrame(d)
    df.insert(0, "t", np.arange(n))
    df.insert(0, "episode_id", episode_id)
    is_attack = scenario in C.ATTACKS
    kind = "attack" if is_attack else ("normal" if scenario == "normal" else "benign")
    df["scenario"] = scenario
    df["kind"] = kind
    df["intensity"] = intensity or ""
    df["variant"] = variant
    df["strength"] = s if scenario != "normal" else 0.0
    df["event_start"] = -1 if start is None else start
    df["event_end"] = -1 if end is None else end
    in_event = np.zeros(n, bool) if start is None else (df["t"] >= start) & (df["t"] < end)
    df["label"] = np.where(is_attack & in_event, scenario, "normal")
    return df


def generate_dataset(seed: int = C.SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    specs = []
    for a in C.ATTACKS:
        for lvl in C.INTENSITIES:
            specs += [(a, lvl)] * C.EPISODES_PER_ATTACK_INTENSITY
    for b in C.BENIGN:
        specs += [(b, None)] * C.EPISODES_PER_BENIGN
    specs += [("normal", None)] * C.EPISODES_NORMAL
    frames = [simulate_episode(i, sc, lvl, rng) for i, (sc, lvl) in enumerate(specs)]
    df = pd.concat(frames, ignore_index=True)
    # stratified train/test split by episode (never split windows of one episode)
    split = {}
    for key, grp in df.groupby(["scenario", "intensity"])["episode_id"]:
        ids = np.array(sorted(grp.unique()))
        rng.shuffle(ids)
        n_test = int(round(len(ids) * C.TEST_FRACTION))
        for j, e in enumerate(ids):
            split[e] = "test" if j < n_test else "train"
    df["split"] = df["episode_id"].map(split)
    return df
