"""AI assistant: model output is validated, flights are checked against data, nothing is
tracked without the user's confirmation, and the bot degrades to commands without AI."""

import asyncio
from datetime import UTC, date, datetime

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import create_engine

from app.ai.gemini import AIUnavailable
from app.ai.understand import parse_understood, redact
from app.bot import main as botmain
from app.bot import store
from app.services.aerodatabox import parse_departures

from tests.unit.test_bot import DATE, EARLIER_LEG, INCOMING_LATE, OUR, FakeADB, FakeTelegram

TODAY = date(2026, 12, 27)


# ---------- validation of model output ----------

def test_invented_or_malformed_fields_are_dropped():
    u = parse_understood({"intent": "track", "flights": [
        {"flight_number": "lh 192", "date": "2026-12-28", "airline_iata": "LH", "origin_iata": "FRA",
         "destination_iata": "BER", "time_of_day": "afternoon"},
        {"flight_number": "DROP TABLE", "date": "someday", "airline_iata": "Lufthansa",
         "origin_iata": "Frankfurt", "destination_iata": "", "time_of_day": "teatime"},
    ]}, TODAY)
    assert u.intent == "track"
    assert len(u.flights) == 1                      # the junk entry has nothing valid left
    q = u.flights[0]
    assert (q.flight_number, q.date, q.origin_iata, q.time_of_day) == ("LH192", date(2026, 12, 28), "FRA", "afternoon")


def test_unknown_intent_and_far_dates():
    u = parse_understood({"intent": "launch_rocket", "flights": [
        {"flight_number": "FR1234", "date": "2031-01-01", "airline_iata": "", "origin_iata": "",
         "destination_iata": "", "time_of_day": "any"}]}, TODAY)
    assert u.intent == "other"
    assert u.flights[0].date is None                 # out of range: ignored, not trusted


def test_personal_data_is_redacted_before_the_model():
    t = redact("Booking for anna.k@example.com, call +49 151 2345 6789, flight FR1234")
    assert "example.com" not in t and "2345" not in t and "FR1234" in t


def test_parse_departures_skips_codeshares_and_cargo():
    data = {"departures": [
        {"number": "FR 1234", "airline": {"iata": "FR"}, "codeshareStatus": "IsOperator",
         "movement": {"airport": {"iata": "BCN"}, "scheduledTime": {"local": "2026-12-28 07:10+01:00"}}},
        {"number": "XX 1", "airline": {"iata": "XX"}, "codeshareStatus": "IsCodeshared",
         "movement": {"airport": {"iata": "BCN"}, "scheduledTime": {"local": "2026-12-28 07:10+01:00"}}},
        {"number": "CG 9", "isCargo": True, "airline": {"iata": "CG"},
         "movement": {"airport": {"iata": "BCN"}, "scheduledTime": {"local": "2026-12-28 08:00+01:00"}}},
    ]}
    assert [d.number for d in parse_departures(data)] == ["FR1234"]


# ---------- conversation, with a fake model ----------

class FakeAI:
    def __init__(self, reply=None, fail=False):
        self.reply, self.fail, self.calls = reply, fail, 0

    async def extract(self, instruction, schema, text=None, image=None, image_mime="image/jpeg"):
        self.calls += 1
        if self.fail:
            raise AIUnavailable("down")
        return self.reply


class SearchADB(FakeADB):
    def __init__(self, legs_by_path, departures):
        super().__init__(legs_by_path)
        self.departures = departures

    async def search_departures(self, origin, day, tod, airline=None, dest=None):
        self.calls += 1
        return [d for d in self.departures if (not airline or d.airline_iata == airline)
                and (not dest or d.destination_iata == dest)]


def flight(**kw):
    base = {"flight_number": "", "date": "", "airline_iata": "", "origin_iata": "",
            "destination_iata": "", "time_of_day": "any"}
    return {**base, **kw}


@pytest.fixture
def make_bot(monkeypatch):
    monkeypatch.setattr(store, "engine", create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool))
    store.init()
    monkeypatch.setattr(botmain, "local_today", lambda now=None: TODAY)
    from app.bot.assistant import Assistant
    monkeypatch.setattr(Assistant, "_now", staticmethod(lambda: datetime(2026, 12, 28, 6, 0, tzinfo=UTC)))

    def build(reply=None, fail=False, departures=()):
        adb = SearchADB({
            f"/flights/number/LH192/{DATE}": [OUR],
            f"/flights/reg/D-AINF/{DATE}": [EARLIER_LEG, INCOMING_LATE, OUR],
        }, list(departures))
        return botmain.Bot(FakeTelegram(), adb, FakeAI(reply, fail))
    return build


def say(bot, text, chat=42):
    asyncio.run(bot.handle({"chat": {"id": chat}, "text": text}))
    return bot.tg.sent[-1][1]


def tracked(chat=42):
    with store.session() as s:
        return [f.flight_number for f in store.active_for_chat(s, chat)]


def test_plain_language_track_asks_before_tracking(make_bot):
    bot = make_bot({"intent": "track", "flights": [flight(flight_number="LH192", date=DATE)]})
    reply = say(bot, "I'm flying LH192 tomorrow, keep an eye on it")
    assert reply.startswith("Did you mean LH192 FRA → BER, tomorrow 15:45?")
    assert tracked() == []                           # nothing tracked yet
    assert "Tracking LH192" in say(bot, "yes")
    assert tracked() == ["LH192"]


def test_question_without_flight_number_searches_departures(make_bot):
    from app.services.aerodatabox import Departure
    from datetime import timedelta, timezone
    tz = timezone(timedelta(hours=1))  # CET
    deps = [Departure("FR1234", "FR", "BCN", datetime(2026, 12, 28, 7, 10, tzinfo=tz)),
            Departure("FR9", "FR", "STN", datetime(2026, 12, 28, 8, 0, tzinfo=tz)),
            Departure("U22", "U2", "BCN", datetime(2026, 12, 28, 9, 0, tzinfo=tz))]
    bot = make_bot({"intent": "status", "flights": [flight(
        date=DATE, airline_iata="FR", origin_iata="BER", destination_iata="BCN", time_of_day="morning")]},
        departures=deps)
    reply = say(bot, "Will my Ryanair from Berlin to Barcelona tomorrow morning be late?")
    assert reply.startswith("Did you mean FR1234 BER → BCN, tomorrow 07:10?")   # only the matching one


def test_status_of_tracked_flight_runs_a_live_check(make_bot):
    bot = make_bot({"intent": "status", "flights": []})
    bot.tg.sent.clear()
    bot.adb.legs_by_path  # LH192 incoming lands 14:25Z -> 25 min late
    asyncio.run(bot.track(42, ["LH192", DATE]))
    reply = say(bot, "will my flight be late?")
    assert "will probably leave 15–35 min late" in reply


def test_booking_screenshot_offers_all_flights(make_bot):
    bot = make_bot({"flights": [flight(flight_number="LH192", date=DATE)]})
    async def fake_download(file_id, max_bytes=5_000_000):
        return b"\x89PNG..."
    bot.tg.download_file = fake_download
    asyncio.run(bot.handle({"chat": {"id": 42}, "photo": [{"file_id": "small"}, {"file_id": "big"}]}))
    reply = bot.tg.sent[-1][1]
    assert "LH192 FRA → BER" in reply and "isn't stored" in reply


def test_no_and_changing_the_subject_cancel_the_question(make_bot):
    bot = make_bot({"intent": "track", "flights": [flight(flight_number="LH192", date=DATE)]})
    say(bot, "track LH192 tomorrow")
    assert say(bot, "no") == "OK, I won't track it."
    assert tracked() == []


def test_model_down_falls_back_to_commands(make_bot):
    bot = make_bot(fail=True)
    assert "Commands still work" in say(bot, "will my flight be late?")
    assert "Tracking LH192" in say(bot, f"/track LH192 {DATE}")   # commands unaffected


def test_daily_ai_limit(make_bot):
    from app.bot import assistant
    bot = make_bot({"intent": "other", "flights": []})
    for _ in range(assistant.AI_CALLS_PER_CHAT_PER_DAY):
        say(bot, "hello")
    assert "lot of questions" in say(bot, "hello")
    assert bot.assistant.ai.calls == assistant.AI_CALLS_PER_CHAT_PER_DAY


def test_without_ai_key_free_text_gets_the_welcome(monkeypatch):
    monkeypatch.setattr(store, "engine", create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool))
    bot = botmain.Bot(FakeTelegram(), FakeADB({}), None)
    assert say(bot, "hello").startswith("Hi! I'm PlaneAhead")



# ---------- fixes from the first live try (25 Dec) ----------

def _deps():
    from app.services.aerodatabox import Departure
    return [Departure("LH186", "LH", "BER", datetime(2026, 12, 28, 5, 45, tzinfo=UTC)),   # already gone
            Departure("LH192", "LH", "BER", datetime(2026, 12, 28, 14, 45, tzinfo=UTC)),
            Departure("LH194", "LH", "BER", datetime(2026, 12, 28, 15, 45, tzinfo=UTC))]


def search_bot(make_bot):
    return make_bot({"intent": "status", "flights": [flight(
        date=DATE, airline_iata="LH", origin_iata="FRA", destination_iata="BER", time_of_day="afternoon")]},
        departures=_deps())


def test_search_leaves_out_flights_that_already_left(make_bot):
    reply = say(search_bot(make_bot), "Will my Lufthansa from Frankfurt to Berlin be late?")
    assert "LH186" not in reply and "1. LH192" in reply and "2. LH194" in reply


def test_copied_line_counts_as_choosing_that_number(make_bot):
    bot = search_bot(make_bot)
    say(bot, "Will my Lufthansa from Frankfurt to Berlin be late?")
    reply = say(bot, "1. LH192 FRA → BER, tomorrow 15:45")
    assert "Tracking LH192" in reply and tracked() == ["LH192"]


def test_yes_with_a_question_tracks_and_answers(make_bot):
    bot = make_bot({"intent": "track", "flights": [flight(flight_number="LH192", date=DATE)]})
    say(bot, "keep an eye on LH192 tomorrow")
    bot.assistant.ai.reply = {"intent": "status", "flights": []}
    reply = say(bot, "yes will my flight be late?")
    assert tracked() == ["LH192"]
    assert any("Tracking LH192" in t for _, t in bot.tg.sent)
    assert "LH192" in reply and "late" in reply                # answered for the flight just tracked


def test_rights_question_uses_the_tracked_flight(make_bot):
    bot = make_bot({"intent": "rights", "flights": []})
    with_distance = {**OUR, "greatCircleDistance": {"km": 432.0},
                     "departure": {**OUR["departure"], "airport": {**OUR["departure"]["airport"], "countryCode": "DE"}},
                     "arrival": {**OUR["arrival"], "airport": {**OUR["arrival"]["airport"], "countryCode": "DE"}}}
    bot.adb.legs_by_path[f"/flights/number/LH192/{DATE}"] = [with_distance]
    asyncio.run(bot.track(42, ["LH192", DATE]))
    reply = say(bot, "what am I owed if it's 4 hours late?")
    assert reply.startswith("Your rights for LH192")


def test_gemini_retries_once_after_a_hang():
    import httpx
    from app.ai.gemini import Gemini
    calls = {"n": 0}
    ok = {"candidates": [{"content": {"parts": [{"text": '{"intent": "help", "flights": []}'}]}}]}

    def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ReadTimeout("hung", request=request)
        return httpx.Response(200, json=ok)

    ai = Gemini("k", "m", transport=httpx.MockTransport(handler))
    assert asyncio.run(ai.extract("i", {}, text="hi")) == {"intent": "help", "flights": []}
    assert calls["n"] == 2


def test_gemini_gives_up_after_two_hangs():
    import httpx
    from app.ai.gemini import Gemini

    def handler(request):
        raise httpx.ReadTimeout("hung", request=request)

    ai = Gemini("k", "m", transport=httpx.MockTransport(handler))
    with pytest.raises(AIUnavailable):
        asyncio.run(ai.extract("i", {}, text="hi"))
