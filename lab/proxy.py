"""Reverse proxy in front of geth's JSON-RPC, with an nginx-like access log.

    py -3.12 -m lab.proxy --log access.log

Every request is forwarded to geth and logged as one CSV line:
    unix_time (completion), client_ip, method, latency_ms, status
where status is "ok", "rpc_error" (JSON-RPC error object), "http_<code>" or
"upstream_down" (geth unreachable -> 502). This log is the "RPC-logs"
evidence source of EVA-Guard.
"""
from __future__ import annotations

import argparse
import http.client
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import common as L

_local = threading.local()


class AccessLog:
    def __init__(self, path: str):
        self.f = open(path, "a", buffering=1 << 16, encoding="ascii")
        self.lock = threading.Lock()
        threading.Thread(target=self._flusher, daemon=True).start()

    def write(self, line: str):
        with self.lock:
            self.f.write(line)

    def _flusher(self):
        while True:
            time.sleep(0.25)
            with self.lock:
                self.f.flush()


def upstream() -> http.client.HTTPConnection:
    c = getattr(_local, "conn", None)
    if c is None:
        c = http.client.HTTPConnection(L.HOST, L.GETH_HTTP_PORT, timeout=30)
        _local.conn = c
    return c


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "eva-lab-proxy"
    log: AccessLog = None

    def log_message(self, *a):      # silence the default stderr logging
        pass

    def do_POST(self):
        t0 = time.time()
        n = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(n)
        try:
            req = json.loads(body)
            method = req.get("method", "?") if isinstance(req, dict) else "batch"
        except Exception:
            method = "invalid"
        code, data, status = 502, b'{"error":"upstream down"}', "upstream_down"
        for attempt in (0, 1):
            try:
                c = upstream()
                c.request("POST", "/", body, {"Content-Type": "application/json"})
                r = c.getresponse()
                data = r.read()
                code = r.status
                status = "ok" if code == 200 else f"http_{code}"
                if code == 200 and b'"error":' in data[:160]:
                    status = "rpc_error"
                break
            except Exception:
                try:
                    _local.conn.close()
                except Exception:
                    pass
                _local.conn = None
                if attempt:
                    code, data, status = 502, b'{"error":"upstream down"}', "upstream_down"
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except Exception:
            pass
        t1 = time.time()          # like nginx, the line is stamped when the request completes
        self.log.write(f"{t1:.3f},{self.client_address[0]},{method},{(t1 - t0) * 1000:.1f},{status}\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", required=True)
    ap.add_argument("--port", type=int, default=L.PROXY_PORT)
    a = ap.parse_args()
    Handler.log = AccessLog(a.log)
    srv = ThreadingHTTPServer((L.HOST, a.port), Handler)
    srv.daemon_threads = True
    srv.request_queue_size = 256
    print(f"[proxy] 127.0.0.1:{a.port} -> 127.0.0.1:{L.GETH_HTTP_PORT}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
