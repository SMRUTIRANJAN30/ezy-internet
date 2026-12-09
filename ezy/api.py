"""Tiny local server on 127.0.0.1 so the browser extension (and a second copy of the app,
e.g. opened by clicking a magnet link) can hand links to the running Ezy Internet.

Safety: it only listens on the loopback address, rejects any Host header other than
127.0.0.1/localhost (blocks DNS-rebinding), and rejects requests sent by ordinary web pages
(only browser-extension origins or local programs without an Origin header are accepted).
"""

import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import APP_NAME, APP_VERSION

EXT_ORIGINS = ("chrome-extension://", "moz-extension://", "extension://", "safari-web-extension://")


def _origin_ok(origin):
    return not origin or origin.startswith(EXT_ORIGINS)


class _Handler(BaseHTTPRequestHandler):
    server_version = "EzyInternet"

    def log_message(self, *a):
        pass

    def _host_ok(self):
        host = (self.headers.get("Host") or "").split(":")[0].lower()
        return host in ("127.0.0.1", "localhost")

    def _send(self, code, obj=None):
        body = json.dumps(obj or {}).encode()
        self.send_response(code)
        origin = self.headers.get("Origin")
        if origin and _origin_ok(origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _allowed(self):
        if not self._host_ok() or not _origin_ok(self.headers.get("Origin")):
            self._send(403, {"error": "forbidden"})
            return False
        return True

    def do_OPTIONS(self):
        if self._allowed():
            self._send(204)

    # ---- token-protected API for the command-line tool and scripts (no browser origins at all)
    def _api_ok(self):
        tok = (self.headers.get("Authorization") or "").replace("Bearer ", "", 1).strip()
        good = getattr(self.server, "token", "")
        if self.headers.get("Origin") or not good or not secrets.compare_digest(tok, good):
            self._send(401, {"error": "a valid token is required (see settings.json api_token)"})
            return False
        return True

    def _api_get(self):
        from . import report
        mgr = self.server.mgr
        snap = report.snapshot(mgr)
        p = self.path.split("?")[0]
        if p == "/api/status":
            self._send(200, {k: snap[k] for k in ("app", "version", "strategy", "slow_mode", "schedule",
                                                   "connections_in_use", "shared_lines")} |
                       {"total_speed_Bps": int(sum(t.speed for t in mgr.tasks)),
                        "active_downloads": sum(1 for t in mgr.tasks if t.active)})
        elif p == "/api/interfaces":
            self._send(200, {"interfaces": snap["links"]})
        elif p == "/api/downloads":
            self._send(200, {"downloads": snap["downloads"]})
        elif p == "/api/report":
            self._send(200, {"report": report.text_report(mgr)})
        else:
            self._send(404, {"error": "not found"})

    def _api_post(self, data):
        mgr = self.server.mgr
        p = self.path.split("?")[0]
        ids = data.get("ids") or []
        pick = [t for t in mgr.tasks if "all" in ids or t.id in ids]
        if p == "/api/add":
            for u in (data.get("urls") or [])[:200]:
                self.server.on_add(str(u), {})
            self._send(200, {"ok": True})
        elif p == "/api/pause":
            for t in pick:
                mgr.pause(t)
            self._send(200, {"ok": True, "count": len(pick)})
        elif p == "/api/resume":
            for t in pick:
                mgr.resume(t)
            self._send(200, {"ok": True, "count": len(pick)})
        elif p == "/api/slow":
            mgr.set_slow_mode(bool(data.get("on")))
            self._send(200, {"ok": True, "slow_mode": bool(mgr.settings.get("slow_mode"))})
        elif p == "/api/strategy" and data.get("strategy") in ("max", "reliable", "save_mobile"):
            mgr.settings["strategy"] = data["strategy"]
            mgr.save_settings()
            self._send(200, {"ok": True})
        else:
            self._send(404, {"error": "not found"})

    def do_GET(self):
        if self.path.startswith("/api/"):
            if self._host_ok() and self._api_ok():
                self._api_get()
            elif not self._host_ok():
                self._send(403, {"error": "forbidden"})
            return
        if not self._allowed():
            return
        if self.path.startswith("/ping"):
            self._send(200, {"app": APP_NAME, "version": APP_VERSION})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path.startswith("/api/"):
            if not self._host_ok():
                self._send(403, {"error": "forbidden"})
                return
            if not self._api_ok():
                return
            try:
                n = min(int(self.headers.get("Content-Length") or 0), 256 * 1024)
                data = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                self._send(400, {"error": "bad request"})
                return
            self._api_post(data)
            return
        if not self._allowed():
            return
        if "json" not in (self.headers.get("Content-Type") or ""):
            self._send(415, {"error": "json only"})
            return
        try:
            n = min(int(self.headers.get("Content-Length") or 0), 256 * 1024)
            data = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            self._send(400, {"error": "bad request"})
            return
        if self.path.startswith("/add"):
            items = data.get("urls") or ([data["url"]] if data.get("url") else [])
            headers = {}
            if data.get("referrer"):
                headers["Referer"] = str(data["referrer"])[:2000]
            if data.get("cookies"):
                headers["Cookie"] = str(data["cookies"])[:16000]
            if data.get("userAgent"):
                headers["User-Agent"] = str(data["userAgent"])[:500]
            for u in items[:50]:
                self.server.on_add(str(u)[:8000], headers)
            self._send(200, {"ok": True, "added": len(items[:50])})
        elif self.path.startswith("/show"):
            self.server.on_show()
            self._send(200, {"ok": True})
        else:
            self._send(404, {"error": "not found"})


class _Server(ThreadingHTTPServer):
    allow_reuse_address = False      # on Windows reuse would let two copies share the port

    def server_bind(self):
        import socket
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def start(port, on_add, on_show, mgr=None, token=""):
    """Start the server in a background thread. Returns the server, or None if the port is busy."""
    try:
        srv = _Server(("127.0.0.1", int(port)), _Handler)
    except OSError:
        return None
    srv.daemon_threads = True
    srv.on_add, srv.on_show = on_add, on_show
    srv.mgr, srv.token = mgr, token
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def send_to_running(port, urls, timeout=1.5):
    """Used at start-up: if Ezy Internet is already running, hand it our links and return True."""
    import urllib.request
    try:
        if urls:
            body = json.dumps({"urls": urls}).encode()
            req = urllib.request.Request(f"http://127.0.0.1:{port}/add", body, {"Content-Type": "application/json"})
        else:
            req = urllib.request.Request(f"http://127.0.0.1:{port}/show", b"{}", {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status == 200 and b"ok" in r.read()
    except Exception:
        return False
