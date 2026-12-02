from datetime import date
from types import SimpleNamespace as NS

import pytest
from fast_flights import FlightsNotFound

from japanflights.config import SearchSettings, Trip
from japanflights.source import NoFlights, Offer, SourceError, booking_url, fetch_offers

TRIP = Trip("LAX", "HND", date(2027, 3, 10), date(2027, 3, 20))
S = SearchSettings(origins=["LAX"], destinations=["HND"])


def flight(price, airlines, legs, hh=21, mm=20):
    segs = [NS(departure=NS(date=(2027, 3, 10), time=(hh, mm)))] + [NS(departure=None)] * (legs - 1)
    return NS(price=price, airlines=airlines, flights=segs)


def test_maps_results():
    seen = {}

    def fake_get(q):
        seen["q"] = q
        return [flight(1027, ["Cathay Pacific"], 2), flight(1190, ["EVA Air", "ANA"], 1, 9, 5)]

    offers = fetch_offers(TRIP, S, get=fake_get)
    assert offers == [Offer(1027, "Cathay Pacific", 1, "21:20"), Offer(1190, "EVA Air, ANA", 0, "09:05")]
    assert seen["q"].currency == "USD"


def test_no_flights_raises_no_flights():
    def fake_get(q):
        raise FlightsNotFound("none")
    with pytest.raises(NoFlights):
        fetch_offers(TRIP, S, get=fake_get)


def test_blocked_page_is_source_error():
    def fake_get(q):
        raise AttributeError("'NoneType' object has no attribute 'text'")
    with pytest.raises(SourceError):
        fetch_offers(TRIP, S, get=fake_get)


def test_booking_url():
    url = booking_url(TRIP, S)
    assert url.startswith("https://www.google.com/travel/flights/search?tfs=")
    assert "curr=USD" in url
