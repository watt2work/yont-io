#!/usr/bin/env bash
# Live smoke test for the self-hosted yont.io site.
#   scripts/yont-io-smoke.sh http://127.0.0.1:8080
# 1. GET /health/ready must answer 200 with {"status":"ready"} and, when EXPECTED_REVISION (the full
#    git sha) is set, the same "revision": this proves the new image is serving.
# 2. GET / must answer 200 with text/html (the web application is served).
# The portal needs a while after a deploy (image pull, initialization), so each check retries
# (SMOKE_ATTEMPTS x SMOKE_DELAY seconds).
set -euo pipefail

base="${1:?usage: yont-io-smoke.sh <https://host>}"
base="${base%/}"
attempts="${SMOKE_ATTEMPTS:-60}"
delay="${SMOKE_DELAY:-10}"
expected="${EXPECTED_REVISION:-}"
failed=0

status="000"
body=""
revision=""
ready_ok=0
for attempt in $(seq 1 "$attempts"); do
  out="$(mktemp)"
  status="$(curl --silent --output "$out" --write-out '%{http_code}' \
    --connect-timeout 5 --max-time 20 "${base}/health/ready" || true)"
  body="$(cat "$out")"
  rm -f "$out"
  revision="$(printf '%s' "$body" | sed -n 's/.*"revision" *: *"\([^"]*\)".*/\1/p')"
  if [[ "$status" == "200" && "$body" =~ \"status\"\ *:\ *\"ready\" ]] \
    && [[ -z "$expected" || "$revision" == "$expected" ]]; then
    ready_ok=1
    break
  fi
  [[ "$attempt" -lt "$attempts" ]] && sleep "$delay"
done
if [[ "$ready_ok" -eq 1 ]]; then
  echo "ok   ${base}/health/ready -> 200 ready, revision ${revision:-n/a}"
else
  echo "FAIL ${base}/health/ready -> ${status}, revision '${revision:-none}' (expected 200 ready, revision '${expected:-any}')" >&2
  failed=1
fi

result=""
index_ok=0
for attempt in $(seq 1 "$attempts"); do
  result="$(curl --silent --output /dev/null --write-out '%{http_code} %{content_type}' \
    --connect-timeout 5 --max-time 20 "${base}/" || true)"
  if [[ "$result" =~ ^200\ text/html ]]; then
    index_ok=1
    break
  fi
  [[ "$attempt" -lt "$attempts" ]] && sleep "$delay"
done
if [[ "$index_ok" -eq 1 ]]; then
  echo "ok   ${base}/ -> 200 text/html"
else
  echo "FAIL ${base}/ -> ${result} (expected 200 text/html)" >&2
  failed=1
fi
if [[ ! "$body" =~ \"distribution\"[[:space:]]*:[[:space:]]*\"site\" ]]; then
  echo "FAIL expected a site installation" >&2
  failed=1
fi
if ! curl -fsS --max-time 10 "$base/api/v1/session/providers" | grep -Eq '"synthetic"[[:space:]]*:[[:space:]]*false'; then
  echo "FAIL expected synthetic=false" >&2
  failed=1
fi
for route in /hydro-observe/ /cfb-observe/ /santralpilot/c01 /case-images/C01.webp /health/hydro-monitor /health/cfb-monitor /health/fleet; do
  expected_status=410
  if [[ "$route" == /health/* ]]; then expected_status=404; fi
  status="$(curl --silent --output /dev/null --write-out '%{http_code}' --max-time 10 "$base$route" || true)"
  if [[ "$status" != "$expected_status" ]]; then
    echo "FAIL $route -> $status (expected $expected_status)" >&2
    failed=1
  fi
done
exit "$failed"
