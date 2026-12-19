#!/usr/bin/env bash
set -euo pipefail

base_url="${PARCELFLOW_URL:-http://localhost:8100}"

echo "Waiting for ParcelFlow gateway at ${base_url}..."
ready=false
for _ in $(seq 1 30); do
  if curl -fsS "${base_url}/health" >/dev/null; then
    ready=true
    break
  fi
  sleep 2
done

if [ "$ready" != "true" ]; then
  echo "ParcelFlow gateway did not become ready." >&2
  exit 1
fi

curl -fsS -X POST "${base_url}/checkout" \
  -H 'Content-Type: application/json' \
  -d '{"customer_email":"smoke-test@example.com","sku":"atlas-keyboard","quantity":1,"amount":149.00}'

echo
echo "Smoke test completed. A configured failure rate can intentionally make some requests return HTTP 402."
