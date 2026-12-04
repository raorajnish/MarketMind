#!/usr/bin/env bash
# MarketMind AI — backend end-to-end setup.
# Usage:  bash setup_backend.sh            # install + verify (no server)
#         bash setup_backend.sh --serve     # install + verify + boot the API
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
PY=python3
VENV="$ROOT/.venv"
PORT="${PORT:-8000}"

echo "==> Checking Python..."
if ! command -v $PY >/dev/null; then echo "ERROR: python3 not found"; exit 1; fi
$PY -c "import sys; assert sys.version_info >= (3,12), 'need Python 3.12+'"
echo "    $($PY --version) OK"

echo "==> Creating virtualenv at $VENV ..."
if [ ! -x "$VENV/bin/python" ]; then
  $PY -m venv "$VENV"
else
  echo "    venv exists, reusing"
fi

echo "==> Installing dependencies (backend/requirements.txt) ..."
"$VENV/bin/pip" install -q -r "$ROOT/backend/requirements.txt"
echo "    done"

echo "==> Running test suite ..."
"$VENV/bin/python" -m pytest "$ROOT/backend/tests/" -q
echo "    tests green"

# httpx 0.28.1 crashes on bracketed IPv6 entries (e.g. [::1]) in no_proxy
SANITIZED="$(echo "${no_proxy:-}" | tr ',' '\n' | grep -v '\[' | paste -sd,)"
export no_proxy="$SANITIZED"
export NO_PROXY="$SANITIZED"

if [ "${1:-}" = "--serve" ]; then
  echo "==> Booting API on http://127.0.0.1:$PORT ..."
  cd "$ROOT"
  exec "$VENV/bin/python" -m uvicorn backend.api.main:app --host 127.0.0.1 --port "$PORT"
fi

cat <<EOF

Backend ready. To boot the API later, run:

  cd "$ROOT"
  export no_proxy="\$(echo "\$no_proxy" | tr ',' '\n' | grep -v '\[' | paste -sd,)"
  .venv/bin/python -m uvicorn backend.api.main:app --host 127.0.0.1 --port $PORT

Health check: curl http://127.0.0.1:$PORT/health
Keys: none needed (demo mode) — or add them via the dashboard Settings page.
EOF
