#!/usr/bin/env bash
# Drives the System Atlas demo. Run "traffic" in one terminal and the rest in another.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

gateway="${PARCELFLOW_URL:-http://localhost:8100}"

traffic() {
  local seconds="${1:-600}" sent=0 ok=0 code
  local skus=(atlas-keyboard orbit-mouse nova-monitor pulse-headset)
  echo "Sending about two checkouts per second for ${seconds}s (Ctrl-C to stop)."
  trap 'echo; echo "Sent ${sent} checkouts, ${ok} completed."; exit 0' INT
  while ((SECONDS < seconds)); do
    code="$(curl -s -m 10 -o /dev/null -w '%{http_code}' -X POST "${gateway}/checkout" \
      -H 'Content-Type: application/json' \
      -d "{\"customer_email\":\"demo@example.com\",\"sku\":\"${skus[sent % 4]}\",\"quantity\":1,\"amount\":$((20 + sent % 80))}")" || true
    sent=$((sent + 1))
    if [ "$code" = "200" ]; then ok=$((ok + 1)); fi
    sleep 0.3
  done
  echo "Sent ${sent} checkouts, ${ok} completed."
}

# Recreate one service with new settings, leaving the others running.
restart() { docker compose up -d --no-deps --wait "$@"; }

case "${1:-}" in
  traffic) traffic "${2:-}" ;;
  drift)
    ORDER_LOOKUP_URL=http://orders-api:8101 restart notification-worker
    echo "The notification worker now calls the Orders API, which nobody declared."
    ;;
  incident)
    PAYMENT_FAILURE_RATE=0.5 restart payments-api
    echo "The Payments API now declines half of all payments."
    ;;
  recover)
    restart notification-worker payments-api
    echo "Both services are back to normal. The map clears as old traffic leaves the time window."
    ;;
  *)
    echo "Usage: $0 traffic [seconds] | drift | incident | recover" >&2
    exit 2
    ;;
esac
