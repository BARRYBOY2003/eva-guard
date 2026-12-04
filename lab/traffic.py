"""Real JSON-RPC traffic against the lab proxy (loopback only).

    py -3.12 -m lab.traffic normal   --scale 1.0 --duration 120
    py -3.12 -m lab.traffic tx_burst --rate 40   --duration 30
    py -3.12 -m lab.traffic backfill --threads 2 --duration 30
    py -3.12 -m lab.traffic flood    --variant heavy --threads 4 --duration 30

Roles
- normal:   8 allow-listed clients (wallets, dApps, explorer, indexer, relayer,
            analytics) with Poisson arrivals and their own method mix.
- tx_burst: legitimate burst of value transfers (relayer + dApp addresses).
- backfill: the known indexer re-scans the chain history (eth_getLogs ranges and
            full blocks) as fast as it can: heavy but legitimate.
- flood:    RPC flood from addresses that are not on the allow-list.
            heavy = CPU-burning eth_call (85 %) + eth_getLogs over the whole chain,
            light = cheap calls back to back, distributed = light calls spread
            over 16 source addresses.
"""
from __future__ import annotations

import argparse
import random
import threading
import time

from . import common as L

STOP = threading.Event()
STATE = {"head": 0, "acct": None, "txs": []}
LOCK = threading.Lock()


def build(name: str, rng: random.Random):
    acct, head = STATE["acct"], STATE["head"]
    if name == "blockNumber":
        return "eth_blockNumber", []
    if name == "balance":
        return "eth_getBalance", [acct, "latest"]
    if name == "nonce":
        return "eth_getTransactionCount", [acct, "latest"]
    if name == "gasPrice":
        return "eth_gasPrice", []
    if name == "chainId":
        return "eth_chainId", []
    if name == "callCheap":
        return "eth_call", [{"to": acct, "data": "0x"}, "latest"]
    if name == "blockLatest":
        return "eth_getBlockByNumber", ["latest", False]
    if name == "blockFull":
        return "eth_getBlockByNumber", ["latest", True]
    if name == "getCode":
        return "eth_getCode", [acct, "latest"]
    if name == "estimateGas":
        return "eth_estimateGas", [{"from": acct, "to": acct, "value": "0x1"}]
    if name == "recentLogs":
        return "eth_getLogs", [{"fromBlock": hex(max(0, head - 5)), "toBlock": "latest"}]
    if name == "feeHistory":
        return "eth_feeHistory", ["0x5", "latest", [25, 75]]
    if name == "receipt":
        with LOCK:
            h = rng.choice(STATE["txs"]) if STATE["txs"] else None
        return ("eth_getTransactionReceipt", [h]) if h else ("eth_blockNumber", [])
    if name == "sendTx":
        return "eth_sendTransaction", [{"from": acct, "to": acct, "value": "0x1"}]
    if name == "badCall":      # malformed request a buggy client sends now and then
        return "eth_getBlockByHash", ["0x1234", False]
    raise ValueError(name)


# ip -> (mean requests/s, method weights)
PROFILES = {
    "127.0.0.2": (5.0, {"blockNumber": 3, "balance": 3, "nonce": 2, "gasPrice": 1}),
    "127.0.0.3": (4.0, {"blockNumber": 3, "balance": 3, "nonce": 2, "gasPrice": 1, "badCall": 0.1}),
    "127.0.0.4": (4.0, {"callCheap": 3, "blockLatest": 2, "chainId": 1, "blockNumber": 1}),
    "127.0.0.5": (3.0, {"callCheap": 2, "estimateGas": 1, "getCode": 1, "blockNumber": 1,
                        "badCall": 0.1}),
    "127.0.0.6": (2.0, {"blockFull": 2, "receipt": 1, "blockNumber": 1}),
    "127.0.0.7": (1.5, {"recentLogs": 2, "blockFull": 1, "blockNumber": 1}),
    "127.0.0.8": (1.0, {"sendTx": 1, "receipt": 2, "nonce": 1}),
    "127.0.0.9": (1.0, {"feeHistory": 1, "blockLatest": 1, "gasPrice": 1}),
}


def do(rpc: L.Rpc, method: str, params) -> object:
    try:
        out = rpc.call(method, params)
    except Exception:
        return None
    if method == "eth_blockNumber" and isinstance(out, str):
        STATE["head"] = max(STATE["head"], int(out, 16))
    elif method == "eth_sendTransaction" and isinstance(out, str):
        with LOCK:
            STATE["txs"].append(out)
            del STATE["txs"][:-200]
    return out


def client_loop(ip: str, rate: float, weights: dict, seed: int):
    rng = random.Random(seed)
    rpc = L.Rpc(L.PROXY_PORT, src_ip=ip, timeout=10)
    names, w = list(weights), list(weights.values())
    nxt = time.time() + rng.expovariate(rate)
    while not STOP.is_set():
        delay = nxt - time.time()
        if delay > 0:
            STOP.wait(delay)
            if STOP.is_set():
                break
        nxt = max(nxt, time.time() - 1.0) + rng.expovariate(rate)   # closed loop if slowed
        do(rpc, *build(rng.choices(names, w)[0], rng))
    rpc.close()


def run_normal(scale: float, seed: int):
    rng = random.Random(seed)
    for i, (ip, (rate, weights)) in enumerate(PROFILES.items()):
        r = rate * scale * rng.uniform(0.8, 1.2)
        threading.Thread(target=client_loop, args=(ip, r, weights, seed * 100 + i),
                         daemon=True).start()


def run_tx_burst(rate: float, seed: int):
    ips = ["127.0.0.8", "127.0.0.4", "127.0.0.5", "127.0.0.8"]
    for i, ip in enumerate(ips):
        threading.Thread(target=client_loop,
                         args=(ip, rate / len(ips), {"sendTx": 4, "receipt": 1}, seed * 10 + i),
                         daemon=True).start()


def backfill_loop(k: int, n: int):
    rpc = L.Rpc(L.PROXY_PORT, src_ip="127.0.0.7", timeout=30)
    head = int(rpc.call("eth_blockNumber"), 16)
    b = k * 50
    while not STOP.is_set():
        lo = b % max(head - 49, 1)
        hi = min(lo + 49, head)          # geth rejects ranges past the head
        do(rpc, "eth_getLogs", [{"fromBlock": hex(lo), "toBlock": hex(hi)}])
        for blk in range(lo, lo + 5):
            if STOP.is_set():
                break
            do(rpc, "eth_getBlockByNumber", [hex(blk), True])
        b += 50 * n
    rpc.close()


def run_backfill(threads: int):
    for k in range(threads):
        threading.Thread(target=backfill_loop, args=(k, threads), daemon=True).start()


def flood_loop(ips: list[str], variant: str, seed: int):
    rng = random.Random(seed)
    conns = [L.Rpc(L.PROXY_PORT, src_ip=ip, timeout=30) for ip in ips]
    i = 0
    while not STOP.is_set():
        rpc = conns[i % len(conns)]
        i += 1
        if variant == "heavy":
            if rng.random() < 0.15:
                m, p = "eth_getLogs", [{"fromBlock": "0x0", "toBlock": "latest"}]
            else:
                m, p = "eth_call", [{"data": L.BURN_LOOP, "gas": hex(48_000_000)}, "latest"]
        else:
            m, p = rng.choice([("eth_blockNumber", []), ("eth_chainId", []),
                               ("eth_getBalance", [STATE["acct"], "latest"])])
        try:
            rpc.call(m, p)
        except Exception:
            STOP.wait(0.05)        # node unreachable: do not spin
    for c in conns:
        c.close()


def run_flood(variant: str, threads: int, seed: int):
    for k in range(threads):
        if variant == "distributed":
            ips = L.ATTACKER_IPS[k % 4::4] if threads >= 4 else L.ATTACKER_IPS
        elif variant == "heavy":
            ips = [L.ATTACKER_IPS[0]]
        else:
            ips = [L.ATTACKER_IPS[1]]
        threading.Thread(target=flood_loop, args=(ips, variant, seed * 10 + k),
                         daemon=True).start()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("role", choices=["normal", "tx_burst", "backfill", "flood"])
    ap.add_argument("--duration", type=float, default=60)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--rate", type=float, default=40)
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--variant", default="heavy", choices=["heavy", "light", "distributed"])
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    boot = L.Rpc(L.GETH_HTTP_PORT, timeout=10)     # read-only bootstrap, not logged
    STATE["acct"] = boot.call("eth_accounts")[0]
    STATE["head"] = int(boot.call("eth_blockNumber"), 16)
    boot.close()
    if a.role == "normal":
        run_normal(a.scale, a.seed)
    elif a.role == "tx_burst":
        run_tx_burst(a.rate, a.seed)
    elif a.role == "backfill":
        run_backfill(a.threads)
    else:
        run_flood(a.variant, a.threads, a.seed)
    STOP.wait(a.duration)
    STOP.set()
    time.sleep(0.5)


if __name__ == "__main__":
    main()
