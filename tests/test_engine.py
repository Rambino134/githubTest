import time
from datetime import date

import pytest

from japanflights.config import SearchSettings, build_trips
from japanflights.engine import Engine
from japanflights.source import NoFlights, Offer, SourceError
from japanflights.store import Store

TODAY = date(2026, 12, 2)


def settings(**kw):
    base = dict(origins=["LAX"], destinations=["HND"], earliest_depart=date(2027, 3, 1),
                latest_return=date(2027, 3, 10), min_nights=7, max_nights=8)
    base.update(kw)
    return SearchSettings(**base)   # 3 + 2 = 5 trips


def wait_until(cond, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.01)
    raise AssertionError("condition never became true")


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "db.sqlite")


def make_engine(store, fetch, **kw):
    kw.setdefault("delay", (0, 0))
    kw.setdefault("backoff", 0)
    return Engine(store, fetch=fetch, today=lambda: TODAY, **kw)


def test_completes_pass_and_starts_another(store):
    calls = []
    eng = make_engine(store, lambda trip, s: calls.append(trip) or [Offer(1000, "ANA", 0, "10:00")])
    assert eng.apply_settings(settings()) == []
    eng.start()
    wait_until(lambda: len(calls) >= 7)
    eng.stop()
    sid, _ = store.current_search()
    assert len(store.history(sid)) >= 2
    assert store.history(sid)[0]["finished"] is True
    assert store.get_state("running") is False


def test_resumes_skipping_checked(store):
    sid = store.save_settings(settings())
    trips = build_trips(settings())
    p = store.start_pass(sid)
    from datetime import datetime
    for t in trips[:3]:
        store.record(p, t, [], datetime.now())
    calls = []
    eng = make_engine(store, lambda trip, s: calls.append(trip) or [])
    eng.start()
    wait_until(lambda: store.open_pass(sid) != p)
    eng.stop()
    assert calls[:2] == trips[3:5]


def test_failures_back_off_and_survive(store):
    n = {"calls": 0}
    messages = []

    def fetch(trip, s):
        n["calls"] += 1
        if n["calls"] <= 3:
            raise SourceError("blocked")
        return [Offer(900, "JAL", 1, "08:00")]

    eng = make_engine(store, fetch)
    eng.apply_settings(settings())
    orig_wait = eng._wait

    def spy_wait(seconds):
        messages.append(eng.status()["message"])
        return orig_wait(seconds)
    eng._wait = spy_wait
    eng.start()
    wait_until(lambda: n["calls"] >= 6)
    eng.stop()
    assert any("Google isn't answering right now" in m for m in messages)
    sid, _ = store.current_search()
    assert store.all_time_low(sid) == 900
    # the trip that failed was retried, not skipped
    p = store.history(sid)[0]["pass_id"]
    assert build_trips(settings())[0].key in store.checked_keys(p)


def test_notify_only_on_new_low(store):
    prices = iter([1000, 1100, 950, 990, 990] + [2000] * 100)
    notes = []
    eng = make_engine(store, lambda trip, s: [Offer(next(prices), "ANA", 0, "10:00")],
                      notify=lambda title, msg: notes.append(msg))
    eng.apply_settings(settings())
    eng.start()
    wait_until(lambda: len(store.history(store.current_search()[0])) >= 2)
    eng.stop()
    assert len(notes) == 1 and "950" in notes[0]


def test_alert_price_notifies(store):
    notes = []
    eng = make_engine(store, lambda trip, s: [Offer(800, "ANA", 0, "10:00")],
                      notify=lambda title, msg: notes.append(msg))
    eng.apply_settings(settings(alert_price=850))
    eng.start()
    wait_until(lambda: len(notes) >= 1)
    eng.stop()
    assert "800" in notes[0]


def test_bad_settings_rejected(store):
    eng = make_engine(store, lambda trip, s: [])
    problems = eng.apply_settings(settings(origins=[]))
    assert problems and store.current_search() is None


def test_changing_search_restarts(store):
    eng = make_engine(store, lambda trip, s: [], delay=(0.05, 0.05))
    eng.apply_settings(settings())
    eng.start()
    first = store.current_search()[0]
    eng.apply_settings(settings(destinations=["KIX"]))
    sid, s = store.current_search()
    assert sid != first and s.destinations == ["KIX"]
    assert eng.is_running
    eng.stop()


def test_past_dates_are_skipped(store):
    calls = []
    eng = Engine(store, fetch=lambda trip, s: calls.append(trip) or [], delay=(0, 0), backoff=0,
                 today=lambda: date(2027, 3, 3))
    store.save_settings(settings())
    eng.start()
    wait_until(lambda: len(calls) >= 1)
    eng.stop()
    assert all(t.depart >= date(2027, 3, 3) for t in calls)


def test_no_flights_retried_once_then_recorded(store):
    calls = []

    def fetch(trip, s):
        calls.append(trip.key)
        if len(calls) == 1:
            raise NoFlights("flaky")          # first answer for trip 1 is a hiccup
        if trip.key == build_trips(settings())[1].key:
            raise NoFlights("really none")    # trip 2 genuinely has nothing
        return [Offer(900, "ANA", 0, "10:00")]

    eng = make_engine(store, fetch)
    eng.apply_settings(settings())
    eng.start()
    sid = store.current_search()[0]
    wait_until(lambda: len(store.history(sid)) >= 1 and store.history(sid)[0]["finished"])
    eng.stop()
    trips = build_trips(settings())
    assert calls[:2] == [trips[0].key, trips[0].key]          # retried
    assert calls.count(trips[1].key) >= 2                      # retried once, then given up
    p = store.history(sid)[0]["pass_id"]
    assert trips[1].key in store.checked_keys(p)               # recorded as checked


def test_pause_then_start_never_runs_two_loops(store):
    import threading
    release = threading.Event()
    callers = []

    def slow_fetch(trip, s):
        callers.append(threading.get_ident())
        release.wait(2)
        return []

    eng = make_engine(store, slow_fetch, delay=(0.01, 0.01))
    eng.join_timeout = 0.1   # a real Google request can outlast the pause wait
    eng.apply_settings(settings())
    eng.start()
    wait_until(lambda: len(callers) == 1)
    old = callers[0]
    eng.stop()            # old loop is stuck inside a slow request
    eng.start()
    wait_until(lambda: len(callers) == 2)
    release.set()
    wait_until(lambda: len(callers) >= 6)
    eng.stop()
    assert callers.count(old) == 1   # the old loop never asked Google again


def test_notify_uses_currency(store):
    notes = []
    eng = make_engine(store, lambda trip, s: [Offer(800, "ANA", 0, "10:00")],
                      notify=lambda title, msg: notes.append(msg))
    eng.apply_settings(settings(alert_price=850, currency="EUR"))
    eng.start()
    wait_until(lambda: len(notes) >= 1)
    eng.stop()
    assert "800 EUR" in notes[0] and "$" not in notes[0]
