from datetime import date

from japanflights.config import build_trips, default_settings, validate
from japanflights.main import seed_default_search
from japanflights.store import Store


def test_default_trip_is_chicago_late_may_two_weeks():
    s = default_settings()
    assert s.origins == ["ORD"]
    assert s.destinations == ["HND", "NRT", "KIX"]
    assert s.earliest_depart == date(2027, 5, 22) and s.latest_return == date(2027, 6, 14)
    assert (s.min_nights, s.max_nights) == (12, 16)
    assert validate(s, date(2026, 12, 2)) == []
    assert len(build_trips(s)) == 150


def test_seed_only_when_no_search(tmp_path):
    store = Store(tmp_path / "db.sqlite")
    seed_default_search(store)
    sid, s = store.current_search()
    assert s.origins == ["ORD"]
    seed_default_search(store)          # second launch: leaves her search alone
    assert store.current_search()[0] == sid
