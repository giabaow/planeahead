"""AeroDataBox client (chosen in Phase 0, doc section 8 item 1).

Two calls per check:
  1. /flights/number/{flight}/{date}  -> our flight, incl. aircraft registration
  2. /flights/reg/{reg}/{date}        -> that aircraft's legs today -> the incoming flight

Parsing is kept in pure functions (parse_flight, pick_incoming) so it can be tested
with saved responses and no network.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from urllib.parse import quote

import httpx

# Statuses where the incoming plane's arrival time is based on real movement.
AIRBORNE_OR_LANDED = {"Departed", "EnRoute", "Approaching", "Arrived"}
CANCELLED = {"Canceled", "CanceledUncertain"}


@dataclass(frozen=True)
class Incoming:
    number: str
    from_airport: str | None
    eta: datetime                  # best known arrival at our origin (UTC-aware)
    airborne: bool


@dataclass(frozen=True)
class FlightInfo:
    number: str
    date: str                      # local departure date, YYYY-MM-DD
    status: str
    airline_iata: str | None
    origin_icao: str | None
    origin_iata: str | None
    destination_iata: str | None
    destination_name: str | None
    sched_dep: datetime            # UTC-aware
    sched_dep_local: datetime      # aware, departure airport's offset (for display)
    revised_dep: datetime | None   # airline's revised time, if any
    gate: str | None
    registration: str | None
    model: str | None
    incoming: Incoming | None = None
    distance_km: float | None = None
    origin_country: str | None = None
    destination_country: str | None = None

    @property
    def cancelled(self) -> bool:
        return self.status in CANCELLED

    @property
    def departed(self) -> bool:
        return self.status in AIRBORNE_OR_LANDED


def _t(leg: dict, which: str, kind: str = "utc") -> datetime | None:
    s = ((leg or {}).get(which) or {}).get(kind)
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def normalize_flight_number(raw: str) -> str:
    """'lh 192,' -> 'LH192': drop spaces and punctuation people type around it."""
    return "".join(ch for ch in raw if ch.isalnum()).upper()


def parse_flight(data, date: str) -> FlightInfo | None:
    """Turn a /flights/number response into FlightInfo (first leg leaving on `date`)."""
    legs = data if isinstance(data, list) else []
    for f in legs:
        dep, arr = f.get("departure") or {}, f.get("arrival") or {}
        sched, sched_local = _t(dep, "scheduledTime"), _t(dep, "scheduledTime", "local")
        if not sched or not sched_local:
            continue
        if sched_local.date().isoformat() != date:  # e.g. last night's leg landing today
            continue
        revised = _t(dep, "revisedTime") or _t(dep, "predictedTime")
        return FlightInfo(
            number=normalize_flight_number(f.get("number") or ""),
            date=date,
            status=f.get("status") or "Unknown",
            airline_iata=(f.get("airline") or {}).get("iata"),
            origin_icao=(dep.get("airport") or {}).get("icao"),
            origin_iata=(dep.get("airport") or {}).get("iata"),
            destination_iata=(arr.get("airport") or {}).get("iata"),
            destination_name=(arr.get("airport") or {}).get("name"),
            sched_dep=sched,
            sched_dep_local=sched_local,
            revised_dep=revised,
            gate=dep.get("gate"),
            registration=((f.get("aircraft") or {}).get("reg") or "").replace(" ", "") or None,
            model=(f.get("aircraft") or {}).get("model"),
            distance_km=(f.get("greatCircleDistance") or {}).get("km"),
            origin_country=(dep.get("airport") or {}).get("countryCode"),
            destination_country=(arr.get("airport") or {}).get("countryCode"),
        )
    return None


def pick_incoming(data, origin_icao: str, before: datetime) -> Incoming | None:
    """From an aircraft's legs, pick the last one arriving at our origin before our departure."""
    best, best_sched = None, None
    for leg in data if isinstance(data, list) else []:
        arr = leg.get("arrival") or {}
        if (arr.get("airport") or {}).get("icao") != origin_icao:
            continue
        sched = _t(arr, "scheduledTime")
        if not sched or sched >= before:
            continue
        if best_sched is None or sched > best_sched:
            best, best_sched = leg, sched
    if best is None:
        return None
    arr = best.get("arrival") or {}
    eta = _t(arr, "runwayTime") or _t(arr, "revisedTime") or _t(arr, "predictedTime") or best_sched
    return Incoming(
        number=normalize_flight_number(best.get("number") or ""),
        from_airport=((best.get("departure") or {}).get("airport") or {}).get("iata"),
        eta=eta,
        airborne=(best.get("status") in AIRBORNE_OR_LANDED),
    )


class AeroDataBoxError(Exception):
    pass


class AeroDataBox:
    def __init__(self, api_key: str, host: str = "aerodatabox.p.rapidapi.com",
                 transport: httpx.AsyncBaseTransport | None = None):
        self.client = httpx.AsyncClient(
            base_url=f"https://{host}",
            headers={"X-RapidAPI-Key": api_key, "X-RapidAPI-Host": host},
            params={"withAircraftImage": "false", "withLocation": "false"},
            timeout=20,
            transport=transport,
        )
        self.calls = 0  # running total, to keep an eye on the plan's quota

    async def _get(self, path: str, params: dict | None = None):
        self.calls += 1
        r = await self.client.get(path, params=params)
        if r.status_code in (204, 400, 404):  # no such flight / invalid number or date
            return []
        if r.status_code in (401, 403, 429):
            raise AeroDataBoxError(f"AeroDataBox HTTP {r.status_code}: {r.text[:120]}")
        r.raise_for_status()
        return r.json()

    async def get_flight(self, number: str, date: str, with_incoming: bool = True) -> FlightInfo | None:
        number = quote(normalize_flight_number(number), safe="")
        info = parse_flight(await self._get(f"/flights/number/{number}/{quote(date, safe='')}",
                                            {"dateLocalRole": "Departure"}), date)
        if info is None or not with_incoming or not (info.registration and info.origin_icao):
            return info
        legs = await self._get(f"/flights/reg/{quote(info.registration, safe='')}/{date}")
        incoming = pick_incoming(legs, info.origin_icao, info.sched_dep)
        return FlightInfo(**{**info.__dict__, "incoming": incoming})

    async def search_departures(self, origin_iata: str, day: str, time_of_day: str,
                      airline_iata: str | None = None, destination_iata: str | None = None) -> list[Departure]:
        found: list[Departure] = []
        for start, end in TIME_WINDOWS.get(time_of_day, TIME_WINDOWS["any"]):
            self.calls += 1
            r = await self.client.get(
                f"/flights/airports/iata/{origin_iata}/{day}T{start}/{day}T{end}",
                params={"direction": "Departure", "withCodeshared": "false", "withCargo": "false",
                        "withPrivate": "false", "withCancelled": "true", "withLeg": "false"})
            if r.status_code in (204, 400, 404):
                continue
            if r.status_code in (401, 403, 429):
                raise AeroDataBoxError(f"AeroDataBox HTTP {r.status_code}")
            r.raise_for_status()
            found += parse_departures(r.json())
        return sorted(
            (d for d in found
             if (not airline_iata or d.airline_iata == airline_iata)
             and (not destination_iata or d.destination_iata == destination_iata)),
            key=lambda d: d.sched_local)

    async def aclose(self) -> None:
        await self.client.aclose()


# ---------- departure search (for questions without a flight number) ----------

TIME_WINDOWS = {  # local time at the departure airport
    "night": [("00:00", "04:59")],
    "morning": [("05:00", "11:59")],
    "afternoon": [("12:00", "17:59")],
    "evening": [("18:00", "23:59")],
    "any": [("00:00", "11:59"), ("12:00", "23:59")],  # the API allows 12 h per call
}


@dataclass(frozen=True)
class Departure:
    number: str
    airline_iata: str | None
    destination_iata: str | None
    sched_local: datetime


def parse_departures(data) -> list[Departure]:
    out = []
    for f in (data or {}).get("departures", []) if isinstance(data, dict) else []:
        if f.get("isCargo") or f.get("codeshareStatus") == "IsCodeshared":
            continue
        mv = f.get("movement") or {}
        when = _t(mv, "scheduledTime", "local")
        number = normalize_flight_number(f.get("number") or "")
        if when and number:
            out.append(Departure(number, (f.get("airline") or {}).get("iata"),
                                 (mv.get("airport") or {}).get("iata"), when))
    return out
