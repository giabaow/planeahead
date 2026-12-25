"""Phase 0: compare flight data APIs on the same real flights.

Reads API keys from backend/.env, queries each provider for every flight in a
flights file, saves every raw response as sample data, and appends one summary
row per flight and provider to sample_data/phase0/summary.csv.

Usage (run from the backend folder):
    uv run python scripts/compare_flight_apis.py fetch --flights scripts/flights.txt --label t-3h
    uv run python scripts/compare_flight_apis.py fetch --flights scripts/flights.txt --label t-30m
    uv run python scripts/compare_flight_apis.py fetch --flights scripts/flights.txt --label after
    uv run python scripts/compare_flight_apis.py report

Flights file: one flight per line, "FLIGHT_NUMBER LOCAL_DEPARTURE_DATE",
for example "FR1234 2026-12-18". Lines starting with # are ignored.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

BACKEND = Path(__file__).resolve().parent.parent
OUT_DIR = BACKEND / "sample_data" / "phase0"
SUMMARY = OUT_DIR / "summary.csv"
PAUSE_SECONDS = 1.2  # stay under free-plan request-per-second limits

FIELDS = [
    "run_at_utc", "label", "provider", "flight", "date", "found", "status",
    "sched_dep", "est_dep", "act_dep", "sched_arr", "est_arr", "act_arr",
    "dep_gate", "registration", "incoming_found", "incoming_flight",
    "incoming_est_arr", "calls", "error",
]


# ---------- config ----------

def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if not path.exists():
        return env
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip().upper()] = value.strip().strip('"').strip("'")
    return env


def read_flights(path: Path) -> list[tuple[str, str]]:
    flights = []
    for n, line in enumerate(path.read_text().splitlines(), 1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 2 or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", parts[1]):
            sys.exit(f"{path}:{n}: expected 'FLIGHT_NUMBER YYYY-MM-DD', got: {line!r}")
        flights.append((parts[0].upper().replace(" ", ""), parts[1]))
    return flights


def save_raw(provider: str, name: str, label: str, data) -> None:
    folder = OUT_DIR / provider
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    (folder / f"{name}_{label}_{stamp}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False))


def g(obj, *keys):
    """Safe nested get: g(d, 'a', 'b') -> d['a']['b'] or None."""
    for k in keys:
        if not isinstance(obj, dict):
            return None
        obj = obj.get(k)
    return obj


# ---------- AeroDataBox ----------

class AeroDataBox:
    name = "aerodatabox"

    def __init__(self, key: str, host: str):
        self.client = httpx.Client(
            base_url=f"https://{host}",
            headers={"X-RapidAPI-Key": key, "X-RapidAPI-Host": host},
            timeout=20,
        )
        self.calls = 0

    def _get(self, path: str):
        self.calls += 1
        time.sleep(PAUSE_SECONDS)
        r = self.client.get(path, params={"withAircraftImage": "false", "withLocation": "false"})
        if r.status_code == 204:  # no flights found
            return []
        r.raise_for_status()
        return r.json()

    @staticmethod
    def _time(leg: dict, which: str):
        return g(leg, which, "utc")

    def fetch(self, flight: str, date: str, label: str) -> dict:
        self.calls = 0
        row = {"provider": self.name}
        data = self._get(f"/flights/number/{flight}/{date}")
        save_raw(self.name, f"{flight}_{date}", label, data)
        legs = data if isinstance(data, list) else []
        if not legs:
            return {**row, "found": "no", "calls": self.calls}
        f = legs[0]  # first leg; multi-leg flight numbers are rare in the EU
        dep, arr = f.get("departure", {}), f.get("arrival", {})
        row.update(
            found="yes",
            status=f.get("status"),
            sched_dep=self._time(dep, "scheduledTime"),
            est_dep=self._time(dep, "revisedTime") or self._time(dep, "predictedTime"),
            act_dep=self._time(dep, "runwayTime"),
            sched_arr=self._time(arr, "scheduledTime"),
            est_arr=self._time(arr, "revisedTime") or self._time(arr, "predictedTime"),
            act_arr=self._time(arr, "runwayTime"),
            dep_gate=dep.get("gate"),
            registration=g(f, "aircraft", "reg"),
        )
        reg = row["registration"]
        origin = g(dep, "airport", "icao")
        sched = row["sched_dep"]
        if reg and origin and sched:
            try:
                prior = self._get(f"/flights/reg/{reg.replace(' ', '')}/{date}")
                save_raw(self.name, f"{flight}_{date}_incoming", label, prior)
                incoming = None
                for leg in prior if isinstance(prior, list) else []:
                    a_time = self._time(leg.get("arrival", {}), "scheduledTime")
                    if g(leg, "arrival", "airport", "icao") == origin and a_time and a_time < sched:
                        if incoming is None or a_time > self._time(incoming["arrival"], "scheduledTime"):
                            incoming = leg
                if incoming:
                    a = incoming["arrival"]
                    row.update(
                        incoming_found="yes",
                        incoming_flight=incoming.get("number"),
                        incoming_est_arr=self._time(a, "revisedTime") or self._time(a, "predictedTime") or self._time(a, "scheduledTime"),
                    )
                else:
                    row["incoming_found"] = "no"
            except httpx.HTTPError as e:
                row.update(incoming_found="error", error=f"incoming: {e}")
        else:
            row["incoming_found"] = "no registration"
        row["calls"] = self.calls
        return row


# ---------- AviationStack ----------

class AviationStack:
    name = "aviationstack"

    def __init__(self, key: str, base_url: str):
        self.key = key
        self.client = httpx.Client(base_url=base_url, timeout=20)

    def fetch(self, flight: str, date: str, label: str) -> dict:
        row = {"provider": self.name, "calls": 1}
        time.sleep(PAUSE_SECONDS)
        r = self.client.get("/flights", params={"access_key": self.key, "flight_iata": flight})
        r.raise_for_status()
        data = r.json()
        save_raw(self.name, f"{flight}_{date}", label, data)
        if "error" in data:
            return {**row, "found": "error", "error": json.dumps(data["error"])[:200]}
        # The free plan returns recent flights for the number; keep the requested date.
        legs = [f for f in data.get("data") or [] if f.get("flight_date") == date]
        if not legs:
            return {**row, "found": "no"}
        f = legs[0]
        dep, arr = f.get("departure") or {}, f.get("arrival") or {}
        row.update(
            found="yes",
            status=f.get("flight_status"),
            sched_dep=dep.get("scheduled"),
            est_dep=dep.get("estimated"),
            act_dep=dep.get("actual"),
            sched_arr=arr.get("scheduled"),
            est_arr=arr.get("estimated"),
            act_arr=arr.get("actual"),
            dep_gate=dep.get("gate"),
            registration=g(f, "aircraft", "registration"),
            # AviationStack has no lookup by registration, so the incoming
            # flight can't be found from this API alone.
            incoming_found="not supported",
        )
        return row


# ---------- commands ----------

def fetch(args) -> None:
    env = load_env(BACKEND / ".env")
    providers = []
    if "aerodatabox" in args.providers:
        if env.get("AERODATABOX_API_KEY"):
            providers.append(AeroDataBox(env["AERODATABOX_API_KEY"], env.get("AERODATABOX_HOST") or "aerodatabox.p.rapidapi.com"))
        else:
            print("skip aerodatabox: AERODATABOX_API_KEY is not set in backend/.env")
    if "aviationstack" in args.providers:
        if env.get("AVIATIONSTACK_API_KEY"):
            providers.append(AviationStack(env["AVIATIONSTACK_API_KEY"], env.get("AVIATIONSTACK_BASE_URL") or "https://api.aviationstack.com/v1"))
        else:
            print("skip aviationstack: AVIATIONSTACK_API_KEY is not set in backend/.env")
    if not providers:
        sys.exit("No provider has a key. Add keys to backend/.env first.")

    flights = read_flights(Path(args.flights))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    new_file = not SUMMARY.exists()
    run_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    total_calls = {p.name: 0 for p in providers}
    with SUMMARY.open("a", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        for flight, date in flights:
            for p in providers:
                try:
                    row = p.fetch(flight, date, args.label)
                except httpx.HTTPStatusError as e:
                    row = {"provider": p.name, "found": "error", "calls": 1,
                           "error": f"HTTP {e.response.status_code}: {e.response.text[:150]}"}
                except httpx.HTTPError as e:
                    # Error text can include the request URL, and AviationStack's key is in it.
                    msg = re.sub(r"access_key=[^&\s]+", "access_key=<redacted>", str(e))
                    row = {"provider": p.name, "found": "error", "calls": 1, "error": msg[:200]}
                row.update(run_at_utc=run_at, label=args.label, flight=flight, date=date)
                writer.writerow({k: row.get(k) for k in FIELDS})
                total_calls[p.name] += int(row.get("calls") or 0)
                print(f"{p.name:13} {flight:8} {date}  found={row.get('found')}  "
                      f"est_dep={row.get('est_dep')}  reg={row.get('registration')}  "
                      f"incoming={row.get('incoming_found')}  {row.get('error') or ''}")
    print(f"\nCalls used: {total_calls}. Raw responses in {OUT_DIR}, summary in {SUMMARY}")


def parse_time(s: str | None) -> datetime | None:
    if not s:
        return None
    s = s.strip().replace("Z", "+00:00")
    for fmt in ("%Y-%m-%d %H:%M%z", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M%z"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        return None


def report(args) -> None:
    if not SUMMARY.exists():
        sys.exit(f"No summary yet: run 'fetch' first ({SUMMARY}).")
    rows = list(csv.DictReader(SUMMARY.open()))
    if args.date:
        rows = [r for r in rows if r["date"] == args.date]
        print(f"Flights dated {args.date} only ({len(rows)} rows)")
    by_provider: dict[str, list[dict]] = {}
    for r in rows:
        by_provider.setdefault(r["provider"], []).append(r)
    for provider, prs in by_provider.items():
        flights = {(r["flight"], r["date"]) for r in prs}
        found = {(r["flight"], r["date"]) for r in prs if r["found"] == "yes"}
        with_reg = {(r["flight"], r["date"]) for r in prs if r["registration"]}
        with_incoming = {(r["flight"], r["date"]) for r in prs if r["incoming_found"] == "yes"}
        with_gate = {(r["flight"], r["date"]) for r in prs if r["dep_gate"]}
        calls = sum(int(r["calls"] or 0) for r in prs)
        # Accuracy: estimate at t-30m vs actual departure seen in the 'after' run.
        errors = []
        for key in flights:
            est = next((parse_time(r["est_dep"] or r["sched_dep"]) for r in prs
                        if (r["flight"], r["date"]) == key and r["label"] == args.estimate_label), None)
            act = next((parse_time(r["act_dep"]) for r in prs
                        if (r["flight"], r["date"]) == key and r["label"] == args.actual_label and r["act_dep"]), None)
            if est and act:
                errors.append(abs((act - est).total_seconds()) / 60)
        n = len(flights) or 1
        print(f"\n== {provider} ==")
        print(f"flights tested:           {len(flights)}")
        print(f"found:                    {len(found)} ({len(found) * 100 // n}%)")
        print(f"aircraft registration:    {len(with_reg)} ({len(with_reg) * 100 // n}%)")
        print(f"incoming flight found:    {len(with_incoming)} ({len(with_incoming) * 100 // n}%)")
        print(f"gate present:             {len(with_gate)} ({len(with_gate) * 100 // n}%)")
        print(f"calls used:               {calls}")
        for label in sorted({r["label"] for r in prs}):
            lr = [r for r in prs if r["label"] == label]
            reg = sum(1 for r in lr if r["registration"])
            inc = sum(1 for r in lr if r["incoming_found"] == "yes")
            print(f"  at {label:<8} registration {reg}/{len(lr)}, incoming found {inc}/{len(lr)}")
        if errors:
            errors.sort()
            print(f"estimate error at {args.estimate_label} vs actual (minutes): "
                  f"median {errors[len(errors) // 2]:.0f}, max {errors[-1]:.0f}, flights {len(errors)}")
        else:
            print(f"estimate error: needs both a '{args.estimate_label}' and an '{args.actual_label}' run")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="query the APIs for every flight and save the responses")
    f.add_argument("--flights", required=True, help="flights file: 'FLIGHT_NUMBER YYYY-MM-DD' per line")
    f.add_argument("--label", required=True, help="when this run happens, e.g. t-3h, t-30m, after")
    f.add_argument("--providers", nargs="+", default=["aerodatabox", "aviationstack"],
                   choices=["aerodatabox", "aviationstack"])
    f.set_defaults(func=fetch)
    r = sub.add_parser("report", help="summarize coverage, incoming-aircraft rate, accuracy and calls")
    r.add_argument("--estimate-label", default="t-30m")
    r.add_argument("--actual-label", default="after")
    r.add_argument("--date", help="only flights on this date, YYYY-MM-DD")
    r.set_defaults(func=report)
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
