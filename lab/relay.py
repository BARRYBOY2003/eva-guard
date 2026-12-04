"""Loopback "Internet" between the lab peers and the victim node.

Every honest or attacker node reaches the victim through its own relay. The
relay connects to the victim from the peer's public address (a distinct
127.x.y.z source), so the victim sees realistic remote IPs in admin.peers.

The relay is also the measurement point of the Network evidence tool: it counts
the bytes and connections of every source IP, like a packet capture on the
victim's P2P port would (RLPx is encrypted, so a real capture cannot see more
than flows either; message types come from the victim's own metrics).

It can also degrade links (network_degradation scenario): extra latency on
every chunk and random connection drops.

Control API (127.0.0.1:18710):
    GET /stats                                   cumulative counters per link
    GET /set?name=h0,h1&delay=0.2&drop=0.03      change link conditions
    GET /kill?name=h0                            abort the link's connections

Run: python -m lab.relay
"""
from __future__ import annotations

import asyncio
import json
import random
import socket
import sys
from urllib.parse import parse_qs, urlparse

from . import common as L
from . import p2pnet as N


class Link:
    def __init__(self, cfg: dict):
        self.name, self.listen, self.src, self.up = cfg["name"], cfg["listen"], cfg["src"], cfg["up"]
        self.delay = 0.0          # one-way extra latency (s)
        self.drop = 0.0           # probability per second to cut each connection
        self.blocked = False
        self.bytes_in = 0         # peer -> victim
        self.bytes_out = 0        # victim -> peer
        self.opened = self.closed = self.failed = self.refused = 0
        self.conns: set = set()

    def stats(self) -> dict:
        return {"src": self.src, "bytes_in": self.bytes_in, "bytes_out": self.bytes_out,
                "opened": self.opened, "closed": self.closed, "failed": self.failed,
                "refused": self.refused, "active": len(self.conns), "delay": self.delay,
                "drop": self.drop, "blocked": self.blocked}


LINKS: dict[str, Link] = {}


async def _forward(reader, writer, link: Link, attr: str):
    loop = asyncio.get_running_loop()
    q: asyncio.Queue = asyncio.Queue()

    async def sender():
        while True:
            item = await q.get()
            if item is None:
                return
            due, data = item
            wait = due - loop.time()
            if wait > 0:
                await asyncio.sleep(wait)
            writer.write(data)
            await writer.drain()

    task = asyncio.create_task(sender())
    try:
        while True:
            data = await reader.read(65536)
            if not data:
                break
            setattr(link, attr, getattr(link, attr) + len(data))
            q.put_nowait((loop.time() + link.delay, data))
    except (ConnectionError, OSError, asyncio.CancelledError):
        pass
    finally:
        q.put_nowait(None)
        try:
            await asyncio.wait_for(task, 5)
        except Exception:
            task.cancel()
        try:
            writer.close()
        except Exception:
            pass


async def _handle(link: Link, reader, writer):
    if link.blocked:
        link.refused += 1
        writer.close()
        return
    loop = asyncio.get_running_loop()
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setblocking(False)
    try:
        sock.bind((link.src, 0))
        await asyncio.wait_for(loop.sock_connect(sock, (L.HOST, link.up)), 5)
        ur, uw = await asyncio.open_connection(sock=sock)
    except Exception:
        link.failed += 1
        sock.close()
        writer.close()
        return
    link.opened += 1
    pair = (writer, uw)
    link.conns.add(pair)
    try:
        await asyncio.gather(_forward(reader, uw, link, "bytes_in"),
                             _forward(ur, writer, link, "bytes_out"))
    finally:
        link.conns.discard(pair)
        link.closed += 1


def _abort(link: Link):
    for w1, w2 in list(link.conns):
        for w in (w1, w2):
            try:
                w.transport.abort()
            except Exception:
                pass


async def _dropper():
    while True:
        await asyncio.sleep(0.5)
        for link in LINKS.values():
            if link.drop > 0 and link.conns and random.random() < link.drop * 0.5:
                _abort(link)


async def _control(reader, writer):
    try:
        head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 5)
        path = head.split(b" ")[1].decode()
        u = urlparse(path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        names = [n for n in q.get("name", "").split(",") if n] or list(LINKS)
        if u.path == "/stats":
            body = {n: l.stats() for n, l in LINKS.items()}
        elif u.path == "/set":
            for n in names:
                link = LINKS[n]
                if "delay" in q:
                    link.delay = float(q["delay"])
                if "drop" in q:
                    link.drop = float(q["drop"])
                if "blocked" in q:
                    link.blocked = q["blocked"] in ("1", "true")
            body = {"ok": True}
        elif u.path == "/kill":
            for n in names:
                _abort(LINKS[n])
            body = {"ok": True}
        else:
            body = {"error": "unknown path"}
        data = json.dumps(body).encode()
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: "
                     + str(len(data)).encode() + b"\r\nConnection: close\r\n\r\n" + data)
        await writer.drain()
    except Exception:
        pass
    finally:
        writer.close()


async def main():
    for cfg in N.relay_config():
        link = Link(cfg)
        LINKS[link.name] = link
        await asyncio.start_server(lambda r, w, lk=link: _handle(lk, r, w), L.HOST, link.listen)
    await asyncio.start_server(_control, L.HOST, N.RELAY_CTRL_PORT)
    asyncio.create_task(_dropper())
    print(f"[relay] {len(LINKS)} links up, control on :{N.RELAY_CTRL_PORT}", flush=True)
    await asyncio.Event().wait()


def control(path: str, timeout: float = 5) -> dict:
    """Client helper used by the scenario controller and the collector."""
    import http.client
    c = http.client.HTTPConnection(L.HOST, N.RELAY_CTRL_PORT, timeout=timeout)
    try:
        c.request("GET", path)
        return json.loads(c.getresponse().read())
    finally:
        c.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
