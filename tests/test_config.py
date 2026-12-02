from datetime import date

from japanflights.config import SearchSettings, Trip, build_trips, validate

TODAY = date(2026, 12, 2)


def make(**kw):
    base = dict(origins=["LAX"], destinations=["HND", "KIX"],
                earliest_depart=date(2027, 3, 1), latest_return=date(2027, 3, 10),
                min_nights=7, max_nights=8)
    base.update(kw)
    return SearchSettings(**base)


def test_build_trips_counts():
    trips = build_trips(make())
    # nights 7: departs 03-01..03-03 (3); nights 8: 03-01..03-02 (2); x 2 dests
    assert len(trips) == 10
    assert all(t.ret <= date(2027, 3, 10) for t in trips)
    assert all((t.ret - t.depart).days in (7, 8) for t in trips)
    assert trips[0] == Trip("LAX", "HND", date(2027, 3, 1), date(2027, 3, 8))


def test_trip_key():
    t = Trip("LAX", "HND", date(2027, 3, 10), date(2027, 3, 20))
    assert t.key == "LAX-HND-2027-03-10-2027-03-20"


def test_validate_ok_and_normalises_codes():
    s = make(origins=["lax "], destinations=["hnd"])
    assert validate(s, TODAY) == []
    assert s.origins == ["LAX"] and s.destinations == ["HND"]


def one_problem(s, word):
    problems = validate(s, TODAY)
    assert len(problems) == 1, problems
    assert word in problems[0].lower()


def test_validate_blank_origin():
    one_problem(make(origins=[]), "from")


def test_validate_bad_code():
    one_problem(make(origins=["LA"]), "la")


def test_validate_no_destination():
    one_problem(make(destinations=[]), "to")


def test_validate_return_before_depart():
    one_problem(make(latest_return=date(2027, 2, 1)), "after")


def test_validate_range_too_short():
    one_problem(make(latest_return=date(2027, 3, 5)), "nights")


def test_validate_past_date():
    one_problem(make(earliest_depart=date(2026, 11, 1)), "past")


def test_validate_nights_order():
    one_problem(make(min_nights=10, max_nights=8), "nights")


def test_settings_roundtrip():
    s = make(alert_price=900)
    assert SearchSettings.from_dict(s.to_dict()) == s
