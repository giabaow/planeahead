"""PlaneAhead bot: AeroDataBox parsing, check schedule, alert decisions, and an end-to-end
run with fake Telegram + fake AeroDataBox (no network)."""

import asyncio
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import create_engine

from app.bot import main as botmain
from app.bot import store, tracker
from app.predict.delay_v1 import DelayEstimate, Confidence
from app.services.aerodatabox import parse_flight, pick_incoming

DATE = "2026-12-28"


def leg(number, dep_icao, dep_iata, arr_icao, arr_iata, dep_utc, dep_local, arr_utc,
        status="Expected", reg="D-AINF", model="Airbus A320", revised_arr=None):
    a = {"airport": {"icao": arr_icao, "iata": arr_iata, "name": arr_iata},
         "scheduledTime": {"utc": arr_utc, "local": arr_utc}}
    if revised_arr:
        a["revisedTime"] = {"utc": revised_arr, "local": revised_arr}
    return {
        "number": number, "status": status, "airline": {"iata": number[:2]},
        "aircraft": {"reg": reg, "model": model},
        "departure": {"airport": {"icao": dep_icao, "iata": dep_iata},
                      "scheduledTime": {"utc": dep_utc, "local": dep_local}, "gate": "A12"},
        "arrival": a,
    }


OUR = leg("LH 192", "EDDF", "FRA", "EDDB", "BER", "2026-12-28 14:45Z", "2026-12-28 15:45+01:00",
          "2026-12-28 15:55Z")
INCOMING_LATE = leg("LH 191", "EDDB", "BER", "EDDF", "FRA", "2026-12-28 12:30Z", "2026-12-28 13:30+01:00",
                    "2026-12-28 13:40Z", status="EnRoute", revised_arr="2026-12-28 14:25Z")
EARLIER_LEG = leg("LH 100", "EDDM", "MUC", "EDDF", "FRA", "2026-12-28 07:00Z", "2026-12-28 08:00+01:00",
                  "2026-12-28 08:00Z", status="Arrived")


# ---------- parsing ----------

def test_parse_flight_reads_times_route_and_aircraft():
    info = parse_flight([OUR], DATE)
    assert info.number == "LH192"
    assert (info.origin_iata, info.destination_iata, info.gate) == ("FRA", "BER", "A12")
    assert info.sched_dep == datetime(2026, 12, 28, 14, 45, tzinfo=UTC)
    assert info.sched_dep_local.strftime("%H:%M") == "15:45"
    assert info.registration == "D-AINF"


def test_parse_flight_empty_response_is_none():
    assert parse_flight([], DATE) is None


def test_pick_incoming_takes_last_arrival_before_departure():
    info = parse_flight([OUR], DATE)
    inc = pick_incoming([EARLIER_LEG, INCOMING_LATE, OUR], "EDDF", info.sched_dep)
    assert inc.number == "LH191"
    assert inc.from_airport == "BER"
    assert inc.airborne is True
    assert inc.eta == datetime(2026, 12, 28, 14, 25, tzinfo=UTC)  # revised, not scheduled


# ---------- schedule and decisions ----------

DEP = datetime(2026, 12, 28, 14, 45, tzinfo=UTC)


def test_not_checked_more_than_4h_before():
    assert not tracker.is_due(DEP - timedelta(hours=5), DEP, None, None)


def test_checked_every_45_min_then_15_min():
    now = DEP - timedelta(hours=3)
    assert tracker.is_due(now, DEP, None, None)
    assert not tracker.is_due(now, DEP, now - timedelta(minutes=30), None)
    assert tracker.is_due(now, DEP, now - timedelta(minutes=45), None)
    late = DEP - timedelta(minutes=30)
    assert tracker.is_due(late, DEP, late - timedelta(minutes=15), None)


def test_stops_after_departure_window():
    assert tracker.should_stop(DEP + timedelta(minutes=31), DEP, False, 0)
    assert not tracker.should_stop(DEP + timedelta(minutes=31), DEP, False, 40)  # delayed: keep going


def est(delay):
    return DelayEstimate(delay, max(0, delay - 10), delay + 10, Confidence.HIGH, [], "t")


@pytest.mark.parametrize("delay,notified,expected", [
    (5, None, "none"),
    (20, None, "delay"),
    (25, 20, "none"),            # small change: stay quiet
    (40, 20, "delay_changed"),
    (5, 20, "back_on_track"),
])
def test_decide(delay, notified, expected):
    assert tracker.decide(est(delay), False, notified, False).kind == expected


def test_cancelled_is_announced_once():
    assert tracker.decide(None, True, None, False).kind == "cancelled"
    assert tracker.decide(None, True, None, True).kind == "none"


def test_parse_track():
    today = date(2026, 12, 24)
    assert botmain.parse_track(["lh 192"], today) == botmain.parse_track(["LH192", "today"], today)
    assert botmain.parse_track(["FR1234", "tomorrow"], today) == ("FR1234", date(2026, 12, 25))
    assert botmain.parse_track(["FR1234", "2027-03-01"], today) == botmain.M.TOO_FAR
    assert botmain.parse_track(["hello"], today) == botmain.M.USAGE_TRACK
    assert botmain.parse_track([], today) == botmain.M.USAGE_TRACK


# ---------- end to end ----------

class FakeTelegram:
    def __init__(self):
        self.sent: list[tuple[int, str]] = []

    async def send(self, chat_id, text):
        self.sent.append((chat_id, text))


class FakeADB:
    def __init__(self, legs_by_path):
        self.legs_by_path, self.calls = legs_by_path, 0

    async def get_flight(self, number, d, with_incoming=True):
        from app.services.aerodatabox import AeroDataBox
        real = AeroDataBox.__new__(AeroDataBox)
        real.calls = 0

        async def fake_get(path, params=None):
            self.calls += 1
            return self.legs_by_path.get(path, [])
        real._get = fake_get
        return await AeroDataBox.get_flight(real, number, d, with_incoming)


@pytest.fixture
def bot(monkeypatch):
    monkeypatch.setattr(store, "engine", create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool))
    store.init()
    adb = FakeADB({
        f"/flights/number/LH192/{DATE}": [OUR],
        f"/flights/reg/D-AINF/{DATE}": [EARLIER_LEG, INCOMING_LATE, OUR],
    })
    return botmain.Bot(FakeTelegram(), adb)


def msg(text, chat=42):
    return {"chat": {"id": chat}, "text": text}


def test_track_then_warn_once_when_incoming_plane_is_late(bot):
    run = asyncio.run
    run(bot.handle(msg(f"/track LH192 {DATE}")))
    assert "Tracking LH192 FRA → BER" in bot.tg.sent[-1][1]
    assert "15:45" in bot.tg.sent[-1][1]

    # 5 h before: too early, nothing happens
    run(bot.check_due(DEP - timedelta(hours=5)))
    assert len(bot.tg.sent) == 1

    # 2 h before: incoming lands 14:25Z + 45 min turnaround -> ready 15:10Z = 25 min late
    run(bot.check_due(DEP - timedelta(hours=2)))
    alert = bot.tg.sent[-1][1]
    assert alert.startswith("⚠️ Heads-up: LH192 FRA → BER will probably leave 15–35 min late")
    assert "around 16:10 instead of 15:45" in alert
    assert "LH191" in alert and "from BER" in alert and "15:25" in alert

    # next check, same situation: no repeat message
    run(bot.check_due(DEP - timedelta(hours=1)))
    assert len(bot.tg.sent) == 2

    run(bot.handle(msg("/myflights")))
    assert "probably ~25 min late" in bot.tg.sent[-1][1]


def test_unknown_flight_and_stop(bot):
    asyncio.run(bot.handle(msg(f"/track XX999 {DATE}")))
    assert "couldn't find XX999" in bot.tg.sent[-1][1]
    asyncio.run(bot.handle(msg(f"/track LH192 {DATE}")))
    asyncio.run(bot.handle(msg("/stop LH192")))
    assert "stopped tracking LH192" in bot.tg.sent[-1][1]
    asyncio.run(bot.handle(msg("/myflights")))
    assert "not tracking any flights" in bot.tg.sent[-1][1]


def test_flights_are_private_per_chat(bot):
    asyncio.run(bot.handle(msg(f"/track LH192 {DATE}", chat=1)))
    asyncio.run(bot.handle(msg("/myflights", chat=2)))
    assert "not tracking any flights" in bot.tg.sent[-1][1]


def test_errors_are_logged_without_the_url():
    import httpx
    req = httpx.Request("GET", "https://api.telegram.org/bot123:SECRET/getUpdates")
    err = httpx.HTTPStatusError("502", request=req, response=httpx.Response(502, request=req))
    assert botmain.safe_error(err) == "HTTP 502"
    assert "SECRET" not in botmain.safe_error(httpx.ConnectError("boom", request=req))


def test_chat_id_column_fits_large_telegram_ids():
    from sqlalchemy import BigInteger
    assert isinstance(store.TrackedFlight.__table__.c.chat_id.type, BigInteger)


def test_large_chat_id_round_trip(bot):
    asyncio.run(bot.handle(msg(f"/track LH192 {DATE}", chat=7_123_456_789)))
    assert "Tracking LH192" in bot.tg.sent[-1][1]


def test_demo_replays_the_real_u27174_case(bot):
    asyncio.run(bot.demo(1, pause_s=0))
    texts = [t for _, t in bot.tg.sent]
    assert texts[0].startswith("🎬 Demo")
    assert "Tracking U27174 BER → BCN" in texts[1]
    alert = texts[2]
    assert "will probably leave 11–31 min late" in alert      # EC7173 lands 14:51 + 35 min low-cost turnaround = 21 min
    assert "around 15:26 instead of 15:05" in alert
    assert "EC7173" in alert and "from BCN" in alert and "14:51" in alert
    assert "predicted 21 minutes" in texts[3]
    assert "€400 per person" in texts[4]                       # 1,502 km within the EU
    assert "3+ hours" in texts[4]                              # meals from 3 h: intra-EU over 1,500 km


def test_flight_rights_long_haul_and_not_covered():
    from dataclasses import replace
    from app.bot.demo import U27174
    from app.bot import messages as M
    jfk = replace(U27174, number="LH400", destination_iata="JFK", distance_km=6200, destination_country="US",
                  airline_iata="LH")
    text = M.flight_rights(jfk)
    assert "€600 per person" in text and "€300 if you arrive 3-4 hours late" in text
    assert "4+ hours" in text
    inbound = replace(jfk, origin_country="US", destination_country="DE", airline_iata="AA", number="AA100")
    assert "doesn't cover this flight" in M.flight_rights(inbound)


# ---------- review fixes (PR #1) ----------

class FailingTelegram(FakeTelegram):
    """Sends normally, except to chats in `blocked`, which answer 403 like a blocked bot."""
    def __init__(self, blocked):
        super().__init__()
        self.blocked = blocked

    async def send(self, chat_id, text):
        import httpx
        if chat_id in self.blocked:
            req = httpx.Request("POST", "https://api.telegram.org/botX/sendMessage")
            raise httpx.HTTPStatusError("403", request=req, response=httpx.Response(403, request=req))
        await super().send(chat_id, text)


def _rows():
    with store.session() as s:
        return {r.chat_id: r for r in s.exec(__import__("sqlmodel").select(store.TrackedFlight))}


def test_blocked_user_does_not_stop_other_flights(bot):
    asyncio.run(bot.handle(msg(f"/track LH192 {DATE}", chat=1)))
    asyncio.run(bot.handle(msg(f"/track LH192 {DATE}", chat=2)))
    bot.tg = FailingTelegram(blocked={1})
    asyncio.run(bot.check_due(DEP - timedelta(hours=2)))
    assert any(c == 2 and "Heads-up" in t for c, t in bot.tg.sent)   # chat 2 still warned
    rows = _rows()
    assert rows[1].active is False and rows[1].notified_delay_min is None  # blocked: stop, nothing "delivered"
    assert rows[2].notified_delay_min == 25 and rows[2].last_checked_at is not None


def test_today_means_european_date_not_utc():
    # 00:30 in Berlin on 25 Dec is still 24 Dec in UTC
    now = datetime(2026, 12, 24, 23, 30, tzinfo=UTC)
    assert botmain.local_today(now) == date(2026, 12, 25)


def test_no_delay_alert_after_departure(bot):
    departed = {**OUR, "status": "Departed"}
    bot.adb.legs_by_path[f"/flights/number/LH192/{DATE}"] = [OUR]
    asyncio.run(bot.handle(msg(f"/track LH192 {DATE}")))
    bot.adb.legs_by_path[f"/flights/number/LH192/{DATE}"] = [departed]
    asyncio.run(bot.check_due(DEP - timedelta(minutes=20)))
    assert len(bot.tg.sent) == 1                      # only the "Tracking" message
    assert _rows()[42].active is False


def test_codeshare_number_is_stored_as_typed(bot):
    bot.adb.legs_by_path[f"/flights/number/UA9031/{DATE}"] = [OUR]   # API answers with LH 192
    asyncio.run(bot.handle(msg(f"/track UA9031 {DATE}")))
    asyncio.run(bot.handle(msg(f"/track UA9031 {DATE}")))
    assert "already tracking UA9031" in bot.tg.sent[-1][1]
    asyncio.run(bot.handle(msg("/stop UA9031")))
    assert "stopped tracking UA9031" in bot.tg.sent[-1][1]


def test_unknown_flight_400_or_404_means_not_found():
    import httpx
    from app.services.aerodatabox import AeroDataBox
    for code in (400, 404):
        adb = AeroDataBox("k", transport=httpx.MockTransport(lambda r, c=code: httpx.Response(c)))
        assert asyncio.run(adb.get_flight("XY9999", DATE)) is None


def test_big_delay_estimate_keeps_checking_before_scheduled_time():
    # 300 min estimate at 08:00 for a 12:00 flight: still checked during 08:00-12:00
    sched = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
    at_9 = datetime(2026, 12, 28, 9, 0, tzinfo=UTC)
    assert tracker.is_due(at_9, sched, at_9 - timedelta(minutes=45), 300)
    assert not tracker.is_due(at_9, sched, at_9 - timedelta(minutes=10), 300)
    assert not tracker.is_due(sched - timedelta(hours=5), sched, None, 300)  # still not too early


# ---------- second review fixes (PR #1) ----------

def test_rights_hint_only_for_flights_eu261_covers():
    from dataclasses import replace
    from app.bot import messages as M
    from app.bot.demo import U27174
    e = est(200)
    assert "compensation" in M.rights_hint(U27174, e)                  # BER -> BCN: covered
    us = replace(U27174, number="AA100", airline_iata="AA", origin_country="US",
                 destination_country="GB", distance_km=5500)
    assert M.rights_hint(us, e) == ""                                    # JFK -> LHR on a US airline


def test_missing_incoming_data_is_not_good_news():
    low = DelayEstimate(0, 0, 40, Confidence.LOW, ["incoming_aircraft_unknown"], "t")
    assert tracker.decide(low, False, 60, False).kind == "none"          # stay quiet, keep the warning
    assert tracker.decide(est(0), False, 60, False).kind == "back_on_track"  # seen and fine: tell them


def test_rights_rejects_odd_input_and_limits_lookups(bot):
    asyncio.run(bot.handle(msg("/rights LH1?withLocation=true&x=")))
    assert "Send it like this: /rights LH192" in bot.tg.sent[-1][1]
    assert bot.adb.calls == 0                                            # nothing sent to the API
    for _ in range(botmain.LOOKUPS_PER_CHAT_PER_DAY):
        asyncio.run(bot.handle(msg("/rights XX1")))
    asyncio.run(bot.handle(msg("/rights XX1")))
    assert "lot of lookups" in bot.tg.sent[-1][1]


def test_timestamps_are_timezone_aware_columns():
    cols = store.TrackedFlight.__table__.c
    assert all(cols[c].type.timezone for c in ("sched_dep_utc", "last_checked_at", "created_at"))


def test_previous_evening_leg_is_not_taken_for_the_requested_day():
    late = leg("XY 123", "EDDF", "FRA", "LEMD", "MAD", "2026-12-27 22:30Z", "2026-12-27 23:30+01:00",
               "2026-12-28 00:55Z")
    assert parse_flight([late], DATE) is None                           # asked for the 28th, got the 27th



def test_punctuation_around_flight_number_is_ignored(bot):
    asyncio.run(bot.handle(msg(f"/track LH192 {DATE}")))
    asyncio.run(bot.handle(msg("/stop LH192,")))
    assert "stopped tracking LH192" in bot.tg.sent[-1][1]
