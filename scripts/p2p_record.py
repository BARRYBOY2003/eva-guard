"""Record real episodes on the local multi-node geth network (the "P2P lab").

    py -3.12 -X utf8 scripts/p2p_record.py              # full campaign (~90 min)
    py -3.12 -X utf8 scripts/p2p_record.py --pilot      # 6 test episodes (not in the dataset)
    py -3.12 -X utf8 scripts/p2p_record.py --resume     # continue a cut campaign

What runs (all on 127.0.0.1, nothing leaves the machine):
    15 geth 1.17 nodes on a private proof-of-stake chain (chain id 7331):
      prod (block builder) + ref + 6 honest peers + 6 attacker nodes + the victim
    lab.cl_driver   plays the consensus layer (one block every 2 s, engine API)
    lab.relay       loopback "Internet": every peer reaches the victim from its own
                    public address (127.x.y.z); also the flow capture of the victim
    lab.proxy       access log in front of the victim's JSON-RPC (allow-listed clients)
    lab.p2p_traffic signed transactions (users, RPC clients, bursts, attacker flood)
The victim accepts at most 7 peers, all inbound. Honest peers come and go on their
own (mean connection lifetime 90 s, back after 10-30 s), like a real peer set.

Scenarios (event at window 12-16 of 45 windows of 2 s)
    normal               only background activity
    legit_tx_burst       150-250 tx/s of legitimate transfers for 24-36 s       (benign)
    honest_churn         honest peers reconnect every ~15 s                     (benign)
    node_restart         the victim restarts (3-8 s down)                       (benign)
    network_degradation  +150-300 ms latency and connection drops on its links  (benign)
    eclipse              the attacker's nodes (all in 127.0.66.0/24, unknown keys)
                         take the victim's peer slots and stop following the chain
                         (stale view, cannot serve recent blocks):
                           squat:   they grab every slot that frees up
                           restart: they connect as soon as the victim restarts,
                                    while honest peers wait for geth's redial delay
                         intensity low/medium/high = 2/4/6 attacker nodes
                         Since the Merge the execution client gets new blocks from its
                         consensus client, not from its devp2p peers: an eclipse that
                         stalls a node must also cut its beacon peers. Our consensus layer
                         is a driver, so that half is modelled: during the event the
                         driver stops feeding the victim (cl_pause.json). The devp2p half
                         (attackers holding the victim's RLPx slots) is real. Without the
                         beacon half, the restarted victim asks its stale attackers for the
                         missing headers, gets nothing and drops them (seen in the pilot).
    p2p_dos              an attacker node gossips a flood of valid, well-paid
                         transactions to the victim (200/450/800 tx/s)
Output: data/p2p/p2p_dataset.csv (same columns as the other datasets) and .json.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import psutil  # noqa: E402

import lab_record as LR  # noqa: E402
from lab import common as L  # noqa: E402
from lab import p2pnet as N  # noqa: E402
from lab.p2p_collector import P2PCollector  # noqa: E402
from lab.relay import control as relay  # noqa: E402

PY = [sys.executable, "-X", "utf8"]
WINDOWS = 45
BASE_LIFE = 90.0          # mean lifetime of an honest connection (s)
CHURN_LIFE = 15.0         # honest_churn scenario
FLOOD_RATE = {"low": 200, "medium": 450, "high": 800}
ECLIPSE_NODES = {"low": 2, "medium": 4, "high": 6}
REDIAL_S = 35.0           # geth dial history: a node is not redialled before 35 s
HON = ",".join(N.HONEST)


def make_plan(rng: np.random.Generator, pilot: bool, only: str = "") -> list[dict]:
    if only:          # e.g. "eclipse:restart:high,node_restart"
        specs = []
        for item in only.split(","):
            f = item.split(":")
            sp = {"scenario": f[0]}
            if f[0] == "eclipse":
                sp["variant"], sp["intensity"] = f[1], f[2]
            elif f[0] == "p2p_dos":
                sp["intensity"] = f[1]
            specs.append(sp)
    elif pilot:
        specs = [{"scenario": "normal"},
                 {"scenario": "p2p_dos", "intensity": "high"},
                 {"scenario": "eclipse", "intensity": "high", "variant": "restart"},
                 {"scenario": "eclipse", "intensity": "medium", "variant": "squat"},
                 {"scenario": "node_restart"},
                 {"scenario": "network_degradation"}]
    else:
        specs = [{"scenario": "normal"} for _ in range(8)]
        specs += [{"scenario": s} for s in ["legit_tx_burst", "honest_churn", "node_restart",
                                             "network_degradation"] for _ in range(4)]
        for v in ["squat", "restart"]:
            for lvl in ["low", "medium", "high"]:
                specs.append({"scenario": "eclipse", "intensity": lvl, "variant": v})
        specs += [{"scenario": "eclipse", "intensity": "medium", "variant": "restart"},
                  {"scenario": "eclipse", "intensity": "high", "variant": "squat"}]
        for lvl in ["low", "medium", "high", "low", "medium", "high", "medium", "high"]:
            specs.append({"scenario": "p2p_dos", "intensity": lvl})
        rng.shuffle(specs)
    for s in specs:
        sc = s["scenario"]
        s["scale"] = float(rng.uniform(0.7, 1.3))
        s["start"] = int(rng.integers(12, 17))
        s["length"] = int(rng.integers(22, 29)) if sc == "eclipse" else int(rng.integers(12, 19))
        if sc == "legit_tx_burst":
            s["rate"] = float(rng.uniform(150, 250))
        elif sc == "node_restart":
            s["downtime"] = float(rng.uniform(3, 8))
        elif sc == "eclipse":
            s["downtime"] = float(rng.uniform(3, 6))
        elif sc == "network_degradation":
            s["delay"] = float(rng.uniform(0.15, 0.3))
            s["drop"] = float(rng.uniform(0.02, 0.05))
        s["seed"] = int(rng.integers(1 << 30))
    return specs


def spawn(*args) -> subprocess.Popen:
    return subprocess.Popen(PY + ["-m", "lab.p2p_traffic", *map(str, args)], cwd=ROOT,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def kill_tree(p: subprocess.Popen | None):
    if p is None:
        return
    try:
        par = psutil.Process(p.pid)
        for c in par.children(recursive=True):
            c.kill()
        par.kill()
    except Exception:
        pass


def pin(pid: int):
    try:
        psutil.Process(pid).cpu_affinity(N.OTHER_CORES)
    except Exception:
        pass


def cleanup_leftovers(run_dir: Path):
    """Processes of an earlier, interrupted run (geth nodes, helpers)."""
    me = psutil.Process().pid
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            cmd = " ".join(p.info["cmdline"] or [])
            if p.info["pid"] == me:
                continue
            ours = ("geth" in (p.info["name"] or "").lower() and str(run_dir) in cmd) or \
                any(m in cmd for m in ("lab.relay", "lab.cl_driver", "lab.proxy", "lab.p2p_traffic"))
            if ours:
                p.kill()
        except Exception:
            pass


class Churn(threading.Thread):
    """Honest peers connect and disconnect on their own."""

    def __init__(self, net: N.Network, seed: int):
        super().__init__(daemon=True)
        self.net, self.rng, self.life = net, np.random.default_rng(seed), BASE_LIFE
        self.lock, self.stop_ev = threading.Lock(), threading.Event()
        now = time.time()
        self.st = {h: [True, now + self.rng.exponential(self.life)] for h in N.HONEST}

    def _link(self, h, up):
        try:
            self.net.honest_link(h, up)
        except Exception:
            pass

    def set_life(self, life: float):
        with self.lock:
            self.life, now = life, time.time()
            for s in self.st.values():
                if s[0]:
                    s[1] = now + self.rng.exponential(life)

    def all_up(self):
        with self.lock:
            now = time.time()
            for h, s in self.st.items():
                if not s[0]:
                    self._link(h, True)
                    s[0], s[1] = True, now + self.rng.exponential(self.life)

    def run(self):
        while not self.stop_ev.wait(0.5):
            with self.lock:
                now = time.time()
                for h, s in self.st.items():
                    if now < s[1]:
                        continue
                    if s[0]:
                        self._link(h, False)
                        s[0], s[1] = False, now + self.rng.uniform(10, 30)
                    else:
                        self._link(h, True)
                        s[0], s[1] = True, now + self.rng.exponential(self.life)


class Lab:
    def __init__(self, run_dir: Path, seed: int):
        self.run_dir = run_dir
        self.pause_path = run_dir / "cl_pause.json"
        self.pause([])
        (run_dir / "logs").mkdir(parents=True, exist_ok=True)
        self.net = N.Network(run_dir)
        self.net.init(fresh=True)
        self.helpers = []
        self.relay = self._helper(["-m", "lab.relay"], "relay.out")
        time.sleep(1.0)
        self.net.start()
        for a in N.ATTACKERS:          # attacker nodes are ordinary network participants
            self.add_peer(a, N.SPECS["prod"].enode())
        self.cl = self._helper(["-m", "lab.cl_driver", "--run-dir", str(run_dir)], "cl.out")
        self.access_log = run_dir / f"access-{time.strftime('%Y%m%d-%H%M%S')}.log"
        self.access_log.touch()
        self.proxy = self._helper(["-m", "lab.proxy", "--log", str(self.access_log)], "proxy.out")
        time.sleep(1.5)
        for h in N.HONEST:
            self.net.honest_link(h, True)
        self.churn = Churn(self.net, seed)
        self.coll = P2PCollector(run_dir, self.access_log)
        self.version = subprocess.run([self.net.geth, "version"], capture_output=True,
                                      text=True).stdout.strip().splitlines()[:2]
        st = self.settle(timeout=180)
        print(f"[p2p] network ready: {st}", flush=True)
        self.churn.start()

    def _helper(self, args, out):
        p = subprocess.Popen(PY + args, cwd=ROOT, stdout=open(self.run_dir / "logs" / out, "ab"),
                             stderr=subprocess.STDOUT)
        pin(p.pid)
        self.helpers.append(p)
        return p

    @property
    def victim(self) -> N.Node:
        return self.net.nodes["victim"]

    def pause(self, names):
        self.pause_path.write_text(json.dumps(list(names)))

    def add_peer(self, name, enode):
        try:
            r = self.net.nodes[name].rpc(timeout=5)
            r.call("admin_addPeer", [enode])
            r.close()
        except Exception:
            pass

    def call(self, name, method, params=(), timeout=3):
        try:
            r = self.net.nodes[name].rpc(timeout=timeout)
            out = r.call(method, list(params))
            r.close()
            return out
        except Exception:
            return None

    def status(self) -> dict:
        peers = self.call("victim", "admin_peers") or []
        keys = [p["enode"].split("//", 1)[1].split("@", 1)[0] for p in peers]
        head = {n: self.call(n, "eth_blockNumber") for n in ["prod", "victim"] + N.ATTACKERS}
        head = {n: int(h, 16) if h else -1 for n, h in head.items()}
        pool = self.call("victim", "txpool_status") or {}
        blk = self.call("prod", "eth_getBlockByNumber", ["latest", False]) or {}
        return {"honest": sum(k in N.KNOWN_PEER_KEYS for k in keys),
                "strangers": sum(k not in N.KNOWN_PEER_KEYS for k in keys),
                "lag": head["prod"] - head["victim"],
                "att_lag": max(head["prod"] - head[a] for a in N.ATTACKERS),
                "pending": int(pool.get("pending", "0x0"), 16),
                "basefee_gwei": round(int(blk.get("baseFeePerGas", "0x0"), 16) / 1e9, 2)}

    def settle(self, timeout: float = 150) -> dict:
        """Back to the normal state: honest peers connected, nothing left of the last event."""
        t_end = time.time() + timeout
        while True:
            st = self.status()
            ok = (st["honest"] >= 5 and st["strangers"] == 0 and 0 <= st["lag"] <= 1
                  and st["att_lag"] <= 3 and st["pending"] < 500 and st["basefee_gwei"] < 5)
            if ok or time.time() > t_end:
                st["ok"] = ok
                return st
            time.sleep(2)

    def stop(self):
        self.churn.stop_ev.set()
        self.coll.stop()
        for p in self.helpers:
            kill_tree(p)
        self.net.stop()


class Event:
    """Starts and stops the scenario's event."""

    def __init__(self, lab: Lab, spec: dict, eid: int, dur: float):
        self.lab, self.spec, self.eid, self.dur = lab, spec, eid, dur
        self.procs, self.timers, self.info = [], [], {}
        self.attackers: list[str] = []
        self.threads: list[threading.Thread] = []

    def _restart(self, downtime: float, attackers: list[str]):
        v = self.lab.victim
        self.info["stop_t"] = time.time()
        v.stop()
        time.sleep(downtime)
        v.start(wait=90)
        self.info["ready_t"] = time.time()
        for a in attackers:           # straight into the free slots
            self.lab.net.attacker_link(a, True)
        self.info["attackers_t"] = time.time()

    def _thread(self, fn, *args):
        t = threading.Thread(target=fn, args=args, daemon=True)
        t.start()
        self.threads.append(t)

    def _link(self, a):
        try:
            self.lab.net.attacker_link(a, True)
            self.info.setdefault("links_t", []).append(time.time())
        except Exception:
            pass

    def begin(self):
        s, sc = self.spec, self.spec["scenario"]
        self.info["begin_t"] = time.time()
        if sc == "legit_tx_burst":
            self.procs.append(spawn("burst", "--rate", f"{s['rate']:.1f}", "--duration", self.dur,
                                    "--seed", s["seed"]))
        elif sc == "honest_churn":
            self.lab.churn.set_life(CHURN_LIFE)
        elif sc == "network_degradation":
            relay(f"/set?name={HON}&delay={s['delay']:.3f}&drop={s['drop']:.3f}")
        elif sc == "node_restart":
            self._thread(self._restart, s["downtime"], [])
        elif sc == "eclipse":
            n = ECLIPSE_NODES[s["intensity"]]
            self.attackers = N.ATTACKERS[:n]
            # stale view from now on: the attackers stop following the chain, and the
            # victim's (modelled) beacon side is eclipsed too, so no new head reaches it
            self.lab.pause(self.attackers + ["victim"])
            if s["variant"] == "restart":
                self._thread(self._restart, s["downtime"], self.attackers)
            else:                                 # staggered: one redial every 35/n s
                for j, a in enumerate(self.attackers):
                    t = threading.Timer(j * REDIAL_S / n, self._link, args=(a,))
                    t.daemon = True
                    t.start()
                    self.timers.append(t)
        elif sc == "p2p_dos":
            self.attackers = ["a0"]
            self._link("a0")
            n_acc = 120 * max(1, -(-FLOOD_RATE[s["intensity"]] // 300))
            self.procs.append(spawn("flood", "--rate", FLOOD_RATE[s["intensity"]], "--nodes", "a0",
                                    "--offset", (self.eid * n_acc) % 2400, "--duration", self.dur,
                                    "--seed", s["seed"]))

    def finish(self):
        sc = self.spec["scenario"]
        self.info.setdefault("finish_t", time.time())
        for t in self.timers:
            t.cancel()
        for p in self.procs:
            kill_tree(p)
        if sc == "honest_churn":
            self.lab.churn.set_life(BASE_LIFE)
        elif sc == "network_degradation":
            relay(f"/set?name={HON}&delay=0&drop=0")
        for a in self.attackers:
            try:
                self.lab.net.attacker_link(a, False)
            except Exception:
                pass
        if sc == "eclipse":
            self.lab.pause([])

    def cleanup(self):
        for t in self.threads:
            t.join(120)
        self.finish()
        if self.spec["scenario"] == "p2p_dos":
            # the attacker node still holds flood transactions it never gossiped:
            # restart it without its journal so the next episode starts clean
            a0 = self.lab.net.nodes["a0"]
            a0.stop()
            a0.wipe_txpool_journal()
            a0.start(wait=60)
            self.lab.add_peer("a0", N.SPECS["prod"].enode())


def record_episode(lab: Lab, eid: int, spec: dict, windows: int):
    ws, sc = L.WINDOW_SECONDS, spec["scenario"]
    bg = spawn("background", "--scale", f"{spec['scale']:.3f}",
               "--duration", windows * ws + L.WARMUP_SECONDS + 10, "--seed", spec["seed"] % 100000)
    time.sleep(L.WARMUP_SECONDS)
    start, end = spec["start"], min(windows, spec["start"] + spec["length"])
    ev = Event(lab, spec, eid, (end - start) * ws)
    t0 = time.time()
    lab.coll.reset(t0, lab.victim.pid)
    rows = []
    try:
        for k in range(windows):
            if sc != "normal" and k == start:
                ev.begin()
            if sc != "normal" and k == end:
                ev.finish()
            LR.sleep_until(t0 + (k + 1) * ws)
            row = lab.coll.window(t0 + k * ws, t0 + (k + 1) * ws, lab.victim.pid)
            row["t"] = k
            rows.append(row)
    finally:
        kill_tree(bg)
        if sc != "normal":
            ev.cleanup()
    if sc == "node_restart":
        end = min(windows, int((ev.info.get("ready_t", t0 + windows * ws) - t0) // ws) + 3)
    df = pd.DataFrame(rows)
    is_attack = sc in ("eclipse", "p2p_dos")
    kind = "attack" if is_attack else ("normal" if sc == "normal" else "benign")
    df.insert(0, "episode_id", eid)
    df["scenario"], df["kind"] = sc, kind
    df["intensity"] = spec.get("intensity", "")
    df["variant"] = spec.get("variant", "")
    strength = {"legit_tx_burst": spec.get("rate", 0) / 250, "honest_churn": 1.0,
                "node_restart": spec.get("downtime", 0) / 8,
                "network_degradation": spec.get("delay", 0) / 0.3}.get(sc, 0.0)
    df["strength"] = strength if kind == "benign" else 0.0
    df["event_start"] = -1 if sc == "normal" else start
    df["event_end"] = -1 if sc == "normal" else end
    in_ev = (df["t"] >= start) & (df["t"] < end)
    df["label"] = np.where(is_attack & in_ev, sc, "normal")
    info = {**spec, "episode_id": eid, "t0": t0, "event_start": int(df["event_start"].iloc[0]),
            "event_end": int(df["event_end"].iloc[0]),
            **{k: (round(v - t0, 2) if isinstance(v, float) else [round(x - t0, 2) for x in v])
               for k, v in ev.info.items()}}
    return df, info


def summary_line(df: pd.DataFrame, info: dict) -> str:
    ev = df[(df["t"] >= info["event_start"]) & (df["t"] < info["event_end"])] \
        if info["event_start"] >= 0 else df

    def m(c, f="{:.2f}"):
        v = ev[c].mean() if c in ev else np.nan
        return "nan" if pd.isna(v) else f.format(v)
    return (f"peers={m('peer_count', '{:.1f}')} att={m('peers_attacker', '{:.1f}')} "
            f"known={m('obs_known_peer_share')} uniq={m('obs_unique_subnet_ratio')} "
            f"lag={ev['obs_head_lag_blocks'].max():.0f} imp={m('obs_block_import_ms', '{:.0f}')}ms "
            f"msg={m('p2p_msg_rate', '{:.0f}')}/s ann={m('tx_announce_rate', '{:.0f}')}/s "
            f"kbps={m('p2p_ingress_kbps', '{:.0f}')} dialf={m('dial_failures', '{:.1f}')} "
            f"churn={m('peer_churn', '{:.1f}')} cpu={m('cpu_pct', '{:.0f}')}% "
            f"geth={m('obs_geth_cpu_pct', '{:.0f}')}% topsrc={m('obs_top_src_ip_share')} "
            f"dom={m('obs_dominant_msg_share')} pool={m('pool_pending', '{:.0f}')}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--only", default="", help="comma list, e.g. eclipse:restart:high (test run)")
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--run-dir", default=str(ROOT.parent / "tools" / "p2p-run"))
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    a.pilot = a.pilot or bool(a.only)
    windows = 40 if a.pilot else WINDOWS
    plan = make_plan(rng, a.pilot, a.only)
    run_dir = Path(a.run_dir).resolve()
    run_dir.mkdir(parents=True, exist_ok=True)
    out = Path(a.out) if a.out else ROOT / "data" / "p2p" / ("p2p_pilot.csv" if a.pilot else "p2p_dataset.csv")
    out.parent.mkdir(parents=True, exist_ok=True)
    frames, infos = LR.load_done(out, plan, windows) if a.resume else ([], [])
    first = len(frames)
    if first:
        print(f"[p2p] resume: {first} episodes kept, {len(plan) - first} to record", flush=True)
    try:
        psutil.Process().cpu_affinity(N.OTHER_CORES)
    except Exception:
        pass
    cleanup_leftovers(run_dir)
    t_start = time.time()
    lab = Lab(run_dir, a.seed)

    def write_meta():
        meta = {"geth_version": lab.version, "nodes": list(N.SPECS), "victim_max_peers": N.VICTIM_MAX_PEERS,
                "window_seconds": L.WINDOW_SECONDS, "episode_windows": windows,
                "duration_s": round(time.time() - t_start, 1), "resumed_at_episode": first,
                "episodes": infos}
        out.with_suffix(".json").write_text(json.dumps(meta, indent=1), encoding="utf-8")

    try:
        for eid, spec in enumerate(plan):
            if eid < first:
                continue
            df, info = record_episode(lab, eid, spec, windows)
            st = lab.settle()
            info["settle"] = st
            frames.append(df)
            infos.append(info)
            full = LR.assign_folds(pd.concat(frames, ignore_index=True), 4, a.seed)
            full.to_csv(out, index=False)
            write_meta()
            print(f"[p2p] ep {eid + 1:>2}/{len(plan)} {spec['scenario']:<19}{spec.get('variant', ''):<8}"
                  f"{spec.get('intensity', ''):<7}{summary_line(df, info)} "
                  f"settle={'ok' if st['ok'] else st} ({time.time() - t_start:.0f} s)", flush=True)
    finally:
        lab.stop()
        write_meta()
    print(f"[p2p] done: {len(infos)} episodes ({len(infos) - first} this run, "
          f"{time.time() - t_start:.0f} s) -> {out}", flush=True)


if __name__ == "__main__":
    main()
