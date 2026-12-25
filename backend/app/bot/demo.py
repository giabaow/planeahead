"""/demo: replay a real case, so the alert can be shown on demand.

Recorded by the Phase 0 test on 24 Dec 2026 at 15:30 EET (30 min before departure):
easyJet U27174 Berlin -> Barcelona, scheduled 15:05 local. Its incoming plane EC7173
from Barcelona was landing at 14:51 local, so it couldn't be ready on time. From the incoming
plane alone, PlaneAhead's V1 rule predicts 21 minutes (25 when easyJet's own revised time is
added); the flight took off at 15:46, about 26 min late at the gate.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

from app.services.aerodatabox import FlightInfo, Incoming

CET = timezone(timedelta(hours=1))

U27174 = FlightInfo(
    number="U27174",
    date="2026-12-24",
    status="Expected",
    airline_iata="U2",
    origin_icao="EDDB",
    origin_iata="BER",
    destination_iata="BCN",
    destination_name="Barcelona",
    sched_dep=datetime(2026, 12, 24, 14, 5, tzinfo=UTC),
    sched_dep_local=datetime(2026, 12, 24, 15, 5, tzinfo=CET),
    revised_dep=None,  # leave the airline's own estimate out: show what the incoming plane alone tells us
    gate="A34",
    registration="OE-LKF",
    model="Airbus A319",
    incoming=Incoming(number="EC7173", from_airport="BCN",
                      eta=datetime(2026, 12, 24, 13, 51, tzinfo=UTC), airborne=True),
    distance_km=1502.37,
    origin_country="DE",
    destination_country="ES",
)
