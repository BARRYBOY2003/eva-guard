"""Private multi-node Ethereum network for the P2P lab (loopback only).

Topology (15 real geth processes, all bound to 127.0.0.1):

    prod  (block producer, reference node #1)      ref (reference node #2)
       \\________________ h0 .. h5 (honest peers) ________________/
                              | each through its own TCP relay
                              v (source address = the peer's "public" IP)
                           victim  (7 inbound slots, metrics on :16060)
                              ^
                     a0 .. a5 (attacker nodes, all in 127.0.66.0/24)

- There is no real consensus client. `lab.cl_driver` plays that role through
  the engine API (JWT): it asks `prod` to build a block every 2 s and gives the
  block to every other node (newPayload + forkchoiceUpdated), like a beacon node
  would. Everything else (peering, transaction gossip, txpool, block execution,
  beacon sync after a restart) is plain geth.
- The victim only accepts inbound connections (NoDial). Honest peers and
  attackers reach it through `lab.relay`, which gives each of them a distinct
  source address, so the victim's admin.peers shows realistic remote IPs
  (honest peers in six different /24 subnets, attackers in one /24).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import http.client
import json
import os
import shutil
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import psutil
from ecdsa import SECP256k1, SigningKey

from . import common as L
from .ethcrypto import Signer, key_from_seed

CHAIN_ID = 7331
GAS_LIMIT = 30_000_000
BLOCK_SECONDS = 2
FUND_WEI = 10 ** 24                      # 1,000,000 ETH per lab account

N_HONEST = 6
N_ATTACKERS = 6
VICTIM_MAX_PEERS = 7                     # all inbound (NoDial): 6 honest + 1 free slot
VICTIM_P2P = 30303
VICTIM_METRICS = 16060
RELAY_CTRL_PORT = 18710
RELAY_HONEST_BASE = 31000
RELAY_ATTACK_BASE = 31100

# "public" addresses of the peers as seen by the victim
HONEST_IPS = ["127.0.20.5", "127.0.37.12", "127.0.52.3", "127.0.68.21", "127.0.85.9", "127.0.101.14"]
ATTACK_P2P_IPS = [f"127.0.66.{10 + j}" for j in range(N_ATTACKERS)]

N_LEGIT_ACCOUNTS = 240
N_FLOOD_ACCOUNTS = 2400

VICTIM_CORES = [0, 1, 2, 3]              # the victim "machine": 4 cores
OTHER_CORES = list(range(4, psutil.cpu_count() or 12))


@dataclass(frozen=True)
class NodeSpec:
    name: str
    role: str            # producer | reference | honest | victim | attacker
    p2p: int
    http: int
    auth: int

    @property
    def nodekey(self) -> bytes:
        return key_from_seed(f"eva-lab-node-{self.name}")

    @property
    def pubkey(self) -> str:
        return SigningKey.from_string(self.nodekey, curve=SECP256k1).get_verifying_key().to_string().hex()

    def enode(self, port: int | None = None) -> str:
        return f"enode://{self.pubkey}@127.0.0.1:{port or self.p2p}"


def node_specs() -> list[NodeSpec]:
    names = [("prod", "producer"), ("ref", "reference")]
    names += [(f"h{i}", "honest") for i in range(N_HONEST)]
    names += [(f"a{j}", "attacker") for j in range(N_ATTACKERS)]
    out = [NodeSpec(n, r, 30400 + k, 18800 + k, 18900 + k) for k, (n, r) in enumerate(names)]
    out.append(NodeSpec("victim", "victim", VICTIM_P2P, L.GETH_HTTP_PORT, L.GETH_AUTH_PORT))
    return out


SPECS = {s.name: s for s in node_specs()}
HONEST = [f"h{i}" for i in range(N_HONEST)]
ATTACKERS = [f"a{j}" for j in range(N_ATTACKERS)]
KNOWN_PEER_KEYS = {SPECS[n].pubkey for n in HONEST + ["prod", "ref"]}   # victim's allow-list


def relay_config() -> list[dict]:
    rel = [{"name": n, "listen": RELAY_HONEST_BASE + i, "src": HONEST_IPS[i], "up": VICTIM_P2P}
           for i, n in enumerate(HONEST)]
    rel += [{"name": n, "listen": RELAY_ATTACK_BASE + j, "src": ATTACK_P2P_IPS[j], "up": VICTIM_P2P}
            for j, n in enumerate(ATTACKERS)]
    return rel


def victim_enode_via(name: str) -> str:
    """Victim's enode as dialled by peer `name` (through that peer's relay)."""
    r = next(x for x in relay_config() if x["name"] == name)
    return SPECS["victim"].enode(r["listen"])


# --- accounts -------------------------------------------------------------------
def legit_signers() -> list[Signer]:
    return [Signer(key_from_seed(f"eva-lab-legit-{k}")) for k in range(N_LEGIT_ACCOUNTS)]


def flood_keys() -> list[bytes]:
    return [key_from_seed(f"eva-lab-flood-{k}") for k in range(N_FLOOD_ACCOUNTS)]


# --- genesis / jwt ----------------------------------------------------------------
def make_genesis(geth: str, path: Path):
    g = json.loads(subprocess.run([geth, "--dev", "dumpgenesis"], capture_output=True, text=True,
                                  check=True).stdout)
    cfg = g["config"]
    cfg["chainId"] = CHAIN_ID
    for k in ("osakaTime", "bogotaTime", "amsterdamTime"):        # stay on Prague (engine API V4)
        cfg.pop(k, None)
    cfg["blobSchedule"] = {k: v for k, v in cfg.get("blobSchedule", {}).items() if k in ("cancun", "prague")}
    g["gasLimit"] = hex(GAS_LIMIT)
    alloc = g["alloc"]
    addrs = [s.addr for s in legit_signers()] + [Signer(k).addr for k in flood_keys()]
    for a in addrs:
        alloc[a[2:]] = {"balance": hex(FUND_WEI)}
    path.write_text(json.dumps(g, indent=1))
    return len(addrs)


def jwt_token(secret: bytes) -> str:
    def b64(b: bytes) -> bytes:
        return base64.urlsafe_b64encode(b).rstrip(b"=")
    h = b64(b'{"alg":"HS256","typ":"JWT"}')
    p = b64(json.dumps({"iat": int(time.time())}).encode())
    sig = b64(hmac.new(secret, h + b"." + p, hashlib.sha256).digest())
    return (h + b"." + p + b"." + sig).decode()


class Engine:
    """Engine API client (authenticated with the shared JWT secret)."""

    def __init__(self, port: int, secret: bytes, timeout: float = 10):
        self.port, self.secret, self.timeout = port, secret, timeout
        self.conn = None
        self.ids = 0

    def call(self, method: str, params: list):
        self.ids += 1
        body = json.dumps({"jsonrpc": "2.0", "id": self.ids, "method": method, "params": params})
        hdr = {"Content-Type": "application/json", "Authorization": "Bearer " + jwt_token(self.secret)}
        for attempt in (0, 1):
            try:
                if self.conn is None:
                    self.conn = http.client.HTTPConnection(L.HOST, self.port, timeout=self.timeout)
                self.conn.request("POST", "/", body, hdr)
                out = json.loads(self.conn.getresponse().read())
                break
            except Exception:
                self.close()
                if attempt:
                    raise
        if "error" in out:
            raise RuntimeError(f"{method}: {out['error']}")
        return out["result"]

    def close(self):
        if self.conn is not None:
            try:
                self.conn.close()
            except Exception:
                pass
        self.conn = None


# --- geth processes -----------------------------------------------------------------
class Node:
    def __init__(self, spec: NodeSpec, run_dir: Path, geth: str):
        self.spec, self.geth = spec, geth
        self.datadir = run_dir / "nodes" / spec.name
        self.log_path = run_dir / "logs" / f"{spec.name}.log"
        self.cfg_path = run_dir / "nodes" / f"{spec.name}.toml"
        self.proc: subprocess.Popen | None = None

    @property
    def pid(self):
        return self.proc.pid if self.proc else None

    def init(self, genesis: Path):
        if (self.datadir / "geth" / "chaindata").exists():
            return
        (self.datadir / "geth").mkdir(parents=True, exist_ok=True)
        (self.datadir / "geth" / "nodekey").write_text(self.spec.nodekey.hex())
        subprocess.run([self.geth, "--datadir", str(self.datadir), "init", str(genesis)],
                       check=True, capture_output=True)

    def args(self) -> list[str]:
        s = self.spec
        victim = s.role == "victim"
        maxpeers = VICTIM_MAX_PEERS if victim else 25
        self.cfg_path.write_text(
            "[Node.P2P]\n"
            f'ListenAddr = "127.0.0.1:{s.p2p}"\n'
            f"MaxPeers = {maxpeers}\n"
            f"NoDial = {'true' if victim else 'false'}\n"
            "NoDiscovery = true\nDiscoveryV4 = false\nDiscoveryV5 = false\n"
            "BootstrapNodes = []\nBootstrapNodesV5 = []\n")
        a = [self.geth, "--config", str(self.cfg_path), "--datadir", str(self.datadir),
             "--networkid", str(CHAIN_ID), "--syncmode", "full", "--nodiscover", "--nat", "none",
             "--http", "--http.addr", L.HOST, "--http.port", str(s.http),
             "--http.api", "eth,net,web3,admin,txpool,debug",
             "--authrpc.addr", L.HOST, "--authrpc.port", str(s.auth),
             "--authrpc.jwtsecret", str(self.datadir.parent / "jwt.hex"),
             "--ipcdisable", "--cache", "64", "--rpc.gascap", "50000000", "--verbosity", "3",
             "--miner.gaslimit", str(GAS_LIMIT)]
        if victim:
            a += ["--metrics", "--metrics.addr", L.HOST, "--metrics.port", str(VICTIM_METRICS)]
        if s.role == "attacker":    # the attacker tunes its own nodes to hold a large flood
            a += ["--txpool.globalslots", "60000", "--txpool.accountslots", "4000",
                  "--txpool.globalqueue", "20000", "--txpool.accountqueue", "4000"]
        return a

    def start(self, wait: float = 60):
        env = dict(os.environ, GOMAXPROCS=str(L.GETH_CORES if self.spec.role == "victim" else 2))
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        log = open(self.log_path, "ab")
        self.proc = subprocess.Popen(self.args(), stdout=log, stderr=subprocess.STDOUT, env=env,
                                     creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        try:
            psutil.Process(self.proc.pid).cpu_affinity(VICTIM_CORES if self.spec.role == "victim"
                                                       else OTHER_CORES)
        except Exception:
            pass
        if wait:
            self.wait_ready(wait)
        return self

    def rpc(self, timeout: float = 10) -> L.Rpc:
        return L.Rpc(self.spec.http, timeout=timeout)

    def wait_ready(self, timeout: float):
        t_end = time.time() + timeout
        while time.time() < t_end:
            if self.proc.poll() is not None:
                raise RuntimeError(f"geth {self.spec.name} exited, see {self.log_path}")
            try:
                r = self.rpc(timeout=2)
                r.call("eth_blockNumber")
                r.close()
                return
            except Exception:
                time.sleep(0.3)
        raise TimeoutError(f"geth {self.spec.name} not ready")

    def wipe_txpool_journal(self):
        """Forget the transactions submitted to this node over RPC (journal of local txs)."""
        for f in (self.datadir / "geth").glob("transactions.rlp*"):
            f.unlink(missing_ok=True)

    def stop(self, timeout: float = 20):
        if not self.proc or self.proc.poll() is not None:
            return
        try:
            self.proc.send_signal(signal.CTRL_BREAK_EVENT)
            self.proc.wait(timeout)
        except Exception:
            self.proc.kill()
            self.proc.wait(10)


class Network:
    def __init__(self, run_dir: Path, geth: str | None = None):
        self.run_dir = Path(run_dir)
        self.geth = geth or L.find_geth()
        self.nodes = {s.name: Node(s, self.run_dir, self.geth) for s in node_specs()}
        self.jwt_path = self.run_dir / "nodes" / "jwt.hex"

    def init(self, fresh: bool = False):
        nd = self.run_dir / "nodes"
        if fresh and nd.exists():
            shutil.rmtree(nd)
        nd.mkdir(parents=True, exist_ok=True)
        if not self.jwt_path.exists():
            self.jwt_path.write_text(os.urandom(32).hex())
        genesis = nd / "genesis.json"
        if not genesis.exists():
            n = make_genesis(self.geth, genesis)
            print(f"[net] genesis with {n} funded lab accounts", flush=True)
        for node in self.nodes.values():
            node.init(genesis)

    @property
    def secret(self) -> bytes:
        return bytes.fromhex(self.jwt_path.read_text().strip())

    def start(self):
        for node in self.nodes.values():
            node.start(wait=0)
        for node in self.nodes.values():
            node.wait_ready(90)
        self.connect_infrastructure()

    def connect_infrastructure(self):
        """prod <-> ref <-> honest mesh (direct). Victim links are managed by the scenarios."""
        prod, ref = SPECS["prod"], SPECS["ref"]
        for name in ["ref"] + HONEST:
            r = self.nodes[name].rpc()
            r.call("admin_addPeer", [prod.enode()])
            if name != "ref":
                r.call("admin_addPeer", [ref.enode()])
            r.close()

    def honest_link(self, name: str, up: bool):
        r = self.nodes[name].rpc()
        r.call("admin_addPeer" if up else "admin_removePeer", [victim_enode_via(name)])
        r.close()

    def attacker_link(self, name: str, up: bool):
        self.honest_link(name, up)
        if not up:     # also make sure the victim drops it
            r = self.nodes["victim"].rpc()
            r.call("admin_removePeer", [SPECS[name].enode()])
            r.close()

    def stop(self):
        for node in self.nodes.values():
            node.stop()
