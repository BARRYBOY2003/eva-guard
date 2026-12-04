"""Transaction and RPC traffic for the P2P lab (all real, signed transactions).

    python -m lab.p2p_traffic background --scale 1.0
    python -m lab.p2p_traffic burst --rate 200
    python -m lab.p2p_traffic flood --rate 600 --nodes a0 --offset 0

Roles
- background: ordinary users (about 15 tx/s, Poisson) send signed transfers to
              the honest nodes; the transactions reach the victim by P2P gossip.
              The allow-listed RPC clients of the victim (lab.traffic profiles)
              query it through the proxy; the relayer submits signed raw
              transactions there.
- burst:      legit_tx_burst, a benign peak of transfers (150-250 tx/s) from many
              legitimate accounts, sent to the honest nodes.
- flood:      p2p_dos, the attacker pushes a stream of valid, well-paid transfers
              into its own nodes, which gossip them to the victim over RLPx
              (transaction spam / mempool flooding). Several signing workers keep
              the rate.
Every process stops on SIGTERM or after --duration seconds.
"""
from __future__ import annotations

import argparse
import http.client
import json
import multiprocessing as mp
import random
import threading
import time

import psutil

from . import common as L
from . import p2pnet as N
from . import traffic as T
from .ethcrypto import Signer

GWEI = 10 ** 9
FLOOD_GAS_PRICE = 100 * GWEI


def pin_helpers():
    try:
        psutil.Process().cpu_affinity(N.OTHER_CORES)
    except Exception:
        pass


class Http:
    def __init__(self, port: int, timeout: float = 20):
        self.port, self.timeout, self.c = port, timeout, None

    def batch(self, calls: list[tuple[str, list]]):
        body = json.dumps([{"jsonrpc": "2.0", "id": i, "method": m, "params": p}
                           for i, (m, p) in enumerate(calls)])
        for attempt in (0, 1):
            try:
                if self.c is None:
                    self.c = http.client.HTTPConnection(L.HOST, self.port, timeout=self.timeout)
                self.c.request("POST", "/", body, {"Content-Type": "application/json"})
                out = json.loads(self.c.getresponse().read())
                return sorted(out, key=lambda r: r.get("id", 0)) if isinstance(out, list) else []
            except Exception:
                self.close()
                if attempt:
                    return None

    def close(self):
        if self.c is not None:
            try:
                self.c.close()
            except Exception:
                pass
        self.c = None


def pending_nonces(addrs: list[str], port: int | None = None) -> dict[str, int]:
    h = Http(port or N.SPECS["prod"].http)
    out = {}
    for i in range(0, len(addrs), 200):
        part = addrs[i:i + 200]
        res = h.batch([("eth_getTransactionCount", [a, "pending"]) for a in part]) or []
        for a, r in zip(part, res):
            out[a] = int(r.get("result", "0x0"), 16)
    h.close()
    return out


class GasOracle(threading.Thread):
    """Wallet-like fee estimate: 2 x the node's eth_gasPrice suggestion."""

    def __init__(self, stop: threading.Event):
        super().__init__(daemon=True)
        self.stop, self.price = stop, 2 * GWEI
        self.rpc = L.Rpc(N.SPECS["prod"].http, timeout=5)
        self.refresh()

    def refresh(self):
        try:
            self.price = max(GWEI, 2 * int(self.rpc.call("eth_gasPrice"), 16))
        except Exception:
            pass

    def run(self):
        while not self.stop.wait(2.0):
            self.refresh()


def legit_stream(rate: float, signers: list[Signer], ports: list[int], seed: int,
                 stop: threading.Event, oracle: GasOracle):
    """Poisson stream of signed transfers spread over the given RPC endpoints."""
    rng = random.Random(seed)
    nonces = pending_nonces([s.addr for s in signers])
    conns = {p: Http(p) for p in ports}
    tick = 0.1
    t_next = time.time()
    while not stop.is_set():
        n = _poisson(rng, rate * tick)
        per_port: dict[int, list] = {}
        for _ in range(n):
            s = rng.choice(signers)
            to = rng.choice(signers).addr
            raw = s.sign_legacy(N.CHAIN_ID, nonces[s.addr], oracle.price, 21000, to,
                                rng.randint(1, 10 ** 15))
            nonces[s.addr] += 1
            per_port.setdefault(rng.choice(ports), []).append(("eth_sendRawTransaction",
                                                               ["0x" + raw.hex()]))
        for p, calls in per_port.items():
            res = conns[p].batch(calls)
            if res is None or any("error" in r and "known" not in str(r["error"]) for r in res):
                # node down or nonce conflict: resync nonces from the producer's pool
                nonces = pending_nonces([s.addr for s in signers])
        t_next += tick
        stop.wait(max(0.0, t_next - time.time()))


def _poisson(rng: random.Random, lam: float) -> int:
    if lam > 30:
        return max(0, int(round(rng.gauss(lam, lam ** 0.5))))
    k, p, l_ = 0, 1.0, pow(2.718281828459045, -lam)
    while True:
        p *= rng.random()
        if p <= l_:
            return k
        k += 1


# --- RPC clients of the victim (through the proxy) -----------------------------
def patch_rpc_clients(relayer: Signer, oracle: GasOracle):
    """lab.traffic's relayer uses eth_sendTransaction (node-managed key). On the
    private chain the node holds no key, so the relayer signs its own raw txs."""
    state = {"nonce": pending_nonces([relayer.addr], L.GETH_HTTP_PORT).get(relayer.addr, 0)}
    orig_build, orig_do = T.build, T.do

    def build(name, rng):
        if name == "sendTx":
            raw = relayer.sign_legacy(N.CHAIN_ID, state["nonce"], oracle.price, 21000,
                                      relayer.addr, 1)
            state["nonce"] += 1
            return "eth_sendRawTransaction", ["0x" + raw.hex()]
        return orig_build(name, rng)

    def do(rpc, method, params):
        out = orig_do(rpc, method, params)
        if method == "eth_sendRawTransaction":
            if isinstance(out, str):
                with T.LOCK:
                    T.STATE["txs"].append(out)
                    del T.STATE["txs"][:-200]
            else:     # rejected (nonce gap after a restart...): resync from the node it uses
                n = pending_nonces([relayer.addr], L.GETH_HTTP_PORT).get(relayer.addr)
                if n is not None:
                    state["nonce"] = n
        return out

    T.build, T.do = build, do


def run_background(scale: float, seed: int, stop: threading.Event):
    oracle = GasOracle(stop)
    oracle.start()
    legit = N.legit_signers()
    T.STATE["acct"] = legit[40].addr
    try:
        r = L.Rpc(L.GETH_HTTP_PORT, timeout=5)
        T.STATE["head"] = int(r.call("eth_blockNumber"), 16)
        r.close()
    except Exception:
        pass
    patch_rpc_clients(legit[40], oracle)
    T.STOP = stop
    T.run_normal(scale, seed)
    honest_ports = [N.SPECS[n].http for n in N.HONEST]
    legit_stream(15.0 * scale, legit[:40], honest_ports, seed, stop, oracle)


def run_burst(rate: float, seed: int, stop: threading.Event):
    oracle = GasOracle(stop)
    oracle.start()
    legit = N.legit_signers()[41:]
    honest_ports = [N.SPECS[n].http for n in N.HONEST]
    # signing ~250 tx/s needs about a quarter of a core: one thread per 100 tx/s
    k = max(1, int(rate // 100) + 1)
    parts = [legit[i::k] for i in range(k)]
    ths = [threading.Thread(target=legit_stream, args=(rate / k, parts[i], honest_ports,
                                                        seed * 10 + i, stop, oracle), daemon=True)
           for i in range(k)]
    for t in ths:
        t.start()
    for t in ths:
        t.join()


# --- flood ------------------------------------------------------------------------
def _flood_worker(rate: float, keys: list[bytes], ports: list[int], seed: int, duration: float):
    pin_helpers()
    signers = [Signer(k) for k in keys]
    nonces = pending_nonces([s.addr for s in signers])
    rng = random.Random(seed)
    conns = [Http(p, timeout=30) for p in ports]
    batch = 40
    t_end = time.time() + duration
    t_next = time.time()
    i = 0
    while time.time() < t_end:
        calls = []
        for _ in range(batch):
            s = signers[i % len(signers)]
            i += 1
            raw = s.sign_legacy(N.CHAIN_ID, nonces[s.addr], FLOOD_GAS_PRICE, 21000,
                                signers[rng.randrange(len(signers))].addr, 1)
            nonces[s.addr] += 1
            calls.append(("eth_sendRawTransaction", ["0x" + raw.hex()]))
        conns[i // batch % len(conns)].batch(calls)
        t_next += batch / rate
        time.sleep(max(0.0, t_next - time.time()))


def run_flood(rate: float, nodes: list[str], offset: int, duration: float, seed: int):
    keys = N.flood_keys()
    n_workers = max(1, -(-int(rate) // 300))          # ~300 signed tx/s per worker
    per_worker = 120                                   # accounts per worker
    ports = [N.SPECS[n].http for n in nodes]
    procs = []
    for w in range(n_workers):
        lo = (offset + w * per_worker) % len(keys)
        ks = (keys + keys)[lo:lo + per_worker]
        p = mp.Process(target=_flood_worker, args=(rate / n_workers, ks, ports, seed * 10 + w,
                                                   duration), daemon=True)
        p.start()
        procs.append(p)
    for p in procs:
        p.join()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("role", choices=["background", "burst", "flood"])
    ap.add_argument("--duration", type=float, default=3600)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--rate", type=float, default=200)
    ap.add_argument("--nodes", default="a0")
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    pin_helpers()
    stop = threading.Event()
    threading.Timer(a.duration, stop.set).start()
    if a.role == "background":
        run_background(a.scale, a.seed, stop)
    elif a.role == "burst":
        run_burst(a.rate, a.seed, stop)
    else:
        run_flood(a.rate, a.nodes.split(","), a.offset, a.duration, a.seed)


if __name__ == "__main__":
    main()
