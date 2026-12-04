#!/usr/bin/env bash
# MarketMind AI — frontend end-to-end setup.
# Usage:  bash setup_frontend.sh           # install + production build
#         bash setup_frontend.sh --dev      # install + start dev server (hot reload)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/frontend" && pwd)"
API_URL="${VITE_API_URL:-http://localhost:8000}"

echo "==> Checking Node..."
if ! command -v node >/dev/null; then echo "ERROR: node not found (need 20+)"; exit 1; fi
node -e "const m=process.versions.node.split('.'); if(+m[0]<20){console.error('need Node 20+');process.exit(1)}"
echo "    $(node --version) OK"

echo "==> Installing dependencies (npm install) ..."
cd "$ROOT"
npm install --no-audit --no-fund
echo "    done"

if [ "${1:-}" = "--dev" ]; then
  echo "==> Starting dev server (API: $API_URL) ..."
  echo "    Open http://localhost:5173"
  VITE_API_URL="$API_URL" npm run dev
  exit 0
fi

echo "==> Production build ..."
npm run build
echo "    dist/ built"

cat <<EOF

Frontend ready. Serve frontend/dist/ with any static server, or run dev mode:

  cd "$ROOT"
  VITE_API_URL="$API_URL" npm run dev     # -> http://localhost:5173

If the backend runs on a different host/port:
  VITE_API_URL=http://<host>:8000 bash setup_frontend.sh --dev
EOF
