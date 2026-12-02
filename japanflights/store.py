"""Saves searches, every price check, and passes in a small SQLite file."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from .config import SearchSettings, Trip
from .source import Offer

SCHEMA = """
CREATE TABLE IF NOT EXISTS searches (id INTEGER PRIMARY KEY, settings TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS passes (
    id INTEGER PRIMARY KEY, search_id INTEGER NOT NULL, started_at TEXT NOT NULL, finished_at TEXT);
CREATE TABLE IF NOT EXISTS checks (
    id INTEGER PRIMARY KEY, pass_id INTEGER NOT NULL, search_id INTEGER NOT NULL, trip_key TEXT NOT NULL,
    origin TEXT, destination TEXT, depart TEXT, ret TEXT,
    price INTEGER, airline TEXT, stops INTEGER, depart_time TEXT, checked_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS checks_search ON checks(search_id, trip_key, id);
CREATE INDEX IF NOT EXISTS checks_pass ON checks(pass_id);
"""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Store:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript(SCHEMA)

    def _q(self, sql, args=()):
        with self._lock, self._db:
            return self._db.execute(sql, args).fetchall()

    def _insert(self, sql, args=()) -> int:
        with self._lock, self._db:
            return self._db.execute(sql, args).lastrowid

    # searches
    def save_settings(self, s: SearchSettings) -> int:
        sid = self._insert("INSERT INTO searches(settings, created_at) VALUES (?, ?)",
                           (json.dumps(s.to_dict()), _now()))
        self.set_state("current_search", sid)
        return sid

    def current_search(self) -> tuple[int, SearchSettings] | None:
        sid = self.get_state("current_search")
        if sid is None:
            return None
        rows = self._q("SELECT settings FROM searches WHERE id=?", (sid,))
        return (sid, SearchSettings.from_dict(json.loads(rows[0]["settings"]))) if rows else None

    # state
    def get_state(self, key, default=None):
        rows = self._q("SELECT value FROM state WHERE key=?", (key,))
        return json.loads(rows[0]["value"]) if rows else default

    def set_state(self, key, value):
        self._q("INSERT INTO state(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(value)))

    # passes
    def start_pass(self, search_id: int) -> int:
        return self._insert("INSERT INTO passes(search_id, started_at) VALUES (?, ?)", (search_id, _now()))

    def finish_pass(self, pass_id: int):
        self._q("UPDATE passes SET finished_at=? WHERE id=?", (_now(), pass_id))

    def open_pass(self, search_id: int) -> int | None:
        rows = self._q("SELECT id FROM passes WHERE search_id=? AND finished_at IS NULL ORDER BY id DESC LIMIT 1",
                       (search_id,))
        return rows[0]["id"] if rows else None

    def checked_keys(self, pass_id: int) -> set[str]:
        return {r["trip_key"] for r in self._q("SELECT trip_key FROM checks WHERE pass_id=?", (pass_id,))}

    def record(self, pass_id: int, trip: Trip, offers: list[Offer], checked_at: datetime):
        sid = self._q("SELECT search_id FROM passes WHERE id=?", (pass_id,))[0]["search_id"]
        best = min(offers, key=lambda o: o.price) if offers else None
        self._insert(
            "INSERT INTO checks(pass_id, search_id, trip_key, origin, destination, depart, ret, price, airline,"
            " stops, depart_time, checked_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (pass_id, sid, trip.key, trip.origin, trip.destination, trip.depart.isoformat(), trip.ret.isoformat(),
             best.price if best else None, best.airline if best else None, best.stops if best else None,
             best.depart_time if best else None, checked_at.isoformat(timespec="seconds")))

    # views
    def best_deals(self, search_id: int, limit: int = 20) -> list[dict]:
        rows = self._q(
            """SELECT c.* FROM checks c
               JOIN (SELECT trip_key, MAX(id) AS id FROM checks WHERE search_id=? GROUP BY trip_key) latest
                 ON c.id = latest.id
               WHERE c.price IS NOT NULL ORDER BY c.price, c.depart LIMIT ?""", (search_id, limit))
        out = []
        for r in rows:
            d = {k: r[k] for k in ("origin", "destination", "depart", "ret", "price", "airline", "stops",
                                   "depart_time", "checked_at")}
            d["nights"] = (datetime.fromisoformat(r["ret"]) - datetime.fromisoformat(r["depart"])).days
            out.append(d)
        return out

    def history(self, search_id: int) -> list[dict]:
        rows = self._q(
            """SELECT p.id, p.started_at, p.finished_at, MIN(c.price) AS cheapest FROM passes p
               JOIN checks c ON c.pass_id = p.id WHERE p.search_id=? AND c.price IS NOT NULL
               GROUP BY p.id ORDER BY p.id""", (search_id,))
        return [{"pass_id": r["id"], "started_at": r["started_at"], "finished": r["finished_at"] is not None,
                 "cheapest": r["cheapest"]} for r in rows]

    def all_time_low(self, search_id: int) -> int | None:
        return self._q("SELECT MIN(price) AS m FROM checks WHERE search_id=?", (search_id,))[0]["m"]
