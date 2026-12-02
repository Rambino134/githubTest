"""The background searcher: works through every trip, over and over, politely."""
from __future__ import annotations

import logging
import random
import threading
from datetime import date, datetime, timedelta

from .config import SearchSettings, build_trips, validate
from .source import NoFlights, SourceError, fetch_offers
from .store import Store

log = logging.getLogger(__name__)
FAILS_BEFORE_BACKOFF = 3


def _fmt(d: date) -> str:
    return d.strftime("%b %d").replace(" 0", " ")


class Engine:
    def __init__(self, store: Store, fetch=fetch_offers, notify=lambda title, msg: None,
                 delay=(15, 30), backoff=600, today=date.today):
        self.store = store
        self.fetch = fetch
        self.notify = notify
        self.delay = delay
        self.backoff = backoff
        self.today = today
        self._stop = threading.Event()   # stop signal of the current loop
        self._local = threading.local()  # each loop thread remembers its own signal
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self.join_timeout = 10
        self.checked = 0
        self.total = 0
        self.message = "Not searching yet. Enter your trip and press Start."
        self.last_error: str | None = None

    # ---- control -------------------------------------------------------
    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and not self._stop.is_set()

    def start(self):
        with self._lock:
            self.store.set_state("running", True)
            if self.is_running:
                return
            # A fresh signal: an old loop stuck in a slow request keeps its own (already set)
            # signal and exits when the request returns, so two loops never run together.
            self._stop = threading.Event()
            self._thread = threading.Thread(target=self._run, args=(self._stop,), name="searcher",
                                            daemon=True)
            self._thread.start()

    def stop(self, remember=True):
        with self._lock:
            if remember:
                self.store.set_state("running", False)
            self._stop.set()
            t = self._thread
        if t:
            t.join(timeout=self.join_timeout)
        self._thread = None
        self.message = "Paused. Press Start to keep searching."

    def apply_settings(self, s: SearchSettings) -> list[str]:
        problems = validate(s, self.today())
        if problems:
            return problems
        was_running = self.is_running
        if was_running:
            self.stop(remember=False)
        self.store.save_settings(s)
        self.checked, self.total = 0, len(build_trips(s))
        if was_running:
            self.start()
        else:
            self.message = "Search saved. Press Start to begin."
        return []

    def status(self) -> dict:
        return {"running": self.is_running, "checked": self.checked, "total": self.total,
                "message": self.message, "last_error": self.last_error}

    # ---- loop ----------------------------------------------------------
    def _stopping(self) -> threading.Event:
        return getattr(self._local, "stop", self._stop)

    def _wait(self, seconds: float) -> bool:
        """Sleep; returns True if this loop was asked to stop."""
        return self._stopping().wait(seconds)

    def _run(self, stop: threading.Event):
        self._local.stop = stop
        try:
            while not stop.is_set():
                if not self._run_pass():
                    return
        except Exception:  # never die silently
            log.exception("searcher crashed")
            self.message = "Something went wrong while searching. Try pressing Start again."

    def _run_pass(self) -> bool:
        """One full pass over all trips. Returns False if the loop should end."""
        cur = self.store.current_search()
        if cur is None:
            self.message = "Enter your trip details and press Save first."
            return False
        sid, s = cur
        today = self.today()
        trips = [t for t in build_trips(s) if t.depart >= today]
        if not trips:
            self.message = "All the dates in this search have passed. Please choose new dates."
            return False

        pass_id = self.store.open_pass(sid) or self.store.start_pass(sid)
        done = self.store.checked_keys(pass_id)
        self.total = len(trips)
        self.checked = sum(1 for t in trips if t.key in done)
        low = self.store.all_time_low(sid)
        alerted = None
        fails = 0
        retried: set[str] = set()

        todo = [t for t in trips if t.key not in done]
        i = 0
        while i < len(todo):
            if self._stopping().is_set():
                return False
            trip = todo[i]
            self.message = (f"Checking {trip.origin} → {trip.destination}, "
                            f"{_fmt(trip.depart)} – {_fmt(trip.ret)}…")
            try:
                offers = self.fetch(trip, s)
                if self._stopping().is_set():
                    return False  # paused or search changed while we were waiting on Google
            except NoFlights:
                if trip.key not in retried:
                    retried.add(trip.key)
                    if self._wait(random.uniform(*self.delay)):
                        return False
                    continue  # ask once more before believing it
                offers = []
            except SourceError as e:
                fails += 1
                self.last_error = str(e)
                log.warning("fetch failed (%s): %s", fails, e)
                if fails >= FAILS_BEFORE_BACKOFF:
                    at = (datetime.now() + timedelta(seconds=self.backoff)).strftime("%I:%M %p").lstrip("0")
                    self.message = f"Google isn't answering right now — trying again at {at}."
                    if self._wait(self.backoff):
                        return False
                    fails = 0
                elif self._wait(random.uniform(*self.delay)):
                    return False
                continue  # retry the same trip
            fails = 0
            self.last_error = None
            self.store.record(pass_id, trip, offers, datetime.now())
            self.checked += 1
            i += 1

            if offers:
                best = min(o.price for o in offers)
                price = f"${best}" if s.currency == "USD" else f"{best} {s.currency}"
                route = f"{trip.origin} → {trip.destination}, {_fmt(trip.depart)} – {_fmt(trip.ret)}"
                if low is not None and best < low:
                    self.notify("New lowest price!", f"{price} — {route}")
                elif s.alert_price and best <= s.alert_price and (alerted is None or best < alerted):
                    self.notify("Price alert", f"{price} — {route}")
                    alerted = best
                if low is None or best < low:
                    low = best

            if i < len(todo) and self._wait(random.uniform(*self.delay)):
                return False

        self.store.finish_pass(pass_id)
        self.message = "Finished checking everything — starting a fresh round."
        return not self._wait(random.uniform(*self.delay))
