import json
import socket
import threading
import urllib.request
from datetime import date, datetime

import pytest

from japanflights.config import SearchSettings, Trip
from japanflights.engine import Engine
from japanflights.server import make_server, ping
from japanflights.source import Offer
from japanflights.store import Store


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class FakeAutostart:
    def __init__(self):
        self.on = False
    def is_enabled(self):
        return self.on
    def enable(self):
        self.on = True
    def disable(self):
        self.on = False


@pytest.fixture
def app(tmp_path):
    store = Store(tmp_path / "db.sqlite")
    eng = Engine(store, fetch=lambda t, s: [], delay=(5, 5), today=lambda: date(2026, 12, 2))
    auto = FakeAutostart()
    port = free_port()
    srv = make_server(eng, store, port, autostart=auto)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield {"store": store, "engine": eng, "port": port, "auto": auto}
    eng.stop()
    srv.shutdown()
    srv.server_close()


def call(port, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data,
                                 method="POST" if data is not None else "GET",
                                 headers={"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=5) as r:
        raw = r.read()
        return json.loads(raw) if r.headers.get_content_type() == "application/json" else raw.decode()


SETTINGS = {"origins": ["LAX"], "destinations": ["HND"], "earliest_depart": "2027-03-01",
            "latest_return": "2027-03-10", "min_nights": 7, "max_nights": 8, "adults": 1,
            "cabin": "economy", "currency": "USD", "alert_price": ""}


def test_index_served(app):
    assert "<html" in call(app["port"], "/").lower()


def test_state_empty(app):
    st = call(app["port"], "/api/state")
    assert st["settings"] is None and st["deals"] == [] and st["status"]["running"] is False
    assert st["autostart"] is False


def test_settings_validation_and_save(app):
    bad = call(app["port"], "/api/settings", {**SETTINGS, "origins": []})
    assert bad["ok"] is False and bad["problems"]
    good = call(app["port"], "/api/settings", SETTINGS)
    assert good == {"ok": True, "problems": [], "total": 5}
    assert call(app["port"], "/api/state")["settings"]["origins"] == ["LAX"]


def test_deals_have_urls(app):
    call(app["port"], "/api/settings", SETTINGS)
    store = app["store"]
    sid, _ = store.current_search()
    p = store.start_pass(sid)
    store.record(p, Trip("LAX", "HND", date(2027, 3, 1), date(2027, 3, 8)), [Offer(900, "ANA", 0, "10:00")],
                 datetime.now())
    st = call(app["port"], "/api/state")
    assert st["deals"][0]["price"] == 900
    assert st["deals"][0]["url"].startswith("https://www.google.com/travel/flights/search?tfs=")
    assert st["all_time_low"] == 900 and len(st["history"]) == 1


def test_start_stop(app):
    call(app["port"], "/api/settings", SETTINGS)
    assert call(app["port"], "/api/start", {})["status"]["running"] is True
    assert call(app["port"], "/api/stop", {})["status"]["running"] is False


def test_autostart_toggle(app):
    call(app["port"], "/api/autostart", {"enabled": True})
    assert app["auto"].on is True
    assert call(app["port"], "/api/state")["autostart"] is True


def test_ping(app):
    assert ping(app["port"]) is True
    assert ping(free_port()) is False


def test_port_taken(app):
    with pytest.raises(OSError):
        make_server(app["engine"], app["store"], app["port"])


def test_rejects_foreign_host_header(app):
    import urllib.error
    req = urllib.request.Request(f"http://127.0.0.1:{app['port']}/api/state", headers={"Host": "evil.example"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with pytest.raises(urllib.error.HTTPError) as e:
        opener.open(req, timeout=5)
    assert e.value.code == 403
