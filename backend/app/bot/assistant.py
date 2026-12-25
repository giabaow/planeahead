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
from collections import defaultdict
from dataclasses import dataclass
from datetime import date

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
        if chat_id in self.pending and await self._answer_pending(chat_id, text):
            return
        if not self._ai_allowed(chat_id, today):
            await self.bot.tg.send(chat_id, M.AI_LIMIT)
            return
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
            await self.bot.rights(chat_id, [numbered[0].flight_number] if numbered else [])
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
                    when = f"{info.date} {info.sched_dep_local:%H:%M}"
                    candidates.append(Candidate(q.flight_number, info.date,
                                                M.candidate_line(0, q.flight_number, M.route(info), when)))
            elif q.origin_iata:
                day = (q.date or today).isoformat()
                for d in (await self.bot.adb.search_departures(
                        q.origin_iata, day, q.time_of_day, q.airline_iata, q.destination_iata))[:MAX_CANDIDATES]:
                    when = f"{day} {d.sched_local:%H:%M}"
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

    async def _answer_pending(self, chat_id: int, text: str) -> bool:
        """Handle 'yes' / 'no' / a number. Returns False if the text isn't an answer."""
        candidates, all_ok = self.pending[chat_id]
        answer = text.strip().lower().rstrip("!.")
        if answer in NO:
            del self.pending[chat_id]
            await self.bot.tg.send(chat_id, M.CANCELLED_PENDING)
            return True
        if answer in YES and all_ok:
            chosen = candidates
        elif answer.isdigit() and 1 <= int(answer) <= len(candidates):
            chosen = [candidates[int(answer) - 1]]
        elif answer in YES or answer.isdigit():
            await self.bot.tg.send(chat_id, M.PICK_AGAIN)
            return True
        else:
            del self.pending[chat_id]  # they moved on: treat it as a new message
            return False
        del self.pending[chat_id]
        for c in chosen:
            await self.bot.track(chat_id, [c.number, c.date])
        return True

    def _ai_allowed(self, chat_id: int, today: date) -> bool:
        self.usage[(chat_id, today)] += 1
        return self.usage[(chat_id, today)] <= AI_CALLS_PER_CHAT_PER_DAY
