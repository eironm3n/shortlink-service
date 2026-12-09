#!/usr/bin/env bash
# Generate mixed traffic so the Grafana panels have something to show.
# Mostly redirects (the main use case), some link creation and stats lookups,
# and an occasional unknown code so the error panels are not empty.
set -euo pipefail

BASE="${BASE:-http://localhost:8000}"
DURATION="${DURATION:-60}"

echo "hitting $BASE for ${DURATION}s ..."
end=$((SECONDS + DURATION))
codes=()
i=0

create_link() {
  # code extracted with sed: no Python needed, works in Git Bash
  curl -s -XPOST "$BASE/api/links" \
    -H 'content-type: application/json' \
    -d "{\"target_url\":\"https://example.com/$RANDOM\"}" \
    | sed -nE 's/.*"code":"([^"]+)".*/\1/p' || true
}

while [ "$SECONDS" -lt "$end" ]; do
  i=$((i + 1))

  # one new link every third round
  if [ $((i % 3)) -eq 1 ]; then
    code=$(create_link)
    [ -n "$code" ] && codes+=("$code")
  fi

  if [ "${#codes[@]}" -gt 0 ]; then
    # follow three known codes (307)
    for _ in 1 2 3; do
      curl -s -o /dev/null "$BASE/${codes[$((RANDOM % ${#codes[@]}))]}"
    done
    # look up stats every other round
    [ $((i % 2)) -eq 0 ] && curl -s -o /dev/null "$BASE/api/links/${codes[$((RANDOM % ${#codes[@]}))]}"
  fi

  # an unknown code (404) every fifth round
  [ $((i % 5)) -eq 0 ] && curl -s -o /dev/null "$BASE/doesnotexist$RANDOM"
  curl -s -o /dev/null "$BASE/healthz"

  sleep 0.2
done

echo "done — ${#codes[@]} links created; open Grafana at http://localhost:3000"
