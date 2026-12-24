"""Turn live flight data into the inputs of the delay rule."""

from __future__ import annotations

from app.predict.delay_v1 import AircraftSize, FlightSnapshot, IncomingFlight
from app.services.aerodatabox import FlightInfo

LOW_COST = {"FR", "RK", "U2", "EC", "DS", "W6", "W4", "W9", "VY", "EW", "DY", "D8", "HV", "TO",
            "V7", "LS", "4U", "XR", "XQ", "PC", "BY", "X3"}
WIDE = ("A330", "A340", "A350", "A380", "747", "767", "777", "787")
REGIONAL = ("Embraer", "ATR", "CRJ", "Dash 8", "DHC-8", "Bombardier", "E190", "E195")


def aircraft_size(model: str | None) -> AircraftSize:
    m = model or ""
    if any(w in m for w in WIDE):
        return AircraftSize.WIDE
    if any(r in m for r in REGIONAL):
        return AircraftSize.REGIONAL
    return AircraftSize.NARROW


def snapshot_from(info: FlightInfo) -> FlightSnapshot:
    inc = info.incoming
    return FlightSnapshot(
        scheduled_departure=info.sched_dep,
        aircraft_size=aircraft_size(info.model),
        low_cost=(info.airline_iata or info.number[:2]) in LOW_COST,
        incoming=IncomingFlight(eta=inc.eta, airborne=inc.airborne) if inc else None,
        airline_estimated_departure=info.revised_dep,
        cancelled=info.cancelled,
    )
