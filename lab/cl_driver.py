"""Minimal consensus-layer driver for the private lab chain.

geth is an execution client: since the Merge it only builds and imports blocks
when a consensus client tells it to, through the engine API. This driver plays
the beacon node's role for the whole lab network:

    every 2 s slot
      producer: engine_forkchoiceUpdatedV3(head, payload attributes)
                engine_getPayloadV4  -> new block (with the txpool content)
                engine_newPayloadV4 + forkchoiceUpdatedV3(new head)
      followers (reference, honest, victim, attackers):
                engine_newPayloadV4 + forkchoiceUpdatedV3(new head)

A follower that is down (victim restart) just misses the calls. When it comes
back, the next newPayload has an unknown parent (status SYNCING) and the
forkchoice update starts geth's own beacon sync, which downloads the missing
headers and bodies from its P2P peers.

Simplifications (documented in the report): no attestations or finality (safe
and finalized hashes stay zero), random beacon-block roots, one proposer.

Run: python -m lab.cl_driver --run-dir <dir>
"""
from __future__ import annotations

import argparse
import json
import os
import queue
import threading
import time
from pathlib import Path

from . import p2pnet as N

ZERO = "0x" + "00" * 32
FEE_RECIPIENT = "0x" + "fe" * 20


class Follower(threading.Thread):
    def __init__(self, name: str, port: int, secret: bytes, timing_csv: Path | None = None):
        super().__init__(daemon=True)
        self.name_ = name
        self.eng = N.Engine(port, secret, timeout=20)
        self.q: queue.Queue = queue.Queue()
        self.last_status = "-"
        self.errors = 0
        # the victim's block import time, as a consensus client measures it
        # (duration of engine_newPayload: full execution and validation of the block)
        self.timing = open(timing_csv, "a", buffering=1) if timing_csv else None

    def run(self):
        while True:
            payload, root, reqs, fcs = self.q.get()
            # drop stale jobs if the follower is late: only the newest block matters to a CL
            while not self.q.empty():
                try:
                    payload, root, reqs, fcs = self.q.get_nowait()
                except queue.Empty:
                    break
            try:
                t0 = time.time()
                st = self.eng.call("engine_newPayloadV4", [payload, [], root, reqs])
                ms = (time.time() - t0) * 1000
                self.eng.call("engine_forkchoiceUpdatedV3", [fcs, None])
                self.last_status = st.get("status", "?")
                if self.timing:
                    self.timing.write(f"{time.time():.3f},{int(payload['blockNumber'], 16)},"
                                      f"{ms:.2f},{self.last_status},{len(payload['transactions'])}" + "\n")
            except Exception as e:     # node down or busy: a real CL would retry next slot
                self.errors += 1
                self.last_status = f"down:{type(e).__name__}"
                self.eng.close()


def run(run_dir: Path, slots: int | None = None):
    net = N.Network(run_dir)
    secret = net.secret
    prod = N.Engine(N.SPECS["prod"].auth, secret, timeout=30)
    timing_csv = run_dir / "logs" / "victim_newpayload.csv"
    followers = {s.name: Follower(s.name, s.auth, secret,
                                  timing_csv if s.name == "victim" else None)
                 for s in N.node_specs() if s.name != "prod"}
    for f in followers.values():
        f.start()

    from . import common as L
    r = L.Rpc(N.SPECS["prod"].http, timeout=10)
    blk = r.call("eth_getBlockByNumber", ["latest", False])
    head, head_ts, number = blk["hash"], int(blk["timestamp"], 16), int(blk["number"], 16)
    r.close()
    status_path = run_dir / "cl_status.json"
    log = open(run_dir / "logs" / "cl_driver.log", "a", buffering=1)
    t_next = time.time()
    k = 0
    while slots is None or k < slots:
        t_next += N.BLOCK_SECONDS
        try:
            ts = max(int(time.time()), head_ts + 1)
            fcs = {"headBlockHash": head, "safeBlockHash": ZERO, "finalizedBlockHash": ZERO}
            attrs = {"timestamp": hex(ts), "prevRandao": "0x" + os.urandom(32).hex(),
                     "suggestedFeeRecipient": FEE_RECIPIENT, "withdrawals": [],
                     "parentBeaconBlockRoot": "0x" + os.urandom(32).hex()}
            res = prod.call("engine_forkchoiceUpdatedV3", [fcs, attrs])
            pid = res.get("payloadId")
            if not pid:
                raise RuntimeError(f"no payload id: {res}")
            time.sleep(min(0.8, max(0.0, t_next - time.time() - 0.6)))
            env = prod.call("engine_getPayloadV4", [pid])
            payload, reqs = env["executionPayload"], env.get("executionRequests", [])
            root = attrs["parentBeaconBlockRoot"]
            st = prod.call("engine_newPayloadV4", [payload, [], root, reqs])
            if st.get("status") != "VALID":
                raise RuntimeError(f"producer rejected its block: {st}")
            new_fcs = {"headBlockHash": payload["blockHash"], "safeBlockHash": ZERO,
                       "finalizedBlockHash": ZERO}
            prod.call("engine_forkchoiceUpdatedV3", [new_fcs, None])
            head, head_ts, number = payload["blockHash"], int(payload["timestamp"], 16), \
                int(payload["blockNumber"], 16)
            # nodes listed in cl_pause.json stop following the chain (eclipse attackers
            # keep a stale head and cannot serve recent blocks)
            try:
                paused = set(json.loads((run_dir / "cl_pause.json").read_text()))
            except Exception:
                paused = set()
            for n, f in followers.items():
                if n not in paused:
                    f.q.put((payload, root, reqs, new_fcs))
            ntx = len(payload["transactions"])
            log.write(f"{time.time():.3f} block {number} txs={ntx} gas={int(payload['gasUsed'], 16)}\n")
            if k % 5 == 0:
                status_path.write_text(json.dumps({
                    "t": time.time(), "number": number, "hash": head,
                    "followers": {n: f.last_status for n, f in followers.items()}}))
        except Exception as e:
            log.write(f"{time.time():.3f} slot error: {e}\n")
            prod.close()
        k += 1
        time.sleep(max(0.0, t_next - time.time()))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--slots", type=int, default=None)
    a = ap.parse_args()
    run(Path(a.run_dir), a.slots)
