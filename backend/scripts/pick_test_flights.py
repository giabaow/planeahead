"""Phase 0: build scripts/flights.txt from real airport departure boards.

Asks AeroDataBox for departures from each airport in a local-time window
(1 API call per airport), keeps operating passenger flights to European
destinations, and picks a mix of low-cost and traditional airlines spread
across the window.

Usage (run from the backend folder):
    uv run python scripts/pick_test_flights.py --date 2026-12-23 --from 15:00 --to 16:30 --airports EDDB EDDF --per-airport 10
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_flight_apis import BACKEND, OUT_DIR, load_env  # noqa: E402

LOW_COST = {"FR", "RK", "U2", "EC", "DS", "W6", "W4", "VY", "EW", "DY", "D8", "HV", "TO", "V7", "LS", "4U", "XR", "XQ", "PC", "BY", "X3"}
TRADITIONAL = {"LH", "KL", "AF", "IB", "BA", "LX", "OS", "SN", "AZ", "TP", "SK", "LO", "AY", "A3", "OK", "EI", "UX", "RO", "FB", "JU", "OU", "BT", "EN", "CL", "WK", "LG"}
EUROPE = {"AL", "AD", "AT", "BA", "BE", "BG", "CH", "CY", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GB", "GR", "HR", "HU",
          "IE", "IS", "IT", "LT", "LU", "LV", "MD", "ME", "MK", "MT", "NL", "NO", "PL", "PT", "RO", "RS", "SE", "SI", "SK"}


def spread(items: list, n: int) -> list:
    """Pick n items evenly spread across a time-sorted list."""
    if len(items) <= n:
        return items
    step = len(items) / n
    return [items[int(i * step)] for i in range(n)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True, help="local departure date, YYYY-MM-DD")
    ap.add_argument("--from", dest="start", default="15:00", help="local start time, HH:MM")
    ap.add_argument("--to", dest="end", default="16:30", help="local end time, HH:MM (window up to 12 hours)")
    ap.add_argument("--airports", nargs="+", default=["EDDB", "EDDF"], help="ICAO codes")
    ap.add_argument("--per-airport", type=int, default=10)
    ap.add_argument("--out", default=str(BACKEND / "scripts" / "flights.txt"))
    ap.add_argument("--offline", action="store_true", help="reuse saved departure boards instead of calling the API")
    args = ap.parse_args()

    env = load_env(BACKEND / ".env")
    key = env.get("AERODATABOX_API_KEY")
    host = env.get("AERODATABOX_HOST") or "aerodatabox.p.rapidapi.com"
    if not key:
        sys.exit("AERODATABOX_API_KEY is not set in backend/.env")
    client = httpx.Client(base_url=f"https://{host}", headers={"X-RapidAPI-Key": key, "X-RapidAPI-Host": host}, timeout=30)

    lines = [f"# Picked from AeroDataBox departure boards, {args.date} {args.start}-{args.end} local time"]
    calls = 0
    for icao in args.airports:
        folder = OUT_DIR / "departure_boards"
        saved = folder / f"{icao}_{args.date}_{args.start.replace(':', '')}-{args.end.replace(':', '')}.json"
        if args.offline:
            if not saved.exists():
                print(f"{icao}: no saved board at {saved}")
                continue
            data = json.loads(saved.read_text())
            process(icao, data, args, lines)
            continue
        time.sleep(1.2)
        calls += 1
        r = client.get(
            f"/flights/airports/icao/{icao}/{args.date}T{args.start}/{args.date}T{args.end}",
            params={"direction": "Departure", "withLeg": "false", "withCancelled": "false",
                    "withCodeshared": "false", "withCargo": "false", "withPrivate": "false", "withLocation": "false"},
        )
        if r.status_code != 200:
            print(f"{icao}: HTTP {r.status_code}: {r.text[:200]}")
            continue
        data = r.json()
        folder.mkdir(parents=True, exist_ok=True)
        saved.write_text(json.dumps(data, indent=2, ensure_ascii=False))
        process(icao, data, args, lines)

    Path(args.out).write_text("\n".join(lines) + "\n")
    print(f"\nAeroDataBox calls used: {calls}. Wrote {args.out}:\n")
    print("\n".join(lines))


def process(icao: str, data: dict, args, lines: list[str]) -> None:
        flights = []
        for f in data.get("departures", []):
            number = (f.get("number") or "").replace(" ", "")
            airline = (f.get("airline") or {}).get("iata") or number[:2]
            dest = (f.get("movement") or {}).get("airport") or {}
            when = ((f.get("movement") or {}).get("scheduledTime") or {}).get("local", "")
            if not number or f.get("isCargo") or (dest.get("countryCode") and dest["countryCode"].upper() not in EUROPE):
                continue
            kind = "low-cost" if airline in LOW_COST else "traditional" if airline in TRADITIONAL else None
            if kind:
                flights.append({"number": number, "airline": airline, "kind": kind, "when": when,
                                "dest": dest.get("iata") or dest.get("icao") or dest.get("name")})
        flights.sort(key=lambda x: x["when"])
        half = args.per_airport // 2
        low = spread([f for f in flights if f["kind"] == "low-cost"], half)
        trad = spread([f for f in flights if f["kind"] == "traditional"], args.per_airport - len(low))
        if len(low) < half:  # not enough low-cost flights: top up with traditional
            trad = spread([f for f in flights if f["kind"] == "traditional"], args.per_airport - len(low))
        chosen = sorted(low + trad, key=lambda x: x["when"])
        print(f"{icao}: {len(data.get('departures', []))} departures in window, {len(flights)} usable, picked {len(chosen)}")
        lines.append(f"# {icao}")
        for f in chosen:
            lines.append(f"{f['number']} {args.date}  # {f['when'][11:16]} to {f['dest']}, {f['kind']}")


if __name__ == "__main__":
    main()
