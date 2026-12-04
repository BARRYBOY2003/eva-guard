"""Record real episodes on a local geth node (the "real lab").

    py -3.12 -X utf8 scripts/lab_record.py                # full campaign (~55 min)
    py -3.12 -X utf8 scripts/lab_record.py --pilot        # 3 short episodes (~5 min)
    py -3.12 -X utf8 scripts/lab_record.py --resume       # continue a cut campaign

What runs (all on 127.0.0.1, nothing leaves the machine):
    geth --dev (no P2P)  <-  RPC proxy with access log  <-  traffic generators
Each episode: 6 s warm-up, then 40 windows of 2 s. Normal clients run all the
time; at a random window the event starts (legitimate tx burst, indexer
backfill, node restart, or RPC flood from non allow-listed addresses).
Output: data/lab/lab_dataset.csv (same columns as the simulator) and
data/lab/lab_dataset.json (episode plan, timings, geth version, chain size).
The plan only depends on --seed, so --resume keeps the complete episodes already
in the CSV and records the remaining ones on a fresh node start.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from lab import common as L  # noqa: E402
from lab.collector import LogTail, Probe, System, window_row  # noqa: E402
from lab.geth_node import GethNode, setup_chain  # noqa: E402

PY = [sys.executable, "-X", "utf8"]
FLOOD_THREADS = {"heavy": {"low": 2, "medium": 4, "high": 8},
                 "light": {"low": 1, "medium": 2, "high": 4},
                 "distributed": {"low": 4, "medium": 8, "high": 12}}


def make_plan(rng: np.random.Generator, pilot: bool) -> list[dict]:
    if pilot:
        specs = [{"scenario": "normal"},
                 {"scenario": "rpc_flood", "intensity": "medium", "variant": "heavy"},
                 {"scenario": "indexer_backfill", "threads": 2}]
    else:
        specs = [{"scenario": "normal"} for _ in range(9)]
        specs += [{"scenario": "legit_tx_burst", "rate": float(rng.uniform(20, 60))} for _ in range(5)]
        specs += [{"scenario": "indexer_backfill", "threads": int(rng.integers(1, 4))} for _ in range(5)]
        specs += [{"scenario": "node_restart", "downtime": float(rng.uniform(3, 8))} for _ in range(5)]
        for lvl in ["low", "medium", "high"]:
            for v in ["heavy", "light", "distributed", "heavy"]:
                specs.append({"scenario": "rpc_flood", "intensity": lvl, "variant": v})
        rng.shuffle(specs)
    for s in specs:
        s["scale"] = float(rng.uniform(0.7, 1.3))           # load level of the normal clients
        s["start"] = int(rng.integers(12, 17))
        s["length"] = int(rng.integers(12, 19))
    return specs


def traffic(*args) -> subprocess.Popen:
    return subprocess.Popen(PY + ["-m", "lab.traffic", *map(str, args)], cwd=ROOT,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def sleep_until(t: float):
    d = t - time.time()
    if d > 0:
        time.sleep(d)


_EV = [None]


def _windows(sc, spec, eid, node, tail, probe, sysm, windows, start, end, dur, t0, restart):
    ws, rows, ev = L.WINDOW_SECONDS, [], None
    _EV[0] = None
    for k in range(windows):
        if sc != "normal" and k == start:
            if sc == "legit_tx_burst":
                ev = _EV[0] = traffic("tx_burst", "--rate", f"{spec['rate']:.1f}", "--duration", dur, "--seed", eid)
            elif sc == "indexer_backfill":
                ev = _EV[0] = traffic("backfill", "--threads", spec["threads"], "--duration", dur)
            elif sc == "rpc_flood":
                n = FLOOD_THREADS[spec["variant"]][spec["intensity"]]
                ev = _EV[0] = traffic("flood", "--variant", spec["variant"], "--threads", n,
                                      "--duration", dur, "--seed", eid)
            elif sc == "node_restart":
                def _restart():
                    restart["stop_t"] = time.time()
                    node.stop()
                    time.sleep(spec["downtime"])
                    node.start(wait=90)
                    restart["ready_t"] = time.time()
                threading.Thread(target=_restart, daemon=True).start()
        if ev is not None and k == end:
            ev.terminate()
        sleep_until(t0 + (k + 1) * ws)
        sysm.attach(node.pid)
        sm = sysm.snapshot()
        time.sleep(0.35)                  # let the proxy flush its log
        lo, hi = t0 + k * ws, t0 + (k + 1) * ws
        row = window_row(tail.take(lo, hi), sm, probe.take(lo, hi))
        row["t"] = k
        rows.append(row)
    return rows, ev


def record_episode(eid: int, spec: dict, node: GethNode, tail: LogTail, probe: Probe,
                   sysm: System, windows: int) -> tuple[pd.DataFrame, dict]:
    ws = L.WINDOW_SECONDS
    sc = spec["scenario"]
    normal = traffic("normal", "--scale", f"{spec['scale']:.3f}",
                     "--duration", windows * ws + L.WARMUP_SECONDS + 10, "--seed", eid + 1)
    time.sleep(L.WARMUP_SECONDS)
    start, end = spec["start"], min(windows, spec["start"] + spec["length"])
    t0 = time.time()
    tail.take(0, t0)
    probe.take(0, t0)
    sysm.attach(node.pid)
    sysm.snapshot()
    restart = {}
    dur = (end - start) * ws
    try:
        rows, ev = _windows(sc, spec, eid, node, tail, probe, sysm, windows, start, end, dur, t0, restart)
    finally:
        normal.terminate()
        if _EV[0] is not None and _EV[0].poll() is None:
            _EV[0].terminate()
    if sc == "node_restart":
        while "ready_t" not in restart:
            time.sleep(0.5)
        end = min(windows, int((restart["ready_t"] - t0) // ws) + 3)
    df = pd.DataFrame(rows)
    is_attack = sc in ("rpc_flood",)
    kind = "attack" if is_attack else ("normal" if sc == "normal" else "benign")
    df.insert(0, "episode_id", eid)
    df["scenario"] = sc
    df["kind"] = kind
    df["intensity"] = spec.get("intensity", "")
    df["variant"] = spec.get("variant", "")
    strength = {"legit_tx_burst": spec.get("rate", 0) / 60, "indexer_backfill": spec.get("threads", 0) / 3,
                "node_restart": spec.get("downtime", 0) / 8}.get(sc, 0.0)
    df["strength"] = strength if kind == "benign" else 0.0
    df["event_start"] = -1 if sc == "normal" else start
    df["event_end"] = -1 if sc == "normal" else end
    in_ev = (df["t"] >= start) & (df["t"] < end)
    df["label"] = np.where(is_attack & in_ev, sc, "normal")
    info = {**spec, "episode_id": eid, "t0": t0, "t_end": t0 + windows * ws,
            "event_start": int(df["event_start"].iloc[0]), "event_end": int(df["event_end"].iloc[0]),
            **{f"restart_{k}": v - t0 for k, v in restart.items()}}
    return df, info


def assign_folds(df: pd.DataFrame, k: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    fold = {}
    for _, grp in df.groupby(["scenario", "intensity"])["episode_id"]:
        ids = np.array(sorted(grp.unique()))
        rng.shuffle(ids)
        off = int(rng.integers(k))
        for j, e in enumerate(ids):
            fold[e] = (j + off) % k
    df["fold"] = df["episode_id"].map(fold)
    return df


def load_done(out: Path, plan: list[dict], windows: int) -> tuple[list[pd.DataFrame], list[dict]]:
    """Complete episodes of a cut campaign (same seed, hence same plan)."""
    if not out.exists():
        return [], []
    prev = pd.read_csv(out).drop(columns=["fold"], errors="ignore")
    for c in ("intensity", "variant"):
        prev[c] = prev[c].fillna("")
    old = {}
    meta = out.with_suffix(".json")
    if meta.exists():
        old = {i["episode_id"]: i for i in json.loads(meta.read_text(encoding="utf-8")).get("episodes", [])}
    frames, infos = [], []
    for eid, spec in enumerate(plan):
        ep = prev[prev["episode_id"] == eid]
        if len(ep) != windows or ep["scenario"].iloc[0] != spec["scenario"]:
            break
        frames.append(ep.reset_index(drop=True))
        infos.append(old.get(eid, {**spec, "episode_id": eid, "event_start": int(ep["event_start"].iloc[0]),
                                   "event_end": int(ep["event_end"].iloc[0])}))
    return frames, infos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--resume", action="store_true", help="keep the complete episodes already recorded")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--run-dir", default=str(ROOT.parent / "tools" / "lab-run"))
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    windows = 30 if a.pilot else L.EPISODE_WINDOWS
    plan = make_plan(rng, a.pilot)
    if a.pilot:
        for s in plan:
            s["start"], s["length"] = 10, 12
    run_dir = Path(a.run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    out = Path(a.out) if a.out else ROOT / "data" / "lab" / ("lab_pilot.csv" if a.pilot else "lab_dataset.csv")
    out.parent.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    access_log = run_dir / f"access-{stamp}.log"
    access_log.touch()
    frames, infos = load_done(out, plan, windows) if a.resume else ([], [])
    first = len(frames)
    if first:
        print(f"[lab] resume: {first} episodes kept, {len(plan) - first} to record", flush=True)

    node = GethNode(run_dir / "geth-data", log_path=run_dir / "geth.log").start()
    version = subprocess.run([node.geth, "version"], capture_output=True, text=True).stdout
    chain = setup_chain(log_txs=300)
    proxy = subprocess.Popen(PY + ["-m", "lab.proxy", "--log", str(access_log)], cwd=ROOT,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    tail, probe, sysm = LogTail(access_log), Probe(), System()
    probe.start()
    t_start = time.time()

    def write_meta():
        meta = {"geth_version": version.strip().splitlines()[:2], "chain_at_start": chain,
                "window_seconds": L.WINDOW_SECONDS, "episode_windows": windows,
                "duration_s": round(time.time() - t_start, 1), "access_log": access_log.name,
                "resumed_at_episode": first, "episodes": infos}
        out.with_suffix(".json").write_text(json.dumps(meta, indent=1), encoding="utf-8")

    try:
        for eid, spec in enumerate(plan):
            if eid < first:
                continue
            df, info = record_episode(eid, spec, node, tail, probe, sysm, windows)
            frames.append(df)
            infos.append(info)
            full = assign_folds(pd.concat(frames, ignore_index=True), 4, a.seed)
            full.to_csv(out, index=False)
            write_meta()
            ev = df[(df["t"] >= info["event_start"]) & (df["t"] < info["event_end"])] \
                if info["event_start"] >= 0 else df
            print(f"[lab] ep {eid + 1:>2}/{len(plan)} {spec['scenario']:<17}"
                  f"{spec.get('variant', ''):<12}{spec.get('intensity', ''):<7}"
                  f"rate={ev['rpc_rate'].mean():7.1f}/s p95={ev['rpc_latency_p95_ms'].mean():7.1f} ms "
                  f"err={ev['rpc_error_rate'].mean():.3f} top={ev['obs_rpc_top_client_share'].mean():.2f} "
                  f"known={ev['obs_rpc_known_client_share'].mean():.2f} "
                  f"probe={ev['obs_probe_latency_ms'].mean():6.1f} ms "
                  f"gethcpu={ev['obs_geth_cpu_pct'].mean():5.1f} % "
                  f"({time.time() - t_start:.0f} s)", flush=True)
            time.sleep(2)
    finally:
        probe.stop_ev.set()
        proxy.terminate()
        node.stop()
        write_meta()
    # keep a short excerpt of the real proxy log (first flood of this run) as evidence
    flood = next((i for i in infos if i["scenario"] == "rpc_flood" and "t0" in i
                  and i["episode_id"] >= first), None)
    if flood:
        lo = flood["t0"] + flood["event_start"] * L.WINDOW_SECONDS
        lines = []
        with open(access_log, encoding="ascii", errors="replace") as f:
            for line in f:
                if float(line.split(",", 1)[0]) >= lo:
                    lines.append(line)
                    if len(lines) >= 3000:
                        break
        (out.parent / (out.stem + "_access_sample.csv")).write_text(
            "time,client_ip,method,latency_ms,status\n" + "".join(lines), encoding="ascii")
    print(f"[lab] done: {len(infos)} episodes ({len(infos) - first} this run, "
          f"{time.time() - t_start:.0f} s) -> {out}", flush=True)


if __name__ == "__main__":
    main()
