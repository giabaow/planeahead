"""Turn free text or a booking screenshot into checked, structured requests.

Two calls to the model, both with a strict JSON schema:
  - understand(text)       -> what the user wants (track / status / rights / stop / booking / chat)
  - read_booking(image)    -> flights found in a screenshot of a booking

Everything the model returns is validated here: flight numbers must look like flight
numbers, dates must parse and be in range, airport and airline codes must have the
right shape. Anything else is dropped. The bot then checks flights against real data.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from app.ai.gemini import Gemini

FLIGHT_RE = re.compile(r"^[A-Z0-9]{2}\d{1,4}[A-Z]?$")
IATA_AIRPORT_RE = re.compile(r"^[A-Z]{3}$")
IATA_AIRLINE_RE = re.compile(r"^[A-Z0-9]{2}$")
INTENTS = {"track", "status", "rights", "stop", "booking", "help", "other"}
TIMES_OF_DAY = {"morning", "afternoon", "evening", "night", "any"}

_FLIGHT_ITEM = {
    "type": "object",
    "properties": {
        "flight_number": {"type": "string", "description": "IATA flight number like FR1234, no spaces; empty if unknown"},
        "date": {"type": "string", "description": "departure date YYYY-MM-DD; empty if unknown"},
        "airline_iata": {"type": "string", "description": "2-character IATA airline code, e.g. FR for Ryanair; empty if unknown"},
        "origin_iata": {"type": "string", "description": "3-letter IATA code of the departure airport; empty if unknown"},
        "destination_iata": {"type": "string", "description": "3-letter IATA code of the arrival airport; empty if unknown"},
        "time_of_day": {"type": "string", "enum": sorted(TIMES_OF_DAY)},
    },
    "required": ["flight_number", "date", "airline_iata", "origin_iata", "destination_iata", "time_of_day"],
}

UNDERSTAND_SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": sorted(INTENTS)},
        "flights": {"type": "array", "items": _FLIGHT_ITEM},
    },
    "required": ["intent", "flights"],
}

BOOKING_SCHEMA = {
    "type": "object",
    "properties": {"flights": {"type": "array", "items": _FLIGHT_ITEM}},
    "required": ["flights"],
}

UNDERSTAND_PROMPT = """You read messages sent to PlaneAhead, a bot that tracks flights and warns about delays.
Today is {today} (Europe/Berlin). Resolve relative dates like "tomorrow" or "Friday" from today.
Classify the intent:
- track: they want a flight watched, or tell you about a flight they will take
- status: they ask whether their flight will be late / is on time
- rights: they ask what they are owed, compensation, refunds
- stop: they want to stop tracking a flight
- booking: the message is a pasted booking confirmation or e-ticket
- help: they ask how the bot works
- other: anything else
List every flight mentioned. Use IATA codes; convert airline and city names to codes
(Ryanair=FR, easyJet=U2, Lufthansa=LH, Barcelona=BCN, Berlin=BER, ...).
If something is not stated, leave it empty. Never invent a flight number."""

BOOKING_PROMPT = """This is a screenshot of a flight booking, boarding pass or itinerary.
List every flight in it with flight number, departure date, airline and airports (IATA codes).
Today is {today}; the year may be missing on the booking, so pick the next matching date.
If something is not visible, leave it empty. Never invent a flight number.
Ignore names, booking references, prices and seat numbers."""

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE_RE = re.compile(r"\+?\d[\d ()-]{7,}\d")


def redact(text: str) -> str:
    """Remove obvious personal data before text goes to the model."""
    return _PHONE_RE.sub("[phone]", _EMAIL_RE.sub("[email]", text))


@dataclass(frozen=True)
class FlightQuery:
    flight_number: str | None = None
    date: date | None = None
    airline_iata: str | None = None
    origin_iata: str | None = None
    destination_iata: str | None = None
    time_of_day: str = "any"

    @property
    def has_number(self) -> bool:
        return self.flight_number is not None


@dataclass(frozen=True)
class Understood:
    intent: str
    flights: list[FlightQuery] = field(default_factory=list)


def _clean(raw: dict, today: date) -> FlightQuery | None:
    def code(key: str, rx: re.Pattern) -> str | None:
        v = str(raw.get(key) or "").replace(" ", "").upper()
        return v if rx.match(v) else None

    d = None
    try:
        d = date.fromisoformat(str(raw.get("date") or ""))
    except ValueError:
        pass
    if d is not None and not (today - timedelta(days=1) <= d <= today + timedelta(days=330)):
        d = None
    tod = str(raw.get("time_of_day") or "any").lower()
    q = FlightQuery(
        flight_number=code("flight_number", FLIGHT_RE),
        date=d,
        airline_iata=code("airline_iata", IATA_AIRLINE_RE),
        origin_iata=code("origin_iata", IATA_AIRPORT_RE),
        destination_iata=code("destination_iata", IATA_AIRPORT_RE),
        time_of_day=tod if tod in TIMES_OF_DAY else "any",
    )
    empty = not (q.flight_number or q.airline_iata or q.origin_iata or q.destination_iata)
    return None if empty else q


def parse_understood(data: dict, today: date) -> Understood:
    intent = str(data.get("intent") or "other").lower()
    flights = [q for raw in (data.get("flights") or []) if isinstance(raw, dict)
               if (q := _clean(raw, today)) is not None]
    return Understood(intent if intent in INTENTS else "other", flights[:6])


async def understand(ai: Gemini, text: str, today: date) -> Understood:
    data = await ai.extract(UNDERSTAND_PROMPT.format(today=today.isoformat()), UNDERSTAND_SCHEMA,
                            text=redact(text)[:6000])
    return parse_understood(data, today)


async def read_booking(ai: Gemini, image: bytes, mime: str, today: date) -> list[FlightQuery]:
    data = await ai.extract(BOOKING_PROMPT.format(today=today.isoformat()), BOOKING_SCHEMA,
                            image=image, image_mime=mime)
    return parse_understood({"intent": "booking", "flights": data.get("flights")}, today).flights
