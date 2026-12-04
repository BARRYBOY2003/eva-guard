"""Window features and evidence observables for the P2P lab (victim node).

Every value is measured on the running network; nothing is synthesised.

ML features (15, same names as the simulator)
    peer_count        admin_peers on the victim, polled every 0.5 s (mean over the window)
    inbound_ratio     p2p/peers/inbound / p2p/peers (geth metrics). The victim only
                      accepts inbound connections (NoDial), so it stays at 1 when peers exist
    peer_churn        peers added + removed between two polls, summed over the window
    dial_failures     new p2p/serves/error/* + p2p/dials/error/* (rejected handshakes,
                      "too many peers", protocol errors...)
    p2p_msg_rate      eth messages received per second (sum of p2p/ingress/eth/*/packets)
    p2p_ingress_kbps  p2p/ingress bytes, in kbit/s
    tx_announce_rate  Transactions (0x02) + NewPooledTransactionHashes (0x08) received /s
    getheaders_rate   GetBlockHeaders (0x03) received + sent /s
    cpu_pct           mean load of the victim's 4 cores (psutil per-CPU)
    mem_pct           victim RSS / 4 GiB (the victim "machine" has 4 cores and 4 GiB)
    tcp_conns         established TCP connections of the victim process
    rpc_*             proxy access log, as in the RPC lab (lab.collector)

Evidence observables (16)
    P2P-audit  obs_unique_subnet_ratio, obs_top_subnet_share, obs_known_peer_share
               (admin_peers: /24 of the remote address, node key on the allow-list)
    Sync       obs_head_lag_blocks = max(producer, reference) head - victim head;
               obs_block_age_s (probe); obs_block_import_ms = duration of
               engine_newPayload on the victim, logged by the consensus driver
    Network    obs_top_src_ip_share = largest share of the bytes received by the
               victim per source address (relay counters, i.e. a flow capture);
               obs_dominant_msg_share = largest byte share of one eth message type,
               obs_getheaders_share = GetBlockHeaders share of eth packets (geth
               metrics: RLPx is encrypted, a capture cannot see message types)
    System     obs_geth_cpu_pct, obs_geth_mem_pct (psutil on the victim process)
    RPC-probe  obs_probe_latency_ms, obs_probe_fail_rate
    RPC-logs   obs_rpc_top_client_share, obs_rpc_known_client_share, obs_rpc_error_rate
A source that cannot be reached during a window (victim restarting, metrics
endpoint down) gives NaN: the agent reports the tool as unavailable.
"""
from __future__ import annotations

import http.client
import json
import re
import threading
import time
from pathlib import Path

import numpy as np
import psutil

from . import common as L
from . import p2pnet as N
from .collector import window_row
from .relay import control as relay_control

VICTIM_MEM_BYTES = 4 * 1024 ** 3
_ETH_RE = re.compile(r"^p2p/(ingress|egress)/eth/\d+/0x([0-9a-f]{2})(/packets)?\.count$")


def subnet(ip: str) -> str:
    return ip.rsplit(".", 1)[0]


class PeerWatch(threading.Thread):
    """admin_peers on the victim every 0.5 s."""

    def __init__(self, period: float = 0.5):
        super().__init__(daemon=True)
        self.period = period
        self.samples: list[tuple[float, dict]] = []      # (t, {pubkey: ip})
        self.prev: dict | None = None
        self.churn: list[tuple[float, int]] = []
        self.lock = threading.Lock()
        self.stop_ev = threading.Event()

    def run(self):
        rpc = L.Rpc(L.GETH_HTTP_PORT, timeout=2)
        while not self.stop_ev.is_set():
            t0 = time.time()
            try:
                peers = rpc.call("admin_peers")
                cur = {}
                for p in peers:
                    key = p["enode"].split("//", 1)[1].split("@", 1)[0]
                    cur[key] = p["network"]["remoteAddress"].rsplit(":", 1)[0]
            except Exception:
                cur = None                        # victim down: no sample
            with self.lock:
                if cur is not None:
                    self.samples.append((t0, cur))
                    base = self.prev if self.prev is not None else cur
                    self.churn.append((t0, len(set(cur) ^ set(base))))
                    self.prev = cur
                else:
                    if self.prev:                 # the victim lost every peer
                        self.churn.append((t0, len(self.prev)))
                    self.prev = {}
            self.stop_ev.wait(max(0.0, self.period - (time.time() - t0)))

    def take(self, t0: float, t1: float) -> dict:
        with self.lock:
            s = [x[1] for x in self.samples if t0 <= x[0] < t1]
            ch = sum(c for t, c in self.churn if t0 <= t < t1)
            self.samples = [x for x in self.samples if x[0] >= t1]
            self.churn = [x for x in self.churn if x[0] >= t1]
        out = {"peer_count": float(np.mean([len(x) for x in s])) if s else 0.0,
               "peer_churn": float(ch)}
        audit = [x for x in s if x]
        if not audit:
            out.update(obs_unique_subnet_ratio=np.nan, obs_top_subnet_share=np.nan,
                       obs_known_peer_share=np.nan, peers_attacker=np.nan)
            return out
        uniq, top, known, att = [], [], [], []
        for peers in audit:
            subs = [subnet(ip) for ip in peers.values()]
            counts = {}
            for sn in subs:
                counts[sn] = counts.get(sn, 0) + 1
            uniq.append(len(counts) / len(subs))
            top.append(max(counts.values()) / len(subs))
            known.append(sum(k in N.KNOWN_PEER_KEYS for k in peers) / len(peers))
            att.append(sum(ip in N.ATTACK_P2P_IPS for ip in peers.values()))
        out.update(obs_unique_subnet_ratio=float(np.mean(uniq)), obs_top_subnet_share=float(np.mean(top)),
                   obs_known_peer_share=float(np.mean(known)), peers_attacker=float(np.mean(att)))
        return out


class Metrics:
    """Deltas of the victim's geth metrics (JSON endpoint) between two windows."""

    def __init__(self):
        self.prev: dict | None = None

    @staticmethod
    def fetch() -> dict | None:
        try:
            c = http.client.HTTPConnection(L.HOST, N.VICTIM_METRICS, timeout=3)
            c.request("GET", "/debug/metrics")
            d = json.loads(c.getresponse().read())
            c.close()
            return d
        except Exception:
            return None

    def take(self, dt: float) -> dict:
        cur = self.fetch()
        prev, self.prev = self.prev, cur
        nan = {k: np.nan for k in ("inbound_ratio", "dial_failures", "p2p_msg_rate", "p2p_ingress_kbps",
                                   "tx_announce_rate", "getheaders_rate", "obs_dominant_msg_share",
                                   "obs_getheaders_share", "pool_pending")}
        if cur is None:
            return nan
        if prev is None:
            prev = {}

        def delta(key):
            a, b = cur.get(key, 0) or 0, prev.get(key, 0) or 0
            return a - b if a >= b else a            # counters restart with the process

        err = sum(delta(k) for k in cur if k.endswith(".count") and
                  (k.startswith("p2p/serves/error/") or k.startswith("p2p/dials/error/")))
        bytes_in, pk_in, pk_out = {}, {}, {}
        for k in cur:
            m = _ETH_RE.match(k)
            if not m:
                continue
            d = delta(k)
            if m.group(1) == "ingress":
                (pk_in if m.group(3) else bytes_in)[m.group(2)] = d
            elif m.group(3):
                pk_out[m.group(2)] = d
        peers = cur.get("p2p/peers", 0) or 0
        tot_b, tot_p = sum(bytes_in.values()), sum(pk_in.values())
        return {
            "inbound_ratio": (cur.get("p2p/peers/inbound", 0) / peers) if peers else 0.0,
            "dial_failures": float(err),
            "p2p_msg_rate": tot_p / dt,
            "p2p_ingress_kbps": delta("p2p/ingress.count") * 8 / 1000 / dt,
            "tx_announce_rate": (pk_in.get("02", 0) + pk_in.get("08", 0)) / dt,
            "getheaders_rate": (pk_in.get("03", 0) + pk_out.get("03", 0)) / dt,
            "obs_dominant_msg_share": max(bytes_in.values()) / tot_b if tot_b > 0 else np.nan,
            "obs_getheaders_share": pk_in.get("03", 0) / tot_p if tot_p > 0 else np.nan,
            "pool_pending": float(cur.get("txpool/pending", np.nan)),
        }


class RelayFlows:
    """Bytes received by the victim per source address (relay counters)."""

    def __init__(self):
        self.prev: dict = {}

    def take(self) -> dict:
        try:
            cur = relay_control("/stats")
        except Exception:
            return {"obs_top_src_ip_share": np.nan, "bytes_in_attackers": np.nan}
        d = {}
        for name, s in cur.items():
            b0 = self.prev.get(name, {}).get("bytes_in", 0)
            d[s["src"]] = max(0, s["bytes_in"] - b0)
        self.prev = cur
        tot = sum(d.values())
        att = sum(v for ip, v in d.items() if ip in N.ATTACK_P2P_IPS)
        return {"obs_top_src_ip_share": max(d.values()) / tot if tot > 0 else np.nan,
                "bytes_in_attackers": float(att), "bytes_in_total": float(tot)}


class Heads:
    """Head of the victim vs the producer and the reference node."""

    def __init__(self):
        self.r = {n: L.Rpc(N.SPECS[n].http, timeout=2) for n in ("prod", "ref", "victim")}

    def take(self) -> dict:
        h = {}
        for n, r in self.r.items():
            try:
                h[n] = int(r.call("eth_blockNumber"), 16)
            except Exception:
                h[n] = None
        refs = [h[n] for n in ("prod", "ref") if h[n] is not None]
        if h["victim"] is None or not refs:
            return {"obs_head_lag_blocks": np.nan, "victim_head": np.nan}
        return {"obs_head_lag_blocks": float(max(0, max(refs) - h["victim"])),
                "victim_head": float(h["victim"])}


class ImportTimes:
    """engine_newPayload durations of the victim (written by lab.cl_driver)."""

    def __init__(self, path: Path):
        self.path, self.pos = path, 0
        self.buf: list[tuple[float, float, str, int]] = []

    def take(self, t0: float, t1: float) -> dict:
        if self.path.exists():
            with open(self.path, "rb") as f:
                f.seek(self.pos)
                chunk = f.read()
            end = chunk.rfind(b"\n")
            if end >= 0:
                self.pos += end + 1
                for line in chunk[:end].decode("ascii", "replace").splitlines():
                    p = line.split(",")
                    if len(p) == 5:
                        self.buf.append((float(p[0]), float(p[2]), p[3], int(p[4])))
        rows = [r for r in self.buf if t0 <= r[0] < t1 and r[2] == "VALID"]
        self.buf = [r for r in self.buf if r[0] >= t1]
        if not rows:
            return {"obs_block_import_ms": np.nan, "block_txs": np.nan}
        return {"obs_block_import_ms": float(np.mean([r[1] for r in rows])),
                "block_txs": float(np.mean([r[3] for r in rows]))}


class VictimSystem:
    """The victim "machine": cores 0-3 and its geth process."""

    def __init__(self):
        self.pid, self.proc = None, None
        psutil.cpu_percent(None, percpu=True)

    def attach(self, pid):
        if pid != self.pid:
            self.pid = pid
            try:
                self.proc = psutil.Process(pid)
                self.proc.cpu_percent(None)
            except Exception:
                self.proc = None

    def snapshot(self) -> dict:
        per = psutil.cpu_percent(None, percpu=True)
        out = {"cpu_pct": float(np.mean([per[i] for i in N.VICTIM_CORES if i < len(per)]))}
        try:
            if self.proc is None or not self.proc.is_running():
                raise psutil.NoSuchProcess(self.pid or -1)
            rss = self.proc.memory_info().rss
            out["mem_pct"] = rss / VICTIM_MEM_BYTES * 100
            out["obs_geth_cpu_pct"] = min(100.0, self.proc.cpu_percent(None) / L.GETH_CORES)
            out["obs_geth_mem_pct"] = out["mem_pct"]
            out["tcp_conns"] = float(sum(1 for c in self.proc.net_connections(kind="tcp")
                                         if c.status == psutil.CONN_ESTABLISHED))
        except Exception:
            out.update(mem_pct=0.0, tcp_conns=0.0, obs_geth_cpu_pct=np.nan, obs_geth_mem_pct=np.nan)
        return out


class P2PCollector:
    """All sources of one window, in the dataset's column layout."""

    def __init__(self, run_dir: Path, access_log: Path):
        from .collector import LogTail, Probe
        self.tail, self.probe = LogTail(access_log), Probe()
        self.peers, self.metrics, self.flows = PeerWatch(), Metrics(), RelayFlows()
        self.heads, self.sys = Heads(), VictimSystem()
        self.imports = ImportTimes(run_dir / "logs" / "victim_newpayload.csv")
        self.probe.start()
        self.peers.start()

    def reset(self, t: float, pid):
        """Forget everything before t (start of an episode)."""
        self.tail.take(0, t)
        self.probe.take(0, t)
        self.peers.take(0, t)
        self.imports.take(0, t)
        self.metrics.take(1.0)
        self.flows.take()
        self.sys.attach(pid)
        self.sys.snapshot()

    def window(self, lo: float, hi: float, pid) -> dict:
        self.sys.attach(pid)
        sm = self.sys.snapshot()
        mt = self.metrics.take(hi - lo)
        fl = self.flows.take()
        hd = self.heads.take()
        time.sleep(0.35)                   # let the proxy flush its log
        row = window_row(self.tail.take(lo, hi), sm, self.probe.take(lo, hi))
        row["mem_pct"], row["tcp_conns"] = sm["mem_pct"], sm["tcp_conns"]
        pw = self.peers.take(lo, hi)
        row.update(pw)
        row.update(fl)
        row.update(hd)
        row.update(self.imports.take(lo, hi))
        # metrics endpoint down (victim restarting): the P2P counters read 0, like a
        # scraper that gets no sample; the evidence observables stay NaN (unavailable)
        for k, v in mt.items():
            row[k] = (0.0 if np.isnan(v) and not k.startswith("obs_") and k != "pool_pending" else v)
        return row

    def stop(self):
        self.probe.stop_ev.set()
        self.peers.stop_ev.set()
