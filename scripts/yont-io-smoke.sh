#!/usr/bin/env bash
# Live smoke test for the hosted yont.io demo (public host).
#   scripts/yont-io-smoke.sh https://yont.io
# 1. GET /health/ready must answer 200 with {"status":"ready"} and, when EXPECTED_REVISION (the full
#    git sha) is set, the same "revision": this proves the new image is serving.
# 2. GET / must answer 200 with text/html (the web application is served).
# The portal needs a while after a deploy (image pull, demo data), so each check retries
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
# A single-site pilot also serves the login page. Each registered peer must answer
# the anonymous session check itself before the fleet release can pass.
for site in demo-hes demo-res demo-ges demo-termik demo-bess demo-jes; do
  route="$base/sites/$site/api/v1/session"
  for attempt in $(seq 1 "$attempts"); do
    result="$(curl --silent --output /dev/null --write-out '%{http_code} %{content_type}' \
      --connect-timeout 5 --max-time 10 "$route" || true)"
    [[ "$result" =~ ^401\ application/json ]] && break
    [[ "$attempt" -lt "$attempts" ]] && sleep "$delay"
  done
  if [[ "$result" =~ ^401\ application/json ]]; then
    echo "ok   $site -> protected facility API"
  else
    echo "FAIL $route -> $result (expected 401 application/json)" >&2
    failed=1
  fi
done
# The producer records the oldest accepted source time across all six facility APIs.
# The fleet health endpoint answers 503 during warm-up or after a minute without receipts.
fleet_ok=0
for attempt in $(seq 1 "$attempts"); do
  if body="$(curl --fail --silent --connect-timeout 5 --max-time 10 "$base/health/fleet")" \
    && [[ "$body" =~ \"status\"\ *:\ *\"ready\" && "$body" =~ \"source_time\"\ *:\ *[1-9][0-9]* ]]; then
    echo "ok   $base/health/fleet -> current receipts from all facilities"
    fleet_ok=1
    break
  fi
  [[ "$attempt" -lt "$attempts" ]] && sleep "$delay"
done
if [[ "$fleet_ok" != 1 ]]; then
  echo "FAIL $base/health/fleet -> no current fleet receipts" >&2
  failed=1
fi

dashboard="$base/hydro-observe/d/yont-io-hydro-ml/hydro-model-monitoring"
status="$(curl --silent --output /dev/null --write-out '%{http_code}' --max-time 10 "$dashboard" || true)"
if [[ "$status" != 401 ]]; then
  echo "FAIL $dashboard -> $status (expected yont.io session check)" >&2
  failed=1
fi
# This probes the Grafana dashboard and its own Prometheus datasource, through to real worker timestamps.
hydro_ok=0
for attempt in $(seq 1 "$attempts"); do
  if body="$(curl --fail --silent --connect-timeout 5 --max-time 10 "$base/health/hydro-monitor")" \
    && [[ "$body" =~ \"status\"\ *:\ *\"ready\" && "$body" =~ \"cases\"\ *:\ *17([,}]) ]] \
    && [[ "$body" =~ \"first_out_schema\"\ *:\ *2([,}]) && "$body" =~ \"first_out_version\"\ *:\ *\"hydro-stream-v2-[0-9a-f]{64}\" ]]; then
    echo "ok   $base/health/hydro-monitor -> 17 recent cases and the active C16 v2 rule through Grafana and Prometheus"
    hydro_ok=1
    break
  fi
  [[ "$attempt" -lt "$attempts" ]] && sleep "$delay"
done
if [[ "$hydro_ok" != 1 ]]; then
  echo "FAIL $base/health/hydro-monitor -> dashboard or recent model evidence unavailable" >&2
  failed=1
fi

dashboard="$base/cfb-observe/d/yont-io-cfb-ml/cfb-model-monitoring"
status="$(curl --silent --output /dev/null --write-out '%{http_code}' --max-time 10 "$dashboard" || true)"
if [[ "$status" != 401 ]]; then
  echo "FAIL $dashboard -> $status (expected yont.io equipment access check)" >&2
  failed=1
fi
for attempt in $(seq 1 "$attempts"); do
  if body="$(curl --fail --silent --connect-timeout 5 --max-time 10 "$base/health/cfb-monitor")" \
    && python3 -c 'import json,sys; h=json.load(sys.stdin); sys.exit(not(h["status"]=="ready" and h["source"]=="synthetic/cfb" and h["cases"]==12 and h["channels"]>0 and h["source_signal_groups"]==62 and h["intermittent_channels"]>0 and h["recently_scored_cases"]>0 and h["clustered_models"]+h["rule_checks"]==12 and len(h["release_sha256"])==64))' <<< "$body"; then
    echo "ok   $base/health/cfb-monitor -> 12 current Events releases and their synthetic channels through Grafana"
    exit "$failed"
  fi
  [[ "$attempt" -lt "$attempts" ]] && sleep "$delay"
done
echo "FAIL $base/health/cfb-monitor -> missing dashboard, tag or current Events release" >&2
exit 1
