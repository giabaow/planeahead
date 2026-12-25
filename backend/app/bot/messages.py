"""Everything the bot says. Plain text (no Markdown) so nothing needs escaping.

Wording rule from Phase 0: never promise "on time". The V1 rule only sees the
incoming plane, not ATC, weather or boarding problems.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from app.predict.delay_v1 import Confidence, DelayEstimate
from app.services.aerodatabox import FlightInfo

WELCOME = (
    "Hi! I'm PlaneAhead ✈️\n\n"
    "I watch your flight and the plane that flies in before it, and warn you early "
    "if it looks like you'll leave late.\n\n"
    "Try: /track LH192 2026-12-28\n"
    "(you can also write 'today' or 'tomorrow' instead of the date)\n\n"
    "/myflights - flights you're tracking\n"
    "/stop LH192 - stop tracking a flight\n"
    "/rights - what you're owed for long delays in the EU\n"
    "/help - how it works"
)

HELP = (
    "How PlaneAhead works:\n\n"
    "1. You send /track with your flight number and date.\n"
    "2. From about 4 hours before departure, I check your flight and the plane that "
    "brings your aircraft in.\n"
    "3. If that plane is running late, I tell you how late you'll probably leave, "
    "usually before the airline updates its status.\n"
    "4. I only message you when something changes.\n\n"
    "What I can't see yet: air traffic control slots, weather, de-icing and boarding "
    "problems. So 'no delay signs' is not a promise that you'll leave on time.\n\n"
    "Tip: I work best for flights departing in Europe."
)

RIGHTS = (
    "Your rights under EU Regulation 261/2004 (short version):\n\n"
    "Covered: flights leaving the EU, Iceland, Norway or Switzerland on any airline, and "
    "flights into them on an EU airline.\n\n"
    "If you arrive 3+ hours late (or your flight is cancelled less than 14 days ahead), "
    "you may be owed:\n"
    "• €250 for flights up to 1,500 km\n"
    "• €400 for 1,500–3,500 km (and all longer flights within the EU)\n"
    "• €600 for longer flights\n\n"
    "Not owed if the cause was 'extraordinary', like severe weather or air traffic control "
    "restrictions. Technical problems and the airline's own staff strikes usually do count.\n\n"
    "While you wait (2+ hours depending on distance) the airline must give you meals and "
    "drinks, and a hotel if you're stuck overnight. After 5 hours you can ask for a refund "
    "instead of flying.\n\n"
    "This is general information, not legal advice."
)

USAGE_TRACK = "Send it like this: /track LH192 2026-12-28 (or 'today' / 'tomorrow')."
NOT_FOUND = ("I couldn't find {number} on {date}. Check the flight number (letters + digits, "
             "e.g. FR1234) and the date of departure.")
TOO_FAR = "That's more than 30 days away. Add it again closer to the date."
IN_PAST = "That date is in the past."
ALREADY = "You're already tracking {number} on {date}."
LIMIT = "You can track up to {n} flights at a time while PlaneAhead is in testing."
SORRY = "Sorry, something went wrong on my side. Please try again in a minute."
SERVICE_DOWN = "I can't reach my flight data right now. Please try again in a few minutes."
NOT_TRACKING = "You're not tracking {number}."
STOPPED = "OK, I stopped tracking {number} on {date}."
NO_FLIGHTS = "You're not tracking any flights. Add one with /track LH192 2026-12-28"


def _hm(dt: datetime) -> str:
    return dt.strftime("%H:%M")


def route(info: FlightInfo) -> str:
    return f"{info.origin_iata or '?'} → {info.destination_iata or info.destination_name or '?'}"


def tracking_started(info: FlightInfo) -> str:
    gate = f", gate {info.gate}" if info.gate else ""
    return (
        f"✅ Tracking {info.number} {route(info)} on {info.date}, "
        f"scheduled {_hm(info.sched_dep_local)} local time{gate}.\n\n"
        "I'll start checking about 4 hours before departure and message you only if "
        "something changes."
    )


def _range(e: DelayEstimate) -> str:
    if e.low_min == e.high_min:
        return f"about {e.delay_min} min"
    return f"{e.low_min}–{e.high_min} min"


def _new_time(info: FlightInfo, e: DelayEstimate) -> str:
    return _hm(info.sched_dep_local + timedelta(minutes=e.delay_min))


def _why(info: FlightInfo, e: DelayEstimate) -> str:
    parts = []
    inc = info.incoming
    if "late_incoming_aircraft" in e.reasons and inc:
        lands = _hm(inc.eta.astimezone(info.sched_dep_local.tzinfo))
        src = f" from {inc.from_airport}" if inc.from_airport else ""
        state = "is expected to land" if inc.airborne else "is scheduled to land"
        parts.append(f"The plane coming in{src} ({inc.number}) {state} at {lands}, "
                     "and it needs time on the ground before it can leave again.")
    if "airline_reports_delay" in e.reasons:
        parts.append("The airline also shows a later departure time.")
    if e.confidence == Confidence.MEDIUM:
        parts.append("That plane hasn't taken off yet, so this can still change.")
    return " ".join(parts)


def delay_alert(info: FlightInfo, e: DelayEstimate, changed: bool = False) -> str:
    head = "⚠️ Update" if changed else "⚠️ Heads-up"
    return (
        f"{head}: {info.number} {route(info)} will probably leave {_range(e)} late "
        f"(around {_new_time(info, e)} instead of {_hm(info.sched_dep_local)}).\n\n"
        f"{_why(info, e)}\n\n"
        "Still go to the airport on time: delays can shrink. If you arrive 3+ hours late, "
        "see /rights."
    ).replace("\n\n\n\n", "\n\n")


def back_on_track(info: FlightInfo) -> str:
    return (
        f"👍 Good news: {info.number} {route(info)} no longer shows signs of a delay from the "
        f"incoming plane. Scheduled departure {_hm(info.sched_dep_local)}."
    )


def cancelled(info: FlightInfo) -> str:
    return (
        f"❌ {info.number} {route(info)} on {info.date} is shown as cancelled. Check with the "
        "airline for a new flight.\n\nIf you were told less than 14 days ahead you may be owed "
        "compensation. See /rights."
    )


def flight_list(lines: list[str]) -> str:
    return "Flights you're tracking:\n\n" + "\n".join(f"• {line}" for line in lines)
