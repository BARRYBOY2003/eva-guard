"""Start, stop and prepare a real geth node in developer mode.

The node is isolated: `--dev` disables P2P networking (no listener, no
discovery, no peers) and every RPC endpoint is bound to 127.0.0.1.
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from . import common as L


class GethNode:
    def __init__(self, datadir: Path, geth: str | None = None, log_path: Path | None = None):
        self.datadir = Path(datadir)
        self.geth = geth or L.find_geth()
        self.log_path = log_path or (self.datadir.parent / "geth.log")
        self.proc: subprocess.Popen | None = None

    def args(self) -> list[str]:
        return [self.geth, "--dev", "--dev.period", "2", "--datadir", str(self.datadir),
                "--http", "--http.addr", L.HOST, "--http.port", str(L.GETH_HTTP_PORT),
                "--http.api", "eth,net,web3,txpool,debug",
                "--authrpc.addr", L.HOST, "--authrpc.port", str(L.GETH_AUTH_PORT),
                "--ipcdisable", "--nodiscover", "--maxpeers", "0", "--nat", "none",
                "--rpc.gascap", "50000000", "--verbosity", "2"]

    def start(self, wait: float = 60.0):
        self.datadir.parent.mkdir(parents=True, exist_ok=True)
        log = open(self.log_path, "ab")
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
        env = {**os.environ, "GOMAXPROCS": str(L.GETH_CORES)}
        self.proc = subprocess.Popen(self.args(), stdout=log, stderr=subprocess.STDOUT,
                                     creationflags=flags, env=env)
        self.wait_ready(wait)
        return self

    def wait_ready(self, wait: float = 60.0):
        rpc = L.Rpc(L.GETH_HTTP_PORT, timeout=2)
        t0 = time.time()
        while time.time() - t0 < wait:
            if self.proc is not None and self.proc.poll() is not None:
                raise RuntimeError(f"geth exited with code {self.proc.returncode}, see {self.log_path}")
            try:
                rpc.call("eth_blockNumber")
                rpc.close()
                return
            except Exception:
                time.sleep(0.3)
        raise TimeoutError("geth RPC did not come up")

    @property
    def pid(self) -> int | None:
        return None if self.proc is None else self.proc.pid

    def stop(self, timeout: float = 20.0):
        """Graceful shutdown (Ctrl-Break on Windows, SIGINT elsewhere)."""
        if self.proc is None or self.proc.poll() is not None:
            return
        try:
            if os.name == "nt":
                self.proc.send_signal(signal.CTRL_BREAK_EVENT)
            else:
                self.proc.send_signal(signal.SIGINT)
            self.proc.wait(timeout)
        except Exception:
            self.proc.kill()
            self.proc.wait(10)


def setup_chain(log_txs: int = 300, verbose: bool = True) -> dict:
    """Fill the chain with real transactions and event logs (idempotent)."""
    rpc = L.Rpc(L.GETH_HTTP_PORT, timeout=30)
    acct = rpc.call("eth_accounts")[0]
    head = int(rpc.call("eth_blockNumber"), 16)
    n_logs = len(rpc.call("eth_getLogs", [{"fromBlock": "0x0", "toBlock": "latest"}]))
    if n_logs >= log_txs * 50 * 0.9:
        return {"account": acct, "head": head, "logs": n_logs}
    if verbose:
        print(f"[setup] sending {log_txs} log-emitting transactions from {acct}", flush=True)
    for i in range(log_txs):
        rpc.call("eth_sendTransaction", [{"from": acct, "data": L.LOG_INIT, "gas": hex(200_000)}])
    # wait until the txpool is drained
    for _ in range(120):
        st = rpc.call("txpool_status")
        if int(st["pending"], 16) == 0 and int(st["queued"], 16) == 0:
            break
        time.sleep(1)
    head = int(rpc.call("eth_blockNumber"), 16)
    n_logs = len(rpc.call("eth_getLogs", [{"fromBlock": "0x0", "toBlock": "latest"}]))
    rpc.close()
    if verbose:
        print(f"[setup] head={head} logs={n_logs}", flush=True)
    return {"account": acct, "head": head, "logs": n_logs}


if __name__ == "__main__":       # manual smoke test
    d = Path(sys.argv[1]) if len(sys.argv) > 1 else L.ROOT.parent / "tools" / "lab-run" / "geth-data"
    node = GethNode(d).start()
    print("geth up, pid", node.pid, flush=True)
    try:
        print(setup_chain(log_txs=int(os.environ.get("LOG_TXS", "20"))))
    finally:
        node.stop()
        print("geth stopped", flush=True)
