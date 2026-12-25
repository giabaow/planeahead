"""Free-text and screenshot handling: the AI part of PlaneAhead.

Flow for every message that isn't a /command:
  1. A pending question ("Reply yes to track it")? Handle the answer in code, no AI.
  2. Ask the model what the user wants (app/ai/understand.py): intent + flight fields.
  3. Check every flight against real data (AeroDataBox) before offering it.
  4. Ask the user to confirm; only then track. The AI never tracks anything by itself.

If the model is unavailable or over the daily limit, the bot says so and commands keep working.
"""

from __future__ import annotations

import logging
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime

from app.ai.gemini import AIUnavailable, Gemini
from app.ai.understand import FlightQuery, read_booking, understand
from app.bot import messages as M
from app.bot import store
from app.predict.delay_v1 import estimate
from app.predict.features import snapshot_from

log = logging.getLogger("planeahead.assistant")

AI_CALLS_PER_CHAT_PER_DAY = 30
MAX_CANDIDATES = 5
YES = {"yes", "y", "ok", "yep", "sure", "track", "ja", "oui", "si", "sí", "da", "có"}
NO = {"no", "n", "nope", "cancel", "nein", "non"}


@dataclass(frozen=True)
class Candidate:
    number: str
    date: str          # YYYY-MM-DD
    line: str          # how it's shown to the user


class Assistant:
    def __init__(self, bot, ai: Gemini | None):
        self.bot, self.ai = bot, ai
        self.pending: dict[int, tuple[list[Candidate], bool]] = {}  # chat -> (candidates, track_all_ok)
        self.usage: dict[tuple[int, date], int] = defaultdict(int)

    # ---------- entry points ----------

    async def on_text(self, chat_id: int, text: str, today: date) -> None:
        if chat_id in self.pending and await self._answer_pending(chat_id, text, today):
            return
        if not self._ai_allowed(chat_id, today):
            await self.bot.tg.send(chat_id, M.AI_LIMIT)
            return
        await self._typing(chat_id)
        try:
            u = await understand(self.ai, text, today)
        except AIUnavailable as e:
            log.warning("AI unavailable: %s", e)
            await self.bot.tg.send(chat_id, M.AI_DOWN)
            return
        await self._act(chat_id, u.intent, u.flights, today)

    async def on_photo(self, chat_id: int, image: bytes, mime: str, today: date) -> None:
        if not self._ai_allowed(chat_id, today):
            await self.bot.tg.send(chat_id, M.AI_LIMIT)
            return
        await self._typing(chat_id)
        try:
            flights = await read_booking(self.ai, image, mime, today)
        except AIUnavailable as e:
            log.warning("AI unavailable: %s", e)
            await self.bot.tg.send(chat_id, M.AI_DOWN)
            return
        if not flights:
            await self.bot.tg.send(chat_id, M.NOTHING_IN_IMAGE)
            return
        await self._offer(chat_id, flights, today, booking=True, note=M.IMAGE_PRIVACY)

    # ---------- intents ----------

    async def _act(self, chat_id: int, intent: str, flights: list[FlightQuery], today: date) -> None:
        numbered = [q for q in flights if q.has_number]
        if intent == "help":
            await self.bot.tg.send(chat_id, M.HELP)
        elif intent == "rights":
            number = numbered[0].flight_number if numbered else self._latest_tracked(chat_id)
            await self.bot.rights(chat_id, [number] if number else [])
        elif intent == "stop":
            if numbered:
                await self.bot.stop(chat_id, [numbered[0].flight_number])
            else:
                await self.bot.tg.send(chat_id, M.NEED_FLIGHT)
        elif intent == "status":
            await self._status(chat_id, flights, today)
        elif intent in ("track", "booking"):
            if flights:
                await self._offer(chat_id, flights, today, booking=intent == "booking")
            else:
                await self.bot.tg.send(chat_id, M.NEED_FLIGHT)
        else:
            await self.bot.tg.send(chat_id, M.AI_EXAMPLES)

    async def _status(self, chat_id: int, flights: list[FlightQuery], today: date) -> None:
        targets = [(q.flight_number, (q.date or today).isoformat()) for q in flights if q.has_number]
        if not targets and not flights:
            with store.session() as s:
                targets = [(f.flight_number, f.flight_date) for f in store.active_for_chat(s, chat_id)]
        if not targets:
            # "Will my Ryanair to Barcelona be late?" with no number: find it first.
            if flights:
                await self._offer(chat_id, flights, today, booking=False)
            else:
                await self.bot.tg.send(chat_id, M.NEED_FLIGHT)
            return
        for number, day in targets[:3]:
            info = await self.bot.adb.get_flight(number, day)
            if info is None:
                await self.bot.tg.send(chat_id, M.NOT_FOUND.format(number=number, date=day))
                continue
            e = estimate(snapshot_from(info))
            await self.bot.tg.send(chat_id, M.status_now(info, e))

    # ---------- finding and confirming flights ----------

    async def _offer(self, chat_id: int, flights: list[FlightQuery], today: date, booking: bool,
                     note: str | None = None) -> None:
        candidates: list[Candidate] = []
        for q in flights:
            if q.has_number:
                day = (q.date or today).isoformat()
                info = await self.bot.adb.get_flight(q.flight_number, day, with_incoming=False)
                if info:  # checked against real data
                    when = _when(date.fromisoformat(info.date), info.sched_dep_local, today)
                    candidates.append(Candidate(q.flight_number, info.date,
                                                M.candidate_line(0, q.flight_number, M.route(info), when)))
            elif q.origin_iata:
                day = (q.date or today).isoformat()
                found = await self.bot.adb.search_departures(
                    q.origin_iata, day, q.time_of_day, q.airline_iata, q.destination_iata)
                upcoming = [d for d in found if d.sched_local > self._now()]  # not already gone
                for d in upcoming[:MAX_CANDIDATES]:
                    when = _when(q.date or today, d.sched_local, today)
                    candidates.append(Candidate(d.number, day, M.candidate_line(
                        0, d.number, f"{q.origin_iata} → {d.destination_iata or '?'}", when)))
            elif len(flights) == 1:
                await self.bot.tg.send(chat_id, M.NEED_ORIGIN)
                return
        candidates = candidates[:MAX_CANDIDATES]
        if not candidates:
            await self.bot.tg.send(chat_id, M.NO_MATCH)
            return
        lines = [c.line.replace("0. ", f"{i}. ", 1) for i, c in enumerate(candidates, 1)]
        text = (M.confirm_one(lines[0][3:]) if len(candidates) == 1
                else M.confirm_many(lines, booking))
        self.pending[chat_id] = (candidates, booking or len(candidates) == 1)
        await self.bot.tg.send(chat_id, text + (f"\n\n{note}" if note else ""))

    async def _answer_pending(self, chat_id: int, text: str, today: date) -> bool:
        """Handle 'yes' / 'no' / a number, also with more text after it ("yes, will it be late?"
        or the copied line "1. LH186 ..."). Returns False if the text isn't an answer."""
        candidates, all_ok = self.pending[chat_id]
        m = re.match(r"^\s*(\d+)\b[.)]?\s*(.*)$", text, re.S)
        word, rest = (re.match(r"^\s*([^\W\d_]+)[\s,.!]*(.*)$", text, re.S) or re.match("()(.*)", text, re.S)).groups()
        word = word.lower()
        if m is None and word in NO:
            del self.pending[chat_id]
            await self.bot.tg.send(chat_id, M.CANCELLED_PENDING)
            return True
        if m is not None:
            n = int(m.group(1))
            if not 1 <= n <= len(candidates):
                await self.bot.tg.send(chat_id, M.PICK_AGAIN)
                return True
            chosen = [candidates[n - 1]]
            # the copied line ("1. LH186 FRA → BER ...") isn't a follow-up question
            rest = "" if candidates[n - 1].number in m.group(2).replace(" ", "") else m.group(2)
        elif word in YES:
            if not all_ok:
                await self.bot.tg.send(chat_id, M.PICK_AGAIN)
                return True
            chosen = candidates
        else:
            del self.pending[chat_id]  # they moved on: treat it as a new message
            return False
        del self.pending[chat_id]
        for c in chosen:
            await self.bot.track(chat_id, [c.number, c.date])
        if len(rest.split()) >= 2:  # "yes, will it be late?": answer the rest too
            await self.on_text(chat_id, rest, today)
        return True

    async def _typing(self, chat_id: int) -> None:
        typing = getattr(self.bot.tg, "typing", None)
        if typing is not None:
            await typing(chat_id)

    def _latest_tracked(self, chat_id: int) -> str | None:
        with store.session() as s:
            mine = store.active_for_chat(s, chat_id)
        return max(mine, key=lambda f: f.created_at).flight_number if mine else None

    @staticmethod
    def _now() -> datetime:
        return datetime.now(UTC)

    def _ai_allowed(self, chat_id: int, today: date) -> bool:
        self.usage[(chat_id, today)] += 1
        return self.usage[(chat_id, today)] <= AI_CALLS_PER_CHAT_PER_DAY


def _when(day: date, t: datetime, today: date) -> str:
    """'today 15:45', 'tomorrow 07:10' or 'Mon 29 Dec 07:10'."""
    label = {0: "today", 1: "tomorrow"}.get((day - today).days, f"{day:%a %d %b}")
    return f"{label} {t:%H:%M}"
