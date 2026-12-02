"""Tiny local web server: serves the page and a JSON API. Only listens on this computer."""
from __future__ import annotations

import json
import logging
import mimetypes
import socket
import sys
import urllib.request
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .config import SearchSettings, Trip, build_trips
from .source import booking_url

log = logging.getLogger(__name__)
WEB = Path(__file__).parent / "web"
APP_ID = "japanflights"


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows SO_REUSEADDR lets two programs share a port, which would break
    # "only one copy running". Elsewhere it just helps quick restarts.
    allow_reuse_address = sys.platform != "win32"

    def server_bind(self):
        if sys.platform == "win32" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def make_server(engine, store, port: int, autostart=None) -> ThreadingHTTPServer:
    def state() -> dict:
        cur = store.current_search()
        out = {"settings": None, "deals": [], "history": [], "all_time_low": None,
               "status": engine.status(), "trip_count": 0,
               "autostart": bool(autostart and autostart.is_enabled())}
        if cur:
            sid, s = cur
            deals = store.best_deals(sid)
            for d in deals:
                trip = Trip(d["origin"], d["destination"], date.fromisoformat(d["depart"]),
                            date.fromisoformat(d["ret"]))
                d["url"] = booking_url(trip, s)
            out.update(settings=s.to_dict(), deals=deals, history=store.history(sid),
                       all_time_low=store.all_time_low(sid), trip_count=len(build_trips(s)))
        return out

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            log.debug(fmt, *args)

        def _json(self, obj, code=200):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _host_ok(self) -> bool:
            # Blocks "DNS rebinding": another website pretending to be this computer.
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
            if host in ("127.0.0.1", "localhost"):
                return True
            self.send_error(403)
            return False

        def do_GET(self):
            if not self._host_ok():
                return
            path = self.path.split("?")[0]
            if path == "/api/ping":
                return self._json({"app": APP_ID})
            if path == "/api/state":
                return self._json(state())
            name = "index.html" if path == "/" else path.lstrip("/")
            f = (WEB / name).resolve()
            if WEB.resolve() not in f.parents or not f.is_file():
                return self.send_error(404)
            body = f.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(f.name)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if not self._host_ok():
                return
            # Refuse requests from other websites (they can't read our answers, but could poke us).
            origin = self.headers.get("Origin")
            if origin and not origin.startswith(("http://127.0.0.1", "http://localhost")):
                return self.send_error(403)
            length = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                return self._json({"ok": False, "problems": ["Bad request."]}, 400)
            path = self.path.split("?")[0]
            if path == "/api/settings":
                try:
                    s = SearchSettings.from_dict(body)
                except (TypeError, ValueError):
                    return self._json({"ok": False, "problems": ["Some of the details aren't filled in correctly."]})
                problems = engine.apply_settings(s)
                return self._json({"ok": not problems, "problems": problems,
                                   "total": 0 if problems else len(build_trips(s))})
            if path == "/api/start":
                if store.current_search() is None:
                    return self._json({"ok": False, "problems": ["Save your trip details first."],
                                       "status": engine.status()})
                engine.start()
                return self._json({"ok": True, "status": engine.status()})
            if path == "/api/stop":
                engine.stop()
                return self._json({"ok": True, "status": engine.status()})
            if path == "/api/autostart" and autostart:
                autostart.enable() if body.get("enabled") else autostart.disable()
                return self._json({"ok": True, "autostart": autostart.is_enabled()})
            self.send_error(404)

    return _Server(("127.0.0.1", port), Handler)


def ping(port: int) -> bool:
    """Is our app already running on this port?"""
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://127.0.0.1:{port}/api/ping", timeout=2) as r:
            return json.loads(r.read()).get("app") == APP_ID
    except Exception:
        return False
