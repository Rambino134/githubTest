"""What she is searching for, and the list of trips that search expands into."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta

DEFAULT_DESTINATIONS = ["HND", "NRT", "KIX"]
_CODE = re.compile(r"^[A-Z]{3}$")


@dataclass
class SearchSettings:
    origins: list[str]
    destinations: list[str] = field(default_factory=lambda: list(DEFAULT_DESTINATIONS))
    earliest_depart: date | None = None
    latest_return: date | None = None
    min_nights: int = 7
    max_nights: int = 14
    adults: int = 1
    cabin: str = "economy"
    currency: str = "USD"
    alert_price: int | None = None

    def to_dict(self) -> dict:
        d = asdict(self)
        for k in ("earliest_depart", "latest_return"):
            d[k] = d[k].isoformat() if d[k] else None
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "SearchSettings":
        d = dict(d)
        for k in ("earliest_depart", "latest_return"):
            d[k] = date.fromisoformat(d[k]) if d.get(k) else None
        for k in ("min_nights", "max_nights", "adults"):
            if k in d:
                d[k] = int(d[k])
        if d.get("alert_price") in ("", None):
            d["alert_price"] = None
        else:
            d["alert_price"] = int(float(d["alert_price"]))
        allowed = cls.__dataclass_fields__.keys()
        return cls(**{k: v for k, v in d.items() if k in allowed})


@dataclass(frozen=True)
class Trip:
    origin: str
    destination: str
    depart: date
    ret: date

    @property
    def key(self) -> str:
        return f"{self.origin}-{self.destination}-{self.depart.isoformat()}-{self.ret.isoformat()}"


def _clean(codes) -> list[str]:
    return [c.strip().upper() for c in codes if c and c.strip()]


def validate(s: SearchSettings, today: date) -> list[str]:
    """Return plain-English problems with the search (empty list = fine)."""
    s.origins = _clean(s.origins)
    s.destinations = _clean(s.destinations)
    problems: list[str] = []

    if not s.origins:
        problems.append("Please enter at least one airport to fly from.")
    for c in s.origins + s.destinations:
        if not _CODE.match(c):
            problems.append(f'"{c}" doesn\'t look like an airport code. Use the 3-letter code, like LAX.')
    if not s.destinations:
        problems.append("Please pick at least one airport in Japan to fly to.")

    if not s.earliest_depart or not s.latest_return:
        problems.append("Please choose both the earliest departure date and the latest return date.")
    elif s.earliest_depart < today:
        problems.append("The earliest departure date is in the past.")
    elif s.latest_return <= s.earliest_depart:
        problems.append("The latest return date must be after the earliest departure date.")
    elif s.min_nights > s.max_nights:
        problems.append("The minimum number of nights can't be more than the maximum nights.")
    elif s.min_nights < 1:
        problems.append("The trip has to be at least 1 night.")
    elif (s.latest_return - s.earliest_depart).days < s.min_nights:
        problems.append(f"The dates are too close together for a {s.min_nights}-night trip. "
                        "Widen the dates or lower the minimum nights.")

    if not 1 <= s.adults <= 9:
        problems.append("Number of travellers must be between 1 and 9.")
    return problems


def build_trips(s: SearchSettings) -> list[Trip]:
    trips = []
    day = s.earliest_depart
    while day <= s.latest_return:
        for nights in range(s.min_nights, s.max_nights + 1):
            ret = day + timedelta(days=nights)
            if ret > s.latest_return:
                break
            for o in s.origins:
                for d in s.destinations:
                    trips.append(Trip(o, d, day, ret))
        day += timedelta(days=1)
    return trips


def default_settings() -> SearchSettings:
    """The trip she's planning: Chicago to Japan, leaving late May, ~2 weeks."""
    return SearchSettings(
        origins=["ORD"],
        destinations=list(DEFAULT_DESTINATIONS),
        earliest_depart=date(2027, 5, 22),
        latest_return=date(2027, 6, 14),
        min_nights=12,
        max_nights=16,
    )
