"""Evidence-collection tools used by the confirmation agent.

In the digital twin each tool reads a deep observable (obs_* column) from the
episode. On a real node the same check maps to the command given in `tool`.
Thresholds are calibrated on normal training windows only (never on attacks):

    high indicator : value > max(q99.5_normal, floor)
    low indicator  : value < min(q0.5_normal, floor)

Counter-evidence checks ("this looks normal") use the inter-quartile range of
normal windows: value <= q75 for an indicator that should be high, value >= q25
for an indicator that should be low.

A tool can be unreachable (missing samples). A check with no data is reported as
"indisponible": it neither supports the hypothesis nor contradicts it.

Evidence profiles (PROFILES) adapt the tools to an environment. The default plans
and floors were written for a mainnet-scale node (digital twin). The real P2P lab
uses the "lab_p2p" profile, fixed after the 6-episode pilot run (not part of the
evaluated campaign); see PROFILES below for the reasons.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import config as C

SOURCES_FR = {
    "P2P-audit": "Audit des pairs (admin.peers)",
    "Sync": "Nœuds de référence",
    "Network": "Capture réseau :30303",
    "System": "Inspection du processus geth",
    "RPC-probe": "Sonde RPC externe",
    "RPC-logs": "Journaux du proxy RPC",
    "Mempool": "Pool de transactions du nœud",
}

TOOLS_FR = {
    "P2P-audit": "geth attach --exec admin.peers (IP, sous-réseaux /24, pairs connus)",
    "Sync": "eth_blockNumber sur 2 nœuds de référence + âge du dernier bloc",
    "Network": "tshark -f 'tcp port 30303' : top IP sources, types de messages eth",
    "System": "pidstat -p $(pgrep geth) : CPU et mémoire du processus",
    "RPC-probe": "sonde blackbox_exporter : eth_blockNumber toutes les 10 s",
    "RPC-logs": "journaux nginx du proxy RPC : top clients, clients connus, erreurs",
    "Mempool": "geth attach --exec txpool.status : transactions en attente",
}


@dataclass(frozen=True)
class Check:
    name: str
    obs: tuple[str, ...]      # one or more observables (OR for support, AND for counter)
    direction: str            # "high" | "low"
    source: str
    kind: str                 # "support" | "counter"
    floor: float | None
    label: str                # French description


CHECKS: dict[str, Check] = {c.name: c for c in [
    # --- support checks (an attack indicator is present) ----------------------
    Check("subnet_diversity_low", ("obs_unique_subnet_ratio",), "low", "P2P-audit", "support", 0.75,
          "Faible diversité des sous-réseaux des pairs"),
    Check("subnet_concentration_high", ("obs_top_subnet_share",), "high", "P2P-audit", "support", 0.15,
          "Un sous-réseau concentre les pairs"),
    Check("unknown_peers", ("obs_known_peer_share",), "low", "P2P-audit", "support", 0.65,
          "Majorité de pairs inconnus"),
    Check("head_lag", ("obs_head_lag_blocks",), "high", "Sync", "support", 3.0,
          "Retard de tête de chaîne vs nœuds de référence"),
    Check("stale_head", ("obs_block_age_s",), "high", "Sync", "support", 24.0,
          "Dernier bloc trop ancien"),
    Check("slow_block_import", ("obs_block_import_ms",), "high", "Sync", "support", 300.0,
          "Import des blocs ralenti"),
    Check("src_ip_concentration", ("obs_top_src_ip_share",), "high", "Network", "support", 0.15,
          "Quelques IP sources dominent le trafic P2P"),
    Check("msg_type_dominance", ("obs_dominant_msg_share", "obs_getheaders_share"), "high", "Network",
          "support", None, "Un type de message eth domine le trafic"),
    Check("geth_cpu_saturation", ("obs_geth_cpu_pct",), "high", "System", "support", 50.0,
          "Saturation CPU du processus geth"),
    Check("probe_latency", ("obs_probe_latency_ms",), "high", "RPC-probe", "support", 60.0,
          "Latence élevée vue par la sonde externe"),
    Check("probe_failures", ("obs_probe_fail_rate",), "high", "RPC-probe", "support", 0.10,
          "Échecs de la sonde externe"),
    Check("rpc_client_concentration", ("obs_rpc_top_client_share",), "high", "RPC-logs", "support", 0.45,
          "Un client RPC domine les requêtes"),
    Check("rpc_unknown_clients", ("obs_rpc_known_client_share",), "low", "RPC-logs", "support", 0.70,
          "Requêtes RPC venant de clients inconnus"),
    Check("rpc_errors", ("obs_rpc_error_rate",), "high", "RPC-logs", "support", 0.03,
          "Taux d'erreurs RPC élevé dans les journaux du proxy"),
    # lab_p2p profile only (observables recorded by the P2P lab, absent from the twin)
    Check("p2p_ingress_surge", ("obs_capture_bytes_in",), "high", "Network", "support", None,
          "Volume P2P entrant anormal sur le port 30303"),
    Check("txpool_flood", ("obs_txpool_pending",), "high", "Mempool", "support", None,
          "Pool de transactions inondé"),
    # --- counter-evidence checks (the attack mechanism is absent) -------------
    Check("subnet_diversity_normal", ("obs_unique_subnet_ratio",), "low", "P2P-audit", "counter", None,
          "Diversité des sous-réseaux normale"),
    Check("known_peers_normal", ("obs_known_peer_share",), "low", "P2P-audit", "counter", None,
          "Pairs majoritairement connus"),
    Check("src_ip_spread", ("obs_top_src_ip_share",), "high", "Network", "counter", None,
          "Trafic P2P réparti sur de nombreuses IP"),
    Check("msg_type_normal", ("obs_dominant_msg_share", "obs_getheaders_share"), "high", "Network",
          "counter", None, "Mélange de types de messages normal"),
    Check("rpc_clients_spread", ("obs_rpc_top_client_share",), "high", "RPC-logs", "counter", None,
          "Requêtes RPC réparties entre clients"),
    Check("rpc_clients_known", ("obs_rpc_known_client_share",), "low", "RPC-logs", "counter", None,
          "Clients RPC connus et autorisés"),
    Check("p2p_volume_normal", ("obs_capture_bytes_in",), "high", "Network", "counter", None,
          "Volume P2P entrant normal (pas d'excès de trafic)"),
]}

# Default plans (used when RAG is disabled; identical to the KB documents).
PLANS = {
    "eclipse": (["subnet_diversity_low", "subnet_concentration_high", "unknown_peers",
                 "head_lag", "stale_head", "src_ip_concentration"],
                ["subnet_diversity_normal", "known_peers_normal"]),
    "p2p_dos": (["src_ip_concentration", "msg_type_dominance", "geth_cpu_saturation",
                 "slow_block_import", "probe_latency", "probe_failures"],
                ["src_ip_spread", "msg_type_normal"]),
    "rpc_flood": (["rpc_client_concentration", "rpc_unknown_clients", "rpc_errors",
                   "probe_latency", "probe_failures", "geth_cpu_saturation"],
                  ["rpc_clients_spread", "rpc_clients_known"]),
}

# Environment profiles: floor overrides (None = purely data-driven q99.5 threshold)
# and plan overrides, applied by the confirmation agent before the RAG plan.
PROFILES = {
    "lab_p2p": {
        # The twin's floors are mainnet magnitudes (block import ~150 ms, CPU
        # saturation 50 %, probe latency 60 ms). On the 2-s lab chain the normal
        # baseline is about 50x lower (import ~3 ms, geth CPU ~1 %, probe ~1.2 ms),
        # so an absolute floor would hide every effect. Only unit-dependent floors
        # are dropped; ratio floors (shares of peers, of traffic) are kept.
        "floors": {"slow_block_import": None, "geth_cpu_saturation": None, "probe_latency": None},
        # Our P2P DoS is a transaction-announcement flood. In real gossip the same
        # message type already dominates normal traffic (~0.78 of the bytes, vs 0.65
        # assumed by the twin), so "one message type dominates" cannot tell a flood
        # from normal traffic, and "message mix normal" would refute real floods.
        # They are replaced by what a flood must produce: excess inbound bytes at
        # the capture point and a flooded transaction pool. Counter-proof: no
        # excess inbound volume, or traffic spread over many sources.
        "plans": {
            "p2p_dos": (["src_ip_concentration", "p2p_ingress_surge", "txpool_flood",
                         "geth_cpu_saturation", "slow_block_import", "probe_latency"],
                        ["src_ip_spread", "p2p_volume_normal"]),
        },
    },
}


def calibrate(train_df: pd.DataFrame) -> dict:
    """Quantiles of every deep observable on normal training episodes."""
    normal = train_df[train_df["kind"] == "normal"]
    calib = {}
    for obs in list(C.EVIDENCE_OBSERVABLES) + list(C.LAB_OBSERVABLES):
        if obs not in normal.columns:      # lab-only observables are absent from the twin
            continue
        v = normal[obs].values
        calib[obs] = {q: float(np.nanquantile(v, p)) for q, p in
                      [("q005", 0.005), ("q25", 0.25), ("q50", 0.5), ("q75", 0.75), ("q995", 0.995)]}
    return calib


def threshold(check: Check, obs: str, calib: dict, floors: dict | None = None) -> float:
    q = calib[obs]
    floor = floors[check.name] if floors and check.name in floors else check.floor
    if check.kind == "support":
        if check.direction == "high":
            return max(q["q995"], floor) if floor is not None else q["q995"]
        return min(q["q005"], floor) if floor is not None else q["q005"]
    return q["q75"] if check.direction == "high" else q["q25"]


def run_check(name: str, ep_df: pd.DataFrame, ta: int, calib: dict, span: int = 2,
              floors: dict | None = None) -> dict:
    """Execute one check at decision time ta, averaging the last `span` windows."""
    check = CHECKS[name]
    rows = ep_df[(ep_df["t"] > ta - span) & (ep_df["t"] <= ta)]
    results = []
    for obs in check.obs:
        if obs not in rows.columns or obs not in calib:     # tool absent in this environment
            results.append((obs, np.nan, np.nan, False))
            continue
        val = float(rows[obs].mean())       # NaN samples (tool gaps) are skipped
        thr = threshold(check, obs, calib, floors)
        if np.isnan(val):
            ok = False
        elif check.kind == "support":
            ok = val > thr if check.direction == "high" else val < thr
        else:
            ok = val <= thr if check.direction == "high" else val >= thr
        results.append((obs, val, thr, ok))
    available = any(not np.isnan(r[1]) for r in results)
    passed = any(r[3] for r in results) if check.kind == "support" else all(r[3] for r in results)
    best = max(results, key=lambda r: (r[3], not np.isnan(r[1]),
                                       0 if np.isnan(r[1]) else r[1] / max(abs(r[2]), 1e-9)))
    op = (">" if check.direction == "high" else "<") if check.kind == "support" else \
         ("<=" if check.direction == "high" else ">=")
    return {"check": name, "kind": check.kind, "source": check.source, "label": check.label,
            "observable": best[0], "value": best[1], "threshold": best[2], "op": op,
            "passed": bool(passed and available), "available": bool(available),
            "tool": TOOLS_FR[check.source], "t": int(ta)}
