#!/usr/bin/env bash
# Checks a running stack end to end: dashboard -> API -> checkout -> telemetry -> topology.
set -euo pipefail

gateway="${PARCELFLOW_URL:-http://localhost:8100}"
web="${ATLASOPS_WEB_URL:-http://localhost:3000}"
prometheus="${PROMETHEUS_URL:-http://localhost:9090}"
tempo="${TEMPO_URL:-http://localhost:3200}"

fail() {
  echo "FAILED: $1" >&2
  # Show the reason on the GitHub Actions summary page.
  if [ -n "${GITHUB_ACTIONS:-}" ]; then echo "::error title=Smoke test::$1"; fi
  exit 1
}

# retry <seconds> <description> <command...>
retry() {
  local deadline=$((SECONDS + $1)) description="$2"
  shift 2
  until "$@"; do
    if ((SECONDS >= deadline)); then
      fail "$description"
    fi
    sleep 2
  done
  echo "ok: ${description}"
}

healthy() { curl -fsS -m 5 "$1" >/dev/null 2>&1; }
has_trace_id() { curl -fsS -m 5 "${web}/api/v1/health" 2>/dev/null | grep -Eq '"trace_id":"[0-9a-f]{32}"'; }

body="$(mktemp)"
trap 'rm -f "$body"' EXIT
trace_id=""

# Declines (402) are simulated on purpose, so try again; anything else is a real failure.
checkout() {
  local code
  code="$(curl -sS -m 15 -o "$body" -w '%{http_code}' -X POST "${gateway}/checkout" \
    -H 'Content-Type: application/json' \
    -d '{"customer_email":"smoke-test@example.com","sku":"atlas-keyboard","quantity":1,"amount":149.00}')" || code=000
  case "$code" in
    200) trace_id="$(sed -E 's/.*"trace_id":"([0-9a-f]+)".*/\1/' "$body")" ;;
    402) return 1 ;;
    *) fail "checkout returned HTTP ${code}: $(cat "$body")" ;;
  esac
}

metric_exists() {
  curl -fsS -m 5 -G "${prometheus}/api/v1/query" \
    --data-urlencode 'query=http_server_request_duration_seconds_count{service_name="parcelflow-gateway"}' 2>/dev/null |
    grep -q '"value"'
}
# The trace must cross the queue: the worker's span belongs to the checkout's trace.
trace_reaches_worker() {
  curl -fsS -m 5 "${tempo}/api/traces/${trace_id}" 2>/dev/null | grep -q 'parcelflow-notification-worker'
}

# Gateway -> Orders must be confirmed by the traffic this script just sent.
topology_is_live() {
  curl -fsS -m 5 "${web}/api/v1/topology?window_minutes=5" 2>/dev/null | python3 -c '
import json, sys
topology = json.load(sys.stdin)
names = {node["id"]: node["telemetry_name"] for node in topology["nodes"]}
confirmed = {(names[e["source"]], names[e["target"]]) for e in topology["edges"] if e["status"] == "confirmed"}
sys.exit(("parcelflow-gateway", "parcelflow-orders-api") not in confirmed)' 2>/dev/null
}

retry 60 "gateway is healthy" healthy "${gateway}/health"
retry 60 "dashboard reaches the API and gets a trace ID" has_trace_id
retry 60 "checkout completes" checkout
retry 60 "checkout trace reaches the notification worker" trace_reaches_worker
retry 60 "HTTP metrics are in Prometheus" metric_exists
retry 60 "live topology confirms the checkout path" topology_is_live
echo "Smoke test passed."
