#!/bin/bash
# Phase 0 scheduled run: fetch flight data with a label; "after" also writes the report
# and removes this run's lines (marked "# TAG") from the crontab.
# Usage: scripts/run_phase0.sh LABEL [FLIGHTS_FILE] [DATE] [TAG]
#   LABEL: t-3h | t-30m | after
set -u
LABEL="$1"
FLIGHTS="${2:-scripts/flights.txt}"
DATE="${3:-}"
TAG="${4:-planeahead-phase0}"
BACKEND="/Users/bao/aeroops-ai/backend"
UV="/Users/bao/.local/bin/uv"
LOG_DIR="$BACKEND/sample_data/phase0"
mkdir -p "$LOG_DIR"
LOG="$LOG_DIR/run_${DATE:+${DATE}_}$LABEL.log"
cd "$BACKEND" || exit 1
{
  echo "=== $(date) fetch --label $LABEL --flights $FLIGHTS"
  "$UV" run --quiet --no-project --with httpx python scripts/compare_flight_apis.py fetch --flights "$FLIGHTS" --label "$LABEL"
  echo "=== exit code $?"
  if [ "$LABEL" = "after" ]; then
    echo "=== $(date) report"
    "$UV" run --quiet --no-project --with httpx python scripts/compare_flight_apis.py report ${DATE:+--date "$DATE"} \
      | tee "$LOG_DIR/report${DATE:+_$DATE}.txt"
    crontab -l 2>/dev/null | grep -v -E "# ${TAG}\$" | crontab -
    echo "=== removed scheduled jobs tagged $TAG"
  fi
} >> "$LOG" 2>&1
