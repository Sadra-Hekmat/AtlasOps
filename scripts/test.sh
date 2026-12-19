#!/usr/bin/env bash
# Runs each Python suite in its own process, because every ParcelFlow service
# uses the same package name ("app").
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

python="python3"
[ -x .venv/bin/python ] && python="$PWD/.venv/bin/python"
export OTEL_TRACES_EXPORTER=none OTEL_METRICS_EXPORTER=none OTEL_LOGS_EXPORTER=none

suites=(
  packages/python/atlasops_observability
  services/api
  demo/parcelflow/gateway
  demo/parcelflow/orders_api
  demo/parcelflow/payments_api
  demo/parcelflow/notification_worker
)
logs="$(mktemp -d)"
trap 'rm -rf "$logs"' EXIT

pids=()
for i in "${!suites[@]}"; do
  (cd "${suites[$i]}" && PYTHONPATH=. "$python" -m pytest -q -o asyncio_mode=auto tests) >"$logs/$i" 2>&1 &
  pids+=("$!")
done

failed=0
for i in "${!suites[@]}"; do
  wait "${pids[$i]}" || failed=1
  echo "== ${suites[$i]}"
  cat "$logs/$i"
done
exit "$failed"
