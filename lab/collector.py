"""Turns raw lab telemetry into windows with the simulator's column names.

Sources (all real measurements):
- RPC-logs  : the proxy access log (rate, p95 latency, errors, heavy methods,
              top client share, allow-listed share);
- RPC-probe : an external probe that calls eth_blockNumber through the public
              endpoint every 0.5 s (latency, failures);
- System    : psutil on the host and on the geth process (CPU, memory, TCP);
- Sync      : age of the latest block, read from geth.
P2P metrics are 0 (the dev node has no peers) and the evidence observables
that need peers, reference nodes or a packet capture are left empty (NaN):
the agents then report those tools as unavailable.
"""
from __future__ import annotations

import threading
import time

import numpy as np
import psutil

from evaguard import config as C
from . import common as L

P2P_FEATURES = ["peer_count", "inbound_ratio", "peer_churn", "dial_failures", "p2p_msg_rate",
                "p2p_ingress_kbps", "tx_announce_rate", "getheaders_rate"]
UNAVAILABLE_OBS = ["obs_unique_subnet_ratio", "obs_top_subnet_share", "obs_known_peer_share",
                   "obs_head_lag_blocks", "obs_block_import_ms", "obs_top_src_ip_share",
                   "obs_dominant_msg_share", "obs_getheaders_share"]


class Probe(threading.Thread):
    """External RPC probe (through the proxy) + block age (from geth)."""

    def __init__(self, period: float = 0.5, timeout: float = 2.0):
        super().__init__(daemon=True)
        self.period, self.timeout = period, timeout
        self.samples: list[tuple[float, float, bool]] = []     # (t_end, latency_ms, ok)
        self.ages: list[tuple[float, float]] = []               # (t, block age s)
        self.stop_ev = threading.Event()
        self.lock = threading.Lock()

    def run(self):
        rpc = L.Rpc(L.PROXY_PORT, src_ip=L.PROBE_IP, timeout=self.timeout)
        sync = L.Rpc(L.GETH_HTTP_PORT, timeout=self.timeout)
        k = 0
        while not self.stop_ev.is_set():
            t0 = time.time()
            try:
                rpc.call("eth_blockNumber")
                ok = True
            except Exception:
                ok = False
            t1 = time.time()
            with self.lock:
                self.samples.append((t1, (t1 - t0) * 1000, ok))
            k += 1
            if k % 2 == 0:
                try:
                    blk = sync.call("eth_getBlockByNumber", ["latest", False])
                    with self.lock:
                        self.ages.append((time.time(), time.time() - int(blk["timestamp"], 16)))
                except Exception:
                    pass
            self.stop_ev.wait(max(0.0, self.period - (time.time() - t0)))

    def take(self, t0: float, t1: float):
        with self.lock:
            s = [x for x in self.samples if t0 <= x[0] < t1]
            a = [x[1] for x in self.ages if t0 <= x[0] < t1]
            self.samples = [x for x in self.samples if x[0] >= t1]
            self.ages = [x for x in self.ages if x[0] >= t1]
        if not s:
            return np.nan, np.nan, (np.nan if not a else float(np.mean(a)))
        lat = float(np.mean([x[1] for x in s]))
        fail = float(np.mean([not x[2] for x in s]))
        return lat, fail, (np.nan if not a else float(np.mean(a)))


class LogTail:
    """Incremental reader of the proxy access log."""

    def __init__(self, path):
        self.path, self.pos, self.buf = path, 0, []

    def read(self):
        with open(self.path, "rb") as f:
            f.seek(self.pos)
            chunk = f.read()
        end = chunk.rfind(b"\n")
        if end < 0:
            return
        self.pos += end + 1
        for line in chunk[:end].decode("ascii", "replace").splitlines():
            p = line.split(",")
            if len(p) == 5:
                self.buf.append((float(p[0]), p[1], p[2], float(p[3]), p[4]))

    def take(self, t0: float, t1: float):
        self.read()
        rows = [r for r in self.buf if t0 <= r[0] < t1]
        self.buf = [r for r in self.buf if r[0] >= t1]
        return rows


class System:
    """psutil view of the host and of the geth process."""

    def __init__(self):
        self.ncpu = psutil.cpu_count() or 1
        self.mem_total = psutil.virtual_memory().total
        self.pid, self.proc = None, None
        psutil.cpu_percent(None)

    def attach(self, pid):
        if pid != self.pid:
            self.pid = pid
            try:
                self.proc = psutil.Process(pid)
                self.proc.cpu_percent(None)
            except Exception:
                self.proc = None

    def snapshot(self) -> dict:
        out = {"cpu_pct": psutil.cpu_percent(None), "mem_pct": psutil.virtual_memory().percent}
        try:
            conns = psutil.net_connections(kind="tcp")
            out["tcp_conns"] = sum(1 for c in conns if c.status == psutil.CONN_ESTABLISHED and c.laddr
                                   and c.laddr.port in (L.PROXY_PORT, L.GETH_HTTP_PORT))
        except Exception:
            out["tcp_conns"] = np.nan
        try:
            if self.proc is None or not self.proc.is_running():
                raise psutil.NoSuchProcess(self.pid or -1)
            out["obs_geth_cpu_pct"] = min(100.0, self.proc.cpu_percent(None) / L.GETH_CORES)
            out["obs_geth_mem_pct"] = self.proc.memory_info().rss / self.mem_total * 100
        except Exception:
            out["obs_geth_cpu_pct"] = np.nan      # process not found: tool unavailable
            out["obs_geth_mem_pct"] = np.nan
        return out


def window_row(logs: list, sysm: dict, probe: tuple) -> dict:
    n = len(logs)
    row = {f: 0.0 for f in P2P_FEATURES}
    row.update({k: sysm[k] for k in ("cpu_pct", "mem_pct", "tcp_conns")})
    lat = np.array([r[3] for r in logs]) if n else np.array([0.0])
    err = sum(r[4] != "ok" for r in logs)
    heavy = sum(r[2] in L.HEAVY_METHODS for r in logs)
    per_client: dict[str, int] = {}
    for r in logs:
        per_client[r[1]] = per_client.get(r[1], 0) + 1
    known = sum(c for ip, c in per_client.items() if ip in L.KNOWN_CLIENTS)
    row.update({
        "rpc_rate": n / L.WINDOW_SECONDS,
        "rpc_latency_p95_ms": float(np.percentile(lat, 95)),
        "rpc_error_rate": err / n if n else 0.0,
        "rpc_heavy_ratio": heavy / n if n else 0.0,
        "obs_rpc_top_client_share": max(per_client.values()) / n if n else np.nan,
        "obs_rpc_known_client_share": known / n if n else np.nan,
        "obs_rpc_error_rate": err / n if n else np.nan,
        "obs_probe_latency_ms": probe[0],
        "obs_probe_fail_rate": probe[1],
        "obs_block_age_s": probe[2],
        "obs_geth_cpu_pct": sysm["obs_geth_cpu_pct"],
        "obs_geth_mem_pct": sysm["obs_geth_mem_pct"],
        "rpc_requests": n,
        "rpc_clients": len(per_client),
    })
    for o in UNAVAILABLE_OBS:
        row[o] = np.nan
    missing = [c for c in list(C.ML_FEATURES) + list(C.EVIDENCE_OBSERVABLES) if c not in row]
    assert not missing, missing
    return row
