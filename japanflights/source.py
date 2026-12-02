"""Gets prices from Google Flights (via the fast-flights library)."""
from __future__ import annotations

import logging
from dataclasses import dataclass

import fast_flights
from fast_flights import FlightQuery, FlightsNotFound, Passengers, create_query

from .config import SearchSettings, Trip

log = logging.getLogger(__name__)


@dataclass
class Offer:
    price: int
    airline: str
    stops: int
    depart_time: str


class NoFlights(Exception):
    """Google said "no flights". Sometimes that's a hiccup, so the engine asks again once."""


class SourceError(Exception):
    """Temporary problem getting prices (no internet, Google blocked us, page changed)."""


def _query(trip: Trip, s: SearchSettings):
    return create_query(
        flights=[
            FlightQuery(date=trip.depart.isoformat(), from_airport=trip.origin, to_airport=trip.destination),
            FlightQuery(date=trip.ret.isoformat(), from_airport=trip.destination, to_airport=trip.origin),
        ],
        trip="round-trip",
        seat=s.cabin,
        passengers=Passengers(adults=s.adults),
        language="en-US",
        currency=s.currency,
    )


def fetch_offers(trip: Trip, s: SearchSettings, get=fast_flights.get_flights) -> list[Offer]:
    try:
        results = get(_query(trip, s))
    except FlightsNotFound as e:
        log.info("%s: no flights (%s)", trip.key, e)
        raise NoFlights(str(e)) from e
    except Exception as e:  # network errors, block/consent pages, parser breakage
        raise SourceError(f"{type(e).__name__}: {e}") from e

    offers = []
    for f in results:
        if not f.price:
            continue
        hh, mm = f.flights[0].departure.time if f.flights and f.flights[0].departure else (0, 0)
        offers.append(Offer(
            price=int(f.price),
            airline=", ".join(f.airlines) or "Unknown airline",
            stops=max(len(f.flights) - 1, 0),
            depart_time=f"{hh:02d}:{mm:02d}",
        ))
    log.info("%s: %d offers", trip.key, len(offers))
    return offers


def booking_url(trip: Trip, s: SearchSettings) -> str:
    return _query(trip, s).url()
