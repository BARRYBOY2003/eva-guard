"""Shared settings and a tiny JSON-RPC client for the real geth lab.

Everything runs on the loopback interface only. Clients are told apart by
their *source* address: Windows and Linux accept any 127.x.y.z address as a
local source, so the proxy sees a real, distinct peer IP per client, exactly
like an nginx access log would.
"""
from __future__ import annotations

import http.client
import itertools
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

HOST = "127.0.0.1"
GETH_HTTP_PORT = 18545      # geth JSON-RPC (internal, loopback only)
GETH_AUTH_PORT = 18551      # engine API (unused, moved off the default port)
PROXY_PORT = 18600          # public RPC endpoint seen by clients (nginx-like proxy)

WINDOW_SECONDS = 2          # lab windows are shorter than the simulator's 10 s
EPISODE_WINDOWS = 40        # 80 s per episode
WARMUP_SECONDS = 6          # traffic runs before the first recorded window
GETH_CORES = 4              # geth is capped at 4 cores (GOMAXPROCS), like a small cloud VM;
                            # its CPU is reported as a share of these 4 cores

# Known (allow-listed) clients of the node: wallets, dApps, explorer, indexer...
KNOWN_CLIENTS = {
    "127.0.0.2": "wallet-a",
    "127.0.0.3": "wallet-b",
    "127.0.0.4": "dapp-a",
    "127.0.0.5": "dapp-b",
    "127.0.0.6": "explorer",
    "127.0.0.7": "indexer",
    "127.0.0.8": "relayer",
    "127.0.0.9": "analytics",
    "127.0.0.250": "monitoring-probe",
}
PROBE_IP = "127.0.0.250"
# Attackers use addresses that are not on the allow-list.
ATTACKER_IPS = [f"127.0.1.{i}" for i in range(10, 26)]

HEAVY_METHODS = {"eth_getLogs", "eth_call", "eth_estimateGas", "debug_traceBlockByNumber",
                 "debug_traceTransaction", "eth_getBlockReceipts"}

# EVM code used to build real load on the node (assembled by hand):
# LOG_INIT emits 50 LOG1 events in a loop (deployed many times at setup so that
# eth_getLogs has real data to scan); BURN_LOOP spins ~1.7 M iterations (~44 M gas)
# when executed through eth_call (no `to` = run as init code).
LOG_INIT = "0x60325b8060206000a1600190038060025700"
BURN_LOOP = "0x6219f0a05b600190038060045700"


def find_geth() -> str:
    env = os.environ.get("GETH")
    if env:
        return env
    for p in sorted(ROOT.parent.glob("tools/geth-dl/*/geth.exe")) + \
             sorted(ROOT.parent.glob("tools/geth-dl/*/geth")):
        return str(p)
    return "geth"


class RpcError(Exception):
    pass


class Rpc:
    """Minimal keep-alive JSON-RPC client bound to a given source address."""

    def __init__(self, port: int, src_ip: str | None = None, timeout: float = 15.0):
        self.port, self.src, self.timeout = port, src_ip, timeout
        self.conn: http.client.HTTPConnection | None = None
        self.ids = itertools.count(1)

    def close(self):
        if self.conn is not None:
            try:
                self.conn.close()
            except Exception:
                pass
        self.conn = None

    def call(self, method: str, params=()):
        body = json.dumps({"jsonrpc": "2.0", "id": next(self.ids), "method": method,
                           "params": list(params)})
        for attempt in (0, 1):
            try:
                if self.conn is None:
                    self.conn = http.client.HTTPConnection(
                        HOST, self.port, timeout=self.timeout,
                        source_address=(self.src, 0) if self.src else None)
                self.conn.request("POST", "/", body, {"Content-Type": "application/json"})
                r = self.conn.getresponse()
                data = r.read()
                if r.status != 200:
                    raise RpcError(f"HTTP {r.status}")
                out = json.loads(data)
                if "error" in out:
                    raise RpcError(str(out["error"].get("message")))
                return out["result"]
            except (http.client.RemoteDisconnected, ConnectionResetError,
                    ConnectionAbortedError, BrokenPipeError):
                self.close()          # stale keep-alive socket: retry once
                if attempt:
                    raise
            except Exception:
                self.close()
                raise
