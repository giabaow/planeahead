# PlaneAhead ✈️

**Know your flight will be late before the airline tells you.**

PlaneAhead is a Telegram bot for travellers in Europe. It watches your flight *and the plane
that flies in before it*. If that incoming plane is running late, your flight can't leave on time,
so PlaneAhead warns you early and tells you what you're owed under EU rules.

Just write to it in plain words ("Will my Ryanair from Berlin to Barcelona tomorrow morning be
late?") or send a screenshot of your booking. The AI understands the request; tested code checks
the flight against real data and does the maths.

Try it: [@PlaneAheadBot](https://t.me/PlaneAheadBot) (runs while the demo machine is on).

> Status: working MVP slice for a demo. Not yet hosted 24/7. Not legal advice.

<p align="center">
  <img src="docs/images/planeahead-telegram.png" alt="PlaneAhead in Telegram: tracking LH1130 Frankfurt to Barcelona, /myflights showing no delay signs, and /rights for LH192 showing €250 compensation for a 3+ hour delay" width="480">
</p>
<p align="center"><i>Live on 25 Dec 2026: tracking a real Lufthansa flight, checking it, and the rights card for LH192.</i></p>

<p align="center">
  <img src="docs/images/planeahead-ai-chat.png" alt="PlaneAhead understanding plain language: asked 'Will my Lufthansa from Frankfurt to Berlin this afternoon be late?', it lists three real flights, tracks LH192 after the user replies 2, says no delay signs because the incoming plane LH873 from Bergen lands at 15:00, and shows €250 rights for a 4-hour delay" width="480">
</p>
<p align="center"><i>Plain language, no commands: the AI understands the question, the code finds the real flights,
checks the incoming plane and works out the rights.</i></p>

---

## Demo script (about 3 minutes)

1. **The problem.** Airlines update delays late. Most travellers find out at the gate.
2. **`/start`**: the bot explains itself in one message.
3. **`/demo`**: replays a real case recorded on 24 Dec 2026. easyJet U27174 Berlin → Barcelona:
   its incoming plane (EC7173) was still landing 14 minutes before departure. PlaneAhead
   predicted **21 min late** from that alone; the flight actually left about **26 min late**.
   The bot then shows the **EU261 rights card**: €400 if you arrive 3+ hours late (1,502 km).
4. **`/track LH192 today`** (or any flight leaving Europe today): a real lookup, live. Show
   `/myflights`. The bot checks from 4 h before departure and only messages when something changes.
5. **`/rights LH192`**: rights for that exact flight (distance band, meals threshold, refund).
6. **Plain language.** Type *"Will my Lufthansa from Frankfurt to Barcelona today be late?"*.
   The AI picks out airline, route and time; the bot finds the real departures and asks
   *"Did you mean LH1130 at 14:30?"*. Reply **yes** and it's tracked.
7. **Booking screenshot.** Send a screenshot of a booking: the bot lists the flights it found and
   asks before tracking. Names, booking references and prices are ignored; the image isn't stored.
8. **Honesty slide.** The incoming-plane rule caught 4 of 13 real delays with 1 false alarm in our
   test (34 flights, 23-24 Dec). It never says "on time", only "no delay signs". Next: a
   history-based model (V2) for delays caused by ATC, weather and boarding.

## How it works

```
free text / screenshot ──► Gemini (app/ai): intent + flight fields as strict JSON
                               │
                               ▼  every field validated in code, flight checked in AeroDataBox,
                                  user confirms ("yes") before anything is tracked
Telegram ──► bot (app/bot) ──► AeroDataBox: your flight + the aircraft's earlier legs
                 │                      │
                 │                      ▼
                 │          V1 delay rule (app/predict/delay_v1.py)
                 │          ready_at = incoming ETA + turnaround (35/45/40/75 min)
                 │          predicted = max(schedule, ready_at, airline estimate)
                 │
                 ├──► EU261 calculator (app/rights/eu261.py, rules in rules/eu261/)
                 └──► Neon Postgres (tracked flights)
```

- **The AI understands, code decides.** The model only turns messages and screenshots into
  fields (flight number, date, airline, airports). Delay estimates and rights come from tested
  rules, never from a language model. Nothing is tracked without the user's confirmation.
- **Safe AI use:** emails and phone numbers are removed before text is sent; screenshots aren't
  stored; 30 AI requests per chat per day; if the model is down, commands still work.
- **Checks:** every 45 min from 4 h before departure, every 15 min in the last hour
  (about 12 API calls per flight).
- **Messages only on change:** new delay, bigger delay, back on track, cancelled.

## Run it

```bash
cd backend
cp .env.example .env        # then fill in TELEGRAM_BOT_TOKEN, AERODATABOX_API_KEY
                            # and GOOGLE_API_KEY (Gemini; optional, turns on plain language)
neon init --no-config ...   # optional: writes DATABASE_URL (otherwise a local SQLite file is used)
uv run python -m app.bot.main
```

Tests: `uv run pytest tests/unit/test_bot.py tests/unit/test_assistant.py tests/unit/test_delay_v1.py tests/unit/test_eu261.py`

## Project layout

| Path | What |
|---|---|
| `backend/app/ai/` | Gemini client and the request/booking reader (validated output) |
| `backend/app/bot/` | Telegram bot: commands, plain-language assistant, checker, messages, demo |
| `backend/app/predict/` | V1 delay rule and its inputs |
| `backend/app/rights/` | EU261 calculator (v1, flights before 23 Oct 2027) |
| `backend/app/services/aerodatabox.py` | Flight data client |
| `backend/rules/eu261/` | Rule tables with sources, 17 test cases |
| `backend/scripts/` | Phase 0 tools: API comparison, backtest |

The old AeroOps AI code (airline operations agents) is kept for now and tagged `v0-ops`.

## Known limits

- Runs from one machine; 24/7 hosting (Cloud Run) comes next.
- The V1 rule only sees the incoming plane. ATC, weather, de-icing and boarding delays are missed.
- EU261 v1 rules are a draft pending a legal check; the amended rules (from 23 Oct 2027) aren't covered.
- AeroDataBox free plan: test scope is 30 flights at a time.
- Gemini free plan: Google may use requests to improve its products. Switch to the paid plan
  before real users.
