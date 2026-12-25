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
    "Just tell me about your flight, for example:\n"
    "\"Will my Ryanair from Berlin to Barcelona tomorrow morning be late?\"\n"
    "or send a screenshot of your booking.\n\n"
    "Or use commands: /track LH192 tomorrow\n"
    "/myflights - flights you're tracking\n"
    "/stop LH192 - stop tracking a flight\n"
    "/rights LH192 - what you could be owed for a long delay\n"
    "/demo - see a real delay alert\n"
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
    "Tip: I work best for flights departing in Europe.\n\n"
    "Privacy: free-text messages and booking screenshots are read by Google Gemini only to find "
    "flight details. I don't store them, and names, booking references and prices are ignored. "
    "Commands like /track don't use AI."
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
TOO_MANY = "That's a lot of lookups today. Please try again tomorrow."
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
        "Still go to the airport on time: delays can shrink."
        + (f"\n\n{rights_hint(info, e)}" if rights_hint(info, e) else "")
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


# ---------- rights for one flight (EU261 calculator) ----------

def _intra_eu(info: FlightInfo) -> bool:
    from app.rights.eu261 import COVERED
    return (info.origin_country or "").upper() in COVERED and (info.destination_country or "").upper() in COVERED


def flight_rights(info: FlightInfo) -> str:
    """What this specific flight could be owed if it arrives 3+ hours late."""
    from app.rights.eu261 import EU_CARRIERS, Situation, care_threshold_min, evaluate
    if info.distance_km is None or not info.origin_country:
        return RIGHTS
    r = evaluate(Situation(
        distance_km=info.distance_km,
        departure_country=info.origin_country,
        arrival_country=info.destination_country,
        operating_carrier_eu=(info.airline_iata or info.number[:2]) in EU_CARRIERS,
        scheduled_departure=info.sched_dep.date(),
        arrival_delay_min=240,  # "a long delay": full amount
    ))
    head = f"Your rights for {info.number} {route(info)} ({info.distance_km:,.0f} km):\n\n"
    if r.error:
        return head + "This flight falls under the new EU rules from 23 Oct 2027, which I don't cover yet."
    if not r.covered:
        return head + ("EU261 doesn't cover this flight: it doesn't leave the EU, and it isn't an EU "
                       "airline flying into the EU. Local rules may apply.")
    amount = f"€{r.compensation_eur} per person"
    if r.compensation_eur == 600:
        amount += " (the airline may pay €300 if you arrive 3-4 hours late)"
    care_h = care_threshold_min(info.distance_km, _intra_eu(info))[0] // 60
    return head + (
        f"• If you arrive 3+ hours late: you may be owed {amount}.\n"
        f"• If departure is delayed {care_h}+ hours: the airline must give you meals and drinks "
        "(and a hotel if you're stuck overnight).\n"
        "• After 5 hours you can ask for a refund instead of flying.\n\n"
        "Not owed for 'extraordinary' causes like severe weather or air traffic control. Technical "
        "problems and the airline's own strikes usually count.\n\n"
        "General information, not legal advice."
    )


def rights_hint(info: FlightInfo, e: DelayEstimate) -> str:
    """A short line for delay alerts, only when the delay gets long."""
    from app.rights.eu261 import EU_CARRIERS, Situation, care_threshold_min, evaluate
    if info.distance_km is None or not info.origin_country:
        return ""
    scope = evaluate(Situation(
        distance_km=info.distance_km, departure_country=info.origin_country,
        arrival_country=info.destination_country,
        operating_carrier_eu=(info.airline_iata or info.number[:2]) in EU_CARRIERS,
        scheduled_departure=info.sched_dep.date()))
    if not scope.covered or scope.error:  # not an EU261 flight (or under the 2027 rules)
        return ""
    if e.delay_min >= 180:
        return f"This could mean compensation if you arrive 3+ hours late: see /rights {info.number}"
    if e.delay_min >= care_threshold_min(info.distance_km, _intra_eu(info))[0]:
        return f"At this delay the airline must offer meals and drinks. See /rights {info.number}"
    return ""


# ---------- demo ----------

DEMO_INTRO = (
    "🎬 Demo: replaying a real case recorded on 24 Dec 2026, 30 minutes before departure.\n"
    "Everything below is the bot's real output for that moment."
)


def demo_outcome(predicted: int) -> str:
    return (
        "📊 What actually happened: U27174 took off at 15:46, so it left the gate roughly 26 minutes late. "
        f"PlaneAhead had predicted {predicted} minutes, from the incoming plane alone.\n\n"
        "It still landed in Barcelona on time (17:35, schedule 17:45), so no compensation was due. "
        "Try /rights after tracking a flight, or /track your own flight."
    )


# ---------- AI conversation ----------

AI_EXAMPLES = (
    "You can just write to me, for example:\n"
    "• \"Will my Ryanair from Berlin to Barcelona tomorrow morning be late?\"\n"
    "• \"Track LH192 on Monday\"\n"
    "• or send a screenshot of your booking."
)
AI_DOWN = "I can't read free text right now. Commands still work: /track LH192 tomorrow"
AI_LIMIT = "That's a lot of questions today. Commands still work: /track LH192 tomorrow"
NEED_ORIGIN = "Which airport are you flying from? For example: \"Ryanair from Berlin to Barcelona tomorrow morning\"."
NEED_FLIGHT = "Which flight? Tell me the flight number, or the airline, route and day."
NO_MATCH = "I couldn't find a flight matching that. Try the flight number, e.g. /track FR1234 tomorrow"
NOTHING_IN_IMAGE = "I couldn't find a flight in that picture. Try a clearer screenshot of the booking, or type the flight number."
IMAGE_PRIVACY = ("(I read the picture only to find the flight details. It isn't stored, and names, booking "
                 "references and prices are ignored.)")
PICK_AGAIN = "Reply with one of the numbers above, or 'no'."
CANCELLED_PENDING = "OK, I won't track it."


def candidate_line(i: int, number: str, route_text: str, when: str) -> str:
    return f"{i}. {number} {route_text}, {when}"


def confirm_one(line: str) -> str:
    return f"Did you mean {line}?\n\nReply yes to track it."


def confirm_many(lines: list[str], booking: bool) -> str:
    head = "I found these flights in your booking:" if booking else "I found several flights:"
    tail = ("Reply yes to track all of them, or a number to track one."
            if booking else "Reply with the number to track one.")
    return head + "\n\n" + "\n".join(lines) + "\n\n" + tail


def status_now(info: FlightInfo, e: DelayEstimate | None) -> str:
    if info.cancelled:
        return cancelled(info)
    if info.departed:
        return f"{info.number} {route(info)} has already left."
    if e is not None and e.delay_min >= 15:
        return delay_alert(info, e)
    inc = info.incoming
    if inc is None:
        return (f"{info.number} {route(info)}, scheduled {_hm(info.sched_dep_local)}: I can't see the "
                "incoming plane yet (it usually shows up a few hours before departure), so no delay signs "
                "for now.")
    lands = _hm(inc.eta.astimezone(info.sched_dep_local.tzinfo))
    src = f" from {inc.from_airport}" if inc.from_airport else ""
    return (f"No delay signs for {info.number} {route(info)} right now. The plane coming in{src} "
            f"({inc.number}) lands at {lands}, in time for your {_hm(info.sched_dep_local)} departure.\n\n"
            "I can't see air traffic control or boarding problems, so this isn't a promise.")
