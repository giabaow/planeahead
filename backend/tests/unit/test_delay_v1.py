from datetime import datetime, timedelta, timezone

from app.predict.delay_v1 import (
    AircraftSize, Confidence, DelayParams, FlightSnapshot, IncomingFlight, estimate,
)

DEP = datetime(2026, 12, 23, 14, 0, tzinfo=timezone.utc)


def at(minutes: int) -> datetime:
    """A time relative to the scheduled departure."""
    return DEP + timedelta(minutes=minutes)


def test_incoming_on_time_gives_on_time_high_confidence():
    # plane lands 60 min before departure, A320 needs 45 -> on time
    e = estimate(FlightSnapshot(DEP, incoming=IncomingFlight(eta=at(-60), airborne=True)))
    assert (e.delay_min, e.low_min, e.high_min) == (0, 0, 0)
    assert e.confidence == Confidence.HIGH
    assert e.label == "on time"
    assert "on_track" in e.reasons


def test_late_incoming_aircraft_pushes_departure():
    # lands 10 min before departure + 45 turnaround -> 35 min late, range 25-45
    e = estimate(FlightSnapshot(DEP, incoming=IncomingFlight(eta=at(-10), airborne=True)))
    assert (e.delay_min, e.low_min, e.high_min) == (35, 25, 45)
    assert "late_incoming_aircraft" in e.reasons
    assert e.label == "about 25-45 min late"


def test_incoming_not_airborne_is_medium_confidence():
    e = estimate(FlightSnapshot(DEP, incoming=IncomingFlight(eta=at(-10), airborne=False)))
    assert e.confidence == Confidence.MEDIUM
    assert (e.low_min, e.high_min) == (15, 55)


def test_low_cost_narrow_uses_shorter_turnaround():
    e = estimate(FlightSnapshot(DEP, low_cost=True, incoming=IncomingFlight(eta=at(-10), airborne=True)))
    assert e.delay_min == 25  # 35 min turnaround instead of 45


def test_wide_body_needs_longer_turnaround():
    e = estimate(FlightSnapshot(DEP, aircraft_size=AircraftSize.WIDE,
                                incoming=IncomingFlight(eta=at(-60), airborne=True)))
    assert e.delay_min == 15  # 75 min turnaround


def test_unknown_incoming_falls_back_to_airline_status_low_confidence():
    e = estimate(FlightSnapshot(DEP))
    assert e.confidence == Confidence.LOW
    assert (e.delay_min, e.low_min, e.high_min) == (0, 0, 40)
    assert e.label == "up to 40 min late"
    assert "incoming_aircraft_unknown" in e.reasons


def test_airline_estimate_used_when_later_than_our_rule():
    e = estimate(FlightSnapshot(DEP, airline_estimated_departure=at(50),
                                incoming=IncomingFlight(eta=at(-60), airborne=True)))
    assert e.delay_min == 50
    assert "airline_reports_delay" in e.reasons


def test_our_rule_wins_when_airline_estimate_is_optimistic():
    # airline still says +5, but the plane can't be ready before +35
    e = estimate(FlightSnapshot(DEP, airline_estimated_departure=at(5),
                                incoming=IncomingFlight(eta=at(-10), airborne=True)))
    assert e.delay_min == 35


def test_incoming_arriving_long_before_is_ignored():
    # plane parked since early morning: its arrival tells us nothing
    e = estimate(FlightSnapshot(DEP, incoming=IncomingFlight(eta=at(-8 * 60), airborne=False)))
    assert e.confidence == Confidence.LOW


def test_cancelled_returns_none():
    assert estimate(FlightSnapshot(DEP, cancelled=True)) is None


def test_params_can_be_overridden_with_measured_values():
    p = DelayParams(version="delay-v1-measured", low_cost_narrow_turnaround_min=30)
    e = estimate(FlightSnapshot(DEP, low_cost=True, incoming=IncomingFlight(eta=at(-10), airborne=True)), p)
    assert e.delay_min == 20  # override still works
    assert e.params_version == "delay-v1-measured"
