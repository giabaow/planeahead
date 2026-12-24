"""V1 delay estimate: a plain, explainable rule (decision D4, Phase 0 item 2).

Idea: a flight can't leave before its plane has arrived and been turned around.

    ready_at        = incoming aircraft ETA at our origin + minimum turnaround
    predicted_dep   = max(scheduled departure, ready_at, airline's own estimate)
    predicted_delay = predicted_dep - scheduled departure

The result is a range (low / central / high) with a confidence level, never a
single promise (D15). Code computes the numbers; the AI only explains them.

All numbers live in DelayParams (decided in Phase 0, doc section 8, item 2).
The Phase 0 backtest showed this rule catches delays caused by a late incoming
plane but misses most others (ATC, de-icing, boarding), so it is shown as an
"incoming plane" warning, never as an on-time promise.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum


class Confidence(str, Enum):
    HIGH = "high"      # incoming plane is airborne: its ETA is reliable
    MEDIUM = "medium"  # incoming plane is known but hasn't taken off yet
    LOW = "low"        # incoming plane unknown: airline status only


class AircraftSize(str, Enum):
    REGIONAL = "regional"  # e.g. Embraer 190/195, ATR, CRJ
    NARROW = "narrow"      # e.g. A320 family, 737
    WIDE = "wide"          # e.g. A330, 787, 777


@dataclass(frozen=True)
class DelayParams:
    version: str = "delay-v1-2026-12-24"
    # Minimum turnaround (minutes) by aircraft size. Chosen 24 Dec 2026 from a backtest on
    # 34 real flights (scripts/backtest_delay_v1.py); re-check after a normal week of data.
    min_turnaround_min: dict[AircraftSize, int] = field(default_factory=lambda: {
        AircraftSize.REGIONAL: 40,
        AircraftSize.NARROW: 45,
        AircraftSize.WIDE: 75,
    })
    # Low-cost airlines plan tighter turnarounds.
    low_cost_narrow_turnaround_min: int = 35
    # Range half-width (minutes) around the central estimate, by confidence.
    range_half_width_min: dict[Confidence, int] = field(default_factory=lambda: {
        Confidence.HIGH: 10,
        Confidence.MEDIUM: 20,
        Confidence.LOW: 40,
    })
    # Incoming plane's ETA counts as reliable once airborne; before that it's MEDIUM.
    # If the incoming plane is scheduled to arrive more than this long before our
    # departure, its delay is unlikely to matter and we fall back to LOW.
    incoming_relevance_window_min: int = 6 * 60


@dataclass(frozen=True)
class IncomingFlight:
    """The flight that brings our aircraft to our departure airport."""
    eta: datetime          # latest expected arrival at our origin (UTC)
    airborne: bool         # True once it has taken off


@dataclass(frozen=True)
class FlightSnapshot:
    scheduled_departure: datetime                  # UTC
    aircraft_size: AircraftSize = AircraftSize.NARROW
    low_cost: bool = False
    incoming: IncomingFlight | None = None
    airline_estimated_departure: datetime | None = None  # the airline's own "revised" time, if any
    cancelled: bool = False


@dataclass(frozen=True)
class DelayEstimate:
    delay_min: int         # central estimate, minutes (0 = on time)
    low_min: int           # lower end of the range, never below 0
    high_min: int          # upper end of the range
    confidence: Confidence
    reasons: list[str]     # machine-readable codes, turned into sentences by the explainer
    params_version: str

    @property
    def label(self) -> str:
        """Short human label, e.g. 'on time', 'about 20-40 min late'."""
        if self.high_min == 0:
            return "on time"
        if self.low_min == 0:
            return f"up to {self.high_min} min late"
        return f"about {self.low_min}-{self.high_min} min late"


def turnaround_minutes(snap: FlightSnapshot, p: DelayParams) -> int:
    if snap.low_cost and snap.aircraft_size == AircraftSize.NARROW:
        return p.low_cost_narrow_turnaround_min
    return p.min_turnaround_min[snap.aircraft_size]


def _minutes(delta: timedelta) -> int:
    return max(0, round(delta.total_seconds() / 60))


def estimate(snap: FlightSnapshot, p: DelayParams = DelayParams()) -> DelayEstimate | None:
    """Return a delay estimate, or None when there is nothing to estimate (cancelled)."""
    if snap.cancelled:
        return None

    reasons: list[str] = []
    candidates = [snap.scheduled_departure]

    inc = snap.incoming
    relevant = inc is not None and (
        snap.scheduled_departure - inc.eta <= timedelta(minutes=p.incoming_relevance_window_min)
    )
    if relevant:
        assert inc is not None
        ready_at = inc.eta + timedelta(minutes=turnaround_minutes(snap, p))
        candidates.append(ready_at)
        if ready_at > snap.scheduled_departure:
            reasons.append("late_incoming_aircraft")
        confidence = Confidence.HIGH if inc.airborne else Confidence.MEDIUM
    else:
        confidence = Confidence.LOW
        reasons.append("incoming_aircraft_unknown")

    if snap.airline_estimated_departure is not None:
        candidates.append(snap.airline_estimated_departure)
        if snap.airline_estimated_departure > snap.scheduled_departure:
            reasons.append("airline_reports_delay")

    central = _minutes(max(candidates) - snap.scheduled_departure)
    half = p.range_half_width_min[confidence]

    # A plane that is already late can't make up much time on the ground, and a
    # flight with no warning signs is most likely on time: keep the low end at 0
    # unless we have a positive reason to expect a delay.
    low = max(0, central - half) if central > 0 else 0
    high = central + half if (central > 0 or confidence == Confidence.LOW) else central
    if central == 0 and confidence != Confidence.LOW:
        reasons.append("on_track")

    return DelayEstimate(delay_min=central, low_min=low, high_min=high,
                         confidence=confidence, reasons=reasons, params_version=p.version)
