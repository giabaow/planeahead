"""PlaneAhead Telegram bot: /track a flight, get warned when the incoming plane is late.

Run from backend/:
    uv run python -m app.bot.main

Two loops run side by side:
  - commands: long-polls Telegram for messages and answers them
  - checker:  every minute, checks the tracked flights that are due (see tracker.py)
"""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx

from app.ai.gemini import Gemini
from app.bot import messages as M
from app.bot.assistant import Assistant
from app.bot import store, tracker
from app.bot.telegram import Telegram
from app.core.config import settings
from app.predict.delay_v1 import estimate
from app.predict.features import snapshot_from
from app.services.aerodatabox import AeroDataBox, AeroDataBoxError, FlightInfo, normalize_flight_number

log = logging.getLogger("planeahead.bot")

MAX_FLIGHTS_PER_CHAT = 5
# Users are in Europe first: 'today' means today in Central European time, not UTC.
USER_TZ = ZoneInfo("Europe/Berlin")
MAX_ACTIVE_FLIGHTS = 30  # test scope (doc section 8, item 7)
LOOKUPS_PER_CHAT_PER_DAY = 40  # protects the AeroDataBox quota from one chat
FLIGHT_RE = re.compile(r"^[A-Z0-9]{2}\d{1,4}[A-Z]?$")


def safe_error(e: Exception) -> str:
    """Describe an error without its URL: Telegram URLs contain the bot token."""
    if isinstance(e, httpx.HTTPStatusError):
        return f"HTTP {e.response.status_code}"
    if isinstance(e, httpx.HTTPError):
        return type(e).__name__
    first = (str(e).splitlines() or [""])[0][:200]
    return f"{type(e).__name__}: {first}" if "api.telegram.org" not in first else type(e).__name__


def local_today(now: datetime | None = None) -> date:
    return (now or datetime.now(UTC)).astimezone(USER_TZ).date()


def parse_date(raw: str | None, today: date) -> date | None:
    if raw is None or raw.lower() == "today":
        return today
    if raw.lower() == "tomorrow":
        return today + timedelta(days=1)
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def parse_track(args: list[str], today: date) -> tuple[str, date] | str:
    """Return (flight, date) or an error message."""
    if not args or len(args) > 2:
        return M.USAGE_TRACK
    number = normalize_flight_number(args[0])
    d = parse_date(args[1] if len(args) == 2 else None, today)
    if not FLIGHT_RE.match(number) or d is None:
        return M.USAGE_TRACK
    if d < today - timedelta(days=1):
        return M.IN_PAST
    if d > today + timedelta(days=30):
        return M.TOO_FAR
    return number, d


class Bot:
    def __init__(self, tg: Telegram, adb: AeroDataBox, ai: Gemini | None = None):
        self.tg, self.adb = tg, adb
        self.assistant = Assistant(self, ai) if ai else None
        self.lookups: dict[tuple[int, date], int] = {}

    async def _lookup_allowed(self, chat_id: int) -> bool:
        key = (chat_id, local_today())
        self.lookups[key] = self.lookups.get(key, 0) + 1
        if self.lookups[key] > LOOKUPS_PER_CHAT_PER_DAY:
            await self.tg.send(chat_id, M.TOO_MANY)
            return False
        return True

    # ---------- commands ----------

    async def handle(self, msg: dict) -> None:
        chat_id = msg["chat"]["id"]
        text = (msg.get("text") or msg.get("caption") or "").strip()
        image = self._image_of(msg)
        if image and self.assistant:
            try:
                data = await self.tg.download_file(image[0])
            except Exception as e:
                log.warning("could not download image: %s", safe_error(e))
                await self.tg.send(chat_id, M.NOTHING_IN_IMAGE)
                return
            await self.assistant.on_photo(chat_id, data, image[1], local_today())
            return
        if not text.startswith("/"):
            if self.assistant and text:
                await self.assistant.on_text(chat_id, text, local_today())
            else:
                await self.tg.send(chat_id, M.WELCOME)
            return
        cmd, *args = text.split()
        cmd = cmd.split("@")[0].lower()  # "/track@PlaneAheadBot" in groups
        if cmd in ("/start", "/help") and not args:
            await self.tg.send(chat_id, M.WELCOME if cmd == "/start" else M.HELP)
        elif cmd == "/rights":
            await self.rights(chat_id, args)
        elif cmd == "/demo":
            await self.demo(chat_id)
        elif cmd == "/track":
            await self.track(chat_id, args)
        elif cmd == "/myflights":
            await self.my_flights(chat_id)
        elif cmd == "/stop":
            await self.stop(chat_id, args)
        else:
            await self.tg.send(chat_id, M.WELCOME)

    @staticmethod
    def _image_of(msg: dict) -> tuple[str, str] | None:
        """(file_id, mime) of a photo or image document in the message, if any."""
        if msg.get("photo"):
            return msg["photo"][-1]["file_id"], "image/jpeg"  # last = largest size
        doc = msg.get("document") or {}
        if str(doc.get("mime_type", "")).startswith("image/"):
            return doc["file_id"], doc["mime_type"]
        return None

    async def track(self, chat_id: int, args: list[str]) -> None:
        parsed = parse_track(args, local_today())
        if isinstance(parsed, str):
            await self.tg.send(chat_id, parsed)
            return
        number, d = parsed
        with store.session() as s:
            mine = store.active_for_chat(s, chat_id)
            if any(f.flight_number == number and f.flight_date == d.isoformat() for f in mine):
                await self.tg.send(chat_id, M.ALREADY.format(number=number, date=d))
                return
            if len(mine) >= MAX_FLIGHTS_PER_CHAT or len(store.all_active(s)) >= MAX_ACTIVE_FLIGHTS:
                await self.tg.send(chat_id, M.LIMIT.format(n=MAX_FLIGHTS_PER_CHAT))
                return
        if not await self._lookup_allowed(chat_id):
            return
        try:
            info = await self.adb.get_flight(number, d.isoformat(), with_incoming=False)
        except (AeroDataBoxError, Exception) as e:  # network errors too
            log.warning("lookup failed for %s %s: %s", number, d, safe_error(e))
            await self.tg.send(chat_id, M.SERVICE_DOWN)
            return
        if info is None:
            await self.tg.send(chat_id, M.NOT_FOUND.format(number=number, date=d))
            return
        with store.session() as s:
            s.add(store.TrackedFlight(
                chat_id=chat_id, flight_number=number, flight_date=info.date,
                route=M.route(info), sched_dep_utc=info.sched_dep,
                sched_dep_local=info.sched_dep_local.strftime("%H:%M"),
            ))
            s.commit()
        await self.tg.send(chat_id, M.tracking_started(info))

    async def rights(self, chat_id: int, args: list[str]) -> None:
        if not args:
            await self.tg.send(chat_id, M.RIGHTS)
            return
        number = normalize_flight_number(args[0])
        if not FLIGHT_RE.match(number):
            await self.tg.send(chat_id, "Send it like this: /rights LH192")
            return
        if not await self._lookup_allowed(chat_id):
            return
        with store.session() as s:
            mine = [f for f in store.active_for_chat(s, chat_id) if f.flight_number == number]
        d = mine[0].flight_date if mine else local_today().isoformat()
        try:
            info = await self.adb.get_flight(number, d, with_incoming=False)
        except Exception as e:
            log.warning("rights lookup failed for %s: %s", number, safe_error(e))
            await self.tg.send(chat_id, M.SERVICE_DOWN)
            return
        await self.tg.send(chat_id, M.flight_rights(info) if info else M.RIGHTS)

    async def demo(self, chat_id: int, pause_s: float = 2.0) -> None:
        from app.bot.demo import U27174
        e = estimate(snapshot_from(U27174))
        await self.tg.send(chat_id, M.DEMO_INTRO)
        await asyncio.sleep(pause_s)
        await self.tg.send(chat_id, M.tracking_started(U27174))
        await asyncio.sleep(pause_s)
        await self.tg.send(chat_id, M.delay_alert(U27174, e))
        await asyncio.sleep(pause_s)
        await self.tg.send(chat_id, M.demo_outcome(e.delay_min))
        await self.tg.send(chat_id, M.flight_rights(U27174))

    async def my_flights(self, chat_id: int) -> None:
        with store.session() as s:
            mine = store.active_for_chat(s, chat_id)
        if not mine:
            await self.tg.send(chat_id, M.NO_FLIGHTS)
            return
        lines = []
        for f in mine:
            status = ""
            if f.notified_cancelled:
                status = " - cancelled"
            elif (f.last_delay_min or 0) >= tracker.ALERT_THRESHOLD_MIN:
                status = f" - probably ~{f.last_delay_min} min late"
            elif f.last_checked_at:
                status = " - no delay signs so far"
            lines.append(f"{f.flight_number} {f.route}, {f.flight_date} {f.sched_dep_local}{status}")
        await self.tg.send(chat_id, M.flight_list(lines))

    async def stop(self, chat_id: int, args: list[str]) -> None:
        if not args:
            await self.tg.send(chat_id, "Send it like this: /stop LH192")
            return
        number = normalize_flight_number(args[0])
        with store.session() as s:
            mine = [f for f in store.active_for_chat(s, chat_id) if f.flight_number == number]
            if not mine:
                await self.tg.send(chat_id, M.NOT_TRACKING.format(number=number))
                return
            for f in mine:
                f.active = False
                s.add(f)
            s.commit()
        await self.tg.send(chat_id, M.STOPPED.format(number=number, date=mine[0].flight_date))

    # ---------- checker ----------

    async def check_due(self, now: datetime | None = None) -> None:
        now = now or datetime.now(UTC)
        with store.session() as s:
            flights = store.all_active(s)
        for f in flights:
            sched = store.as_utc(f.sched_dep_utc)
            last = store.as_utc(f.last_checked_at) if f.last_checked_at else None
            if tracker.should_stop(now, sched, False, f.last_delay_min):
                self._save(f, active=False)
                continue
            if not tracker.is_due(now, sched, last, f.last_delay_min):
                continue
            try:
                info = await self.adb.get_flight(f.flight_number, f.flight_date)
                if info is None:
                    self._save(f, last_checked_at=now)
                    continue
                await self._process(f, info, now)
            except Exception as e:
                # One bad flight (API error, blocked user...) must not stop the others.
                log.warning("check failed for %s %s: %s", f.flight_number, f.flight_date, safe_error(e))
                self._save(f, last_checked_at=now)

    async def _process(self, f: store.TrackedFlight, info: FlightInfo, now: datetime) -> None:
        e = estimate(snapshot_from(info))
        decision = tracker.decide(e, info.cancelled, f.notified_delay_min, f.notified_cancelled)
        if info.departed:
            # Already gone: a "will probably leave late" message now would be wrong.
            decision = tracker.Decision("none")
        updates: dict = {"last_checked_at": now, "last_delay_min": e.delay_min if e else None,
                         "sched_dep_utc": info.sched_dep}
        if info.departed:
            updates["active"] = False
        text, notified = None, {}
        if decision.kind == "cancelled":
            text, notified = M.cancelled(info), {"notified_cancelled": True}
        elif decision.kind in ("delay", "delay_changed"):
            text = M.delay_alert(info, e, changed=decision.kind == "delay_changed")
            notified = {"notified_delay_min": e.delay_min}
        elif decision.kind == "back_on_track":
            text, notified = M.back_on_track(info), {"notified_delay_min": None}
        if text:
            try:
                await self.tg.send(f.chat_id, text)
                updates.update(notified)  # only remember what the user actually received
            except httpx.HTTPStatusError as err:
                log.warning("could not message chat for %s: %s", f.flight_number, safe_error(err))
                if err.response.status_code == 403:  # user blocked the bot: stop tracking for them
                    updates["active"] = False
        self._save(f, **updates)
        log.info("checked %s %s: delay=%s decision=%s calls_total=%s", f.flight_number,
                 f.flight_date, updates["last_delay_min"], decision.kind, self.adb.calls)

    @staticmethod
    def _save(f: store.TrackedFlight, **changes) -> None:
        with store.session() as s:
            row = s.get(store.TrackedFlight, f.id)
            if row is None:
                return
            for k, v in changes.items():
                setattr(row, k, v)
            s.add(row)
            s.commit()

    # ---------- loops ----------

    async def command_loop(self) -> None:
        while True:
            try:
                for u in await self.tg.get_updates():
                    if "message" in u:
                        try:
                            await self.handle(u["message"])
                        except Exception as e:
                            log.warning("failed to handle message: %s", safe_error(e))
                            await self._sorry(u["message"])
            except Exception as e:
                log.warning("telegram polling error: %s", safe_error(e))
                await asyncio.sleep(5)

    async def _sorry(self, msg: dict) -> None:
        try:
            await self.tg.send(msg["chat"]["id"], M.SORRY)
        except Exception:
            pass

    async def check_loop(self, every_s: int = 60) -> None:
        while True:
            try:
                await self.check_due()
            except Exception as e:
                log.warning("checker error: %s", safe_error(e))
            await asyncio.sleep(every_s)


async def run() -> None:
    if not settings.telegram_bot_token or not settings.aerodatabox_api_key:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN and AERODATABOX_API_KEY in backend/.env")
    store.init()
    ai = Gemini(settings.google_api_key, settings.llm_model) if settings.google_api_key else None
    bot = Bot(Telegram(settings.telegram_bot_token),
              AeroDataBox(settings.aerodatabox_api_key, settings.aerodatabox_host), ai)
    log.info("AI assistant: %s", f"on ({settings.llm_model})" if ai else "off (no GOOGLE_API_KEY)")
    log.info("PlaneAhead bot running (database: %s)", store.engine.url.render_as_string(hide_password=True).split("@")[-1].split("?")[0])
    await asyncio.gather(bot.command_loop(), bot.check_loop())


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # its log lines would include the bot token
    asyncio.run(run())
