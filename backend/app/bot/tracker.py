"""When to check a tracked flight, and when to tell the user something.

Pure functions, so the rules are easy to test and to tune.

Check schedule (keeps AeroDataBox use to roughly 6 checks x 2 calls per flight):
  - more than 4 h before departure: don't check (registrations usually appear late)
  - 4 h to 1 h before: every 45 min
  - last hour: every 15 min
  - stop 30 min after scheduled departure if nothing is wrong, or 3 h after if delayed
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.predict.delay_v1 import Confidence, DelayEstimate

ALERT_THRESHOLD_MIN = 15   # warn when the estimate reaches this
CHANGE_THRESHOLD_MIN = 15  # re-warn when the estimate moves this much


def check_interval(minutes_to_departure: float) -> timedelta | None:
    """How often to check now; None = not yet (too early)."""
    if minutes_to_departure > 4 * 60:
        return None
    if minutes_to_departure > 60:
        return timedelta(minutes=45)
    return timedelta(minutes=15)


def is_due(now: datetime, sched_dep: datetime, last_checked: datetime | None,
           last_delay: int | None) -> bool:
    # The window opens 4 h before the SCHEDULED time, even after a big delay estimate:
    # the delay can disappear (e.g. aircraft swap) and the user must hear about it.
    if check_interval((sched_dep - now).total_seconds() / 60) is None:
        return False
    expected_dep = sched_dep + timedelta(minutes=last_delay or 0)
    interval = check_interval((expected_dep - now).total_seconds() / 60) or timedelta(minutes=45)
    return last_checked is None or now - last_checked >= interval


def should_stop(now: datetime, sched_dep: datetime, departed: bool, last_delay: int | None) -> bool:
    if departed:
        return True
    grace = timedelta(hours=3) if (last_delay or 0) >= ALERT_THRESHOLD_MIN else timedelta(minutes=30)
    return now > sched_dep + timedelta(minutes=last_delay or 0) + grace


@dataclass(frozen=True)
class Decision:
    kind: str  # "none" | "delay" | "delay_changed" | "back_on_track" | "cancelled"


def decide(estimate: DelayEstimate | None, cancelled: bool,
           notified_delay: int | None, notified_cancelled: bool) -> Decision:
    if cancelled:
        return Decision("none" if notified_cancelled else "cancelled")
    if estimate is None:
        return Decision("none")
    d = estimate.delay_min
    if notified_delay is None:
        return Decision("delay" if d >= ALERT_THRESHOLD_MIN else "none")
    if d < ALERT_THRESHOLD_MIN:
        # Only if we can see the incoming plane: missing data is not good news.
        return Decision("none" if estimate.confidence == Confidence.LOW else "back_on_track")
    if abs(d - notified_delay) >= CHANGE_THRESHOLD_MIN:
        return Decision("delay_changed")
    return Decision("none")
