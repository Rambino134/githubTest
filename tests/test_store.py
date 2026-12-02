from datetime import date, datetime

import pytest

from japanflights.config import SearchSettings, Trip
from japanflights.source import Offer
from japanflights.store import Store

T1 = Trip("LAX", "HND", date(2027, 3, 1), date(2027, 3, 8))
T2 = Trip("LAX", "KIX", date(2027, 3, 1), date(2027, 3, 8))


def settings(**kw):
    return SearchSettings(origins=["LAX"], destinations=["HND", "KIX"],
                          earliest_depart=date(2027, 3, 1), latest_return=date(2027, 3, 10), **kw)


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "db.sqlite")


def at(h):
    return datetime(2026, 12, 2, h, 0)


def test_settings_and_current(store):
    assert store.current_search() is None
    sid = store.save_settings(settings(alert_price=800))
    cur_id, cur = store.current_search()
    assert cur_id == sid and cur.alert_price == 800


def test_state(store):
    assert store.get_state("running", False) is False
    store.set_state("running", True)
    assert store.get_state("running") is True


def test_latest_observation_wins(store):
    sid = store.save_settings(settings())
    p1 = store.start_pass(sid)
    store.record(p1, T1, [Offer(900, "ANA", 0, "10:00"), Offer(800, "JAL", 1, "11:00")], at(1))
    store.record(p1, T2, [Offer(950, "ANA", 0, "10:00")], at(2))
    store.finish_pass(p1)
    p2 = store.start_pass(sid)
    store.record(p2, T1, [Offer(1000, "ANA", 0, "10:00")], at(3))
    deals = store.best_deals(sid)
    assert [(d["destination"], d["price"]) for d in deals] == [("KIX", 950), ("HND", 1000)]
    assert deals[0]["nights"] == 7 and deals[0]["depart"] == "2027-03-01"
    assert store.all_time_low(sid) == 800
    assert store.history(sid) == [
        {"pass_id": p1, "started_at": store.history(sid)[0]["started_at"], "finished": True, "cheapest": 800},
        {"pass_id": p2, "started_at": store.history(sid)[1]["started_at"], "finished": False, "cheapest": 1000},
    ]


def test_new_search_hides_old_deals(store):
    sid = store.save_settings(settings())
    p = store.start_pass(sid)
    store.record(p, T1, [Offer(900, "ANA", 0, "10:00")], at(1))
    sid2 = store.save_settings(settings())
    assert store.best_deals(sid2) == []
    assert store.history(sid2) == []
    assert store.all_time_low(sid2) is None


def test_checked_keys_and_open_pass(store):
    sid = store.save_settings(settings())
    assert store.open_pass(sid) is None
    p = store.start_pass(sid)
    store.record(p, T1, [], at(1))
    store.record(p, T2, [Offer(950, "ANA", 0, "10:00")], at(2))
    assert store.checked_keys(p) == {T1.key, T2.key}
    assert store.open_pass(sid) == p
    store.finish_pass(p)
    assert store.open_pass(sid) is None
