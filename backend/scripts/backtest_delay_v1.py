"""Phase 0, item 2: test the V1 delay rule on real data collected by compare_flight_apis.py.

For every AeroDataBox flight with a t-30m snapshot and an 'after' result:
  - V1 prediction  = app.predict.delay_v1.estimate() using the incoming plane's ETA
  - airline view   = AeroDataBox's own revised departure time at t-30m
  - actual         = takeoff time minus an assumed taxi-out time (AeroDataBox only gives takeoff)

Usage (from backend/):
    uv run --no-project --with httpx python scripts/backtest_delay_v1.py [--taxi 15]
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))

from app.predict.delay_v1 import AircraftSize, FlightSnapshot, IncomingFlight, estimate  # noqa: E402
from compare_flight_apis import OUT_DIR, SUMMARY, parse_time  # noqa: E402
from pick_test_flights import LOW_COST  # noqa: E402

WIDE = ("A330", "A340", "A350", "A380", "747", "767", "777", "787")
REGIONAL = ("Embraer", "ATR", "CRJ", "Dash 8", "DHC-8", "Bombardier")


def aircraft_size(model: str) -> AircraftSize:
    if any(w in model for w in WIDE):
        return AircraftSize.WIDE
    if any(r in model for r in REGIONAL):
        return AircraftSize.REGIONAL
    return AircraftSize.NARROW


def model_for(flight: str, date: str, label: str) -> str:
    files = sorted((OUT_DIR / "aerodatabox").glob(f"{flight}_{date}_{label}_*.json"))
    if not files:
        return ""
    data = json.loads(files[-1].read_text())
    rec = data[0] if isinstance(data, list) and data else data
    return ((rec or {}).get("aircraft") or {}).get("model") or ""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--taxi", type=int, default=15, help="assumed taxi-out minutes (takeoff -> gate departure)")
    args = ap.parse_args()

    rows = [r for r in csv.DictReader(SUMMARY.open()) if r["provider"] == "aerodatabox"]
    by: dict[tuple[str, str], dict[str, dict]] = {}
    for r in rows:
        by.setdefault((r["flight"], r["date"]), {})[r["label"]] = r

    print(f"Actual gate departure = takeoff - {args.taxi} min (assumption).\n")
    print(f"{'flight':8} {'date':10} {'size':8} {'inc ETA':>7} {'sched':>5}  {'airline':>7} {'V1':>10} {'actual':>6}  verdict")
    hits = misses = false_alarms = quiet_ok = 0
    v1_err, airline_err = [], []
    for (flight, date), d in sorted(by.items()):
        snap_row, after = d.get("t-30m"), d.get("after")
        if not (snap_row and after and after["act_dep"]):
            continue
        sched = parse_time(snap_row["sched_dep"])
        takeoff = parse_time(after["act_dep"])
        airline_est = parse_time(snap_row["est_dep"]) if snap_row["est_dep"] else None
        inc_eta = parse_time(snap_row["incoming_est_arr"]) if snap_row["incoming_est_arr"] else None
        if not (sched and takeoff):
            continue
        size = aircraft_size(model_for(flight, date, "t-30m"))
        snap = FlightSnapshot(
            scheduled_departure=sched, aircraft_size=size, low_cost=flight[:2] in LOW_COST,
            incoming=IncomingFlight(eta=inc_eta, airborne=True) if inc_eta else None,
            airline_estimated_departure=airline_est,
        )
        e = estimate(snap)
        actual = max(0, round((takeoff - sched).total_seconds() / 60) - args.taxi)
        airline = max(0, round(((airline_est or sched) - sched).total_seconds() / 60))
        v1_err.append(abs(e.delay_min - actual))
        airline_err.append(abs(airline - actual))
        late, warned = actual >= 15, e.delay_min >= 15
        if late and warned:
            verdict, hits = "caught delay", hits + 1
        elif late:
            verdict, misses = "MISSED delay", misses + 1
        elif warned:
            verdict, false_alarms = "false alarm", false_alarms + 1
        else:
            verdict, quiet_ok = "on time, ok", quiet_ok + 1
        print(f"{flight:8} {date:10} {size.value:8} {inc_eta:%H:%M}  {sched:%H:%M}  {airline:>+5}m "
              f"{e.delay_min:>+4}m {e.confidence.value[:3]:>4} {actual:>+5}m  {verdict}"
              if inc_eta else
              f"{flight:8} {date:10} {size.value:8} {'-':>7}  {sched:%H:%M}  {airline:>+5}m "
              f"{e.delay_min:>+4}m {e.confidence.value[:3]:>4} {actual:>+5}m  {verdict}")

    n = len(v1_err)
    if not n:
        sys.exit("No flights with both a t-30m and an after result.")
    med = lambda xs: sorted(xs)[len(xs) // 2]  # noqa: E731
    print(f"\nFlights: {n}. Delays of 15+ min: {hits + misses}.")
    print(f"V1 rule: caught {hits}, missed {misses}, false alarms {false_alarms}, correct on-time {quiet_ok}")
    print(f"Median error (minutes): V1 {med(v1_err)}, airline status {med(airline_err)}")


if __name__ == "__main__":
    main()
