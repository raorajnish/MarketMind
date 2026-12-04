#!/usr/bin/env bash
# End-to-end demo: boot the API, submit the VedaGlow brief, wait for completion.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"   # backend/
REPO="$(cd "$ROOT/.." && pwd)"             # campaign-engine/
PY="$ROOT/.venv/bin/python"
PORT="${PORT:-8000}"

cd "$REPO"
"$PY" -m uvicorn backend.api.main:app --host 127.0.0.1 --port "$PORT" \
  > /tmp/campaign-demo-server.log 2>&1 &
SRV=$!
trap 'kill $SRV 2>/dev/null || true' EXIT

echo "waiting for API on :$PORT ..."
for _ in $(seq 1 40); do
  curl -sf "http://127.0.0.1:$PORT/health" >/dev/null && break
  sleep 0.5
done

RESP=$(curl -s -X POST "http://127.0.0.1:$PORT/api/campaigns" \
  -H 'Content-Type: application/json' \
  -d '{"product_name":"VedaGlow Kumkumadi Face Oil",
       "description":"Ayurvedic luxury kumkumadi face oil for radiant skin, D2C launch",
       "target_audience":"Women 25-44, premium skincare buyers",
       "tone_hints":"calm, ritualistic, luxurious",
       "launch_window":"2026-10-20"}')
RUN_ID=$(echo "$RESP" | "$PY" -c "import sys,json; print(json.load(sys.stdin)['run_id'])")
echo "RUN_ID=$RUN_ID"

for _ in $(seq 1 90); do
  ST=$(curl -s "http://127.0.0.1:$PORT/api/campaigns/$RUN_ID" \
    | "$PY" -c "import sys,json; print(json.load(sys.stdin)['status'])")
  echo "status=$ST"
  if [ "$ST" = "completed" ]; then break; fi
  if [ "$ST" = "failed" ]; then echo "RUN FAILED — see /tmp/campaign-demo-server.log"; exit 1; fi
  sleep 1
done

echo "OK — snapshot: http://127.0.0.1:$PORT/api/campaigns/$RUN_ID"
echo "OK — events:   http://127.0.0.1:$PORT/api/campaigns/$RUN_ID/events"
