#!/usr/bin/env bash
set -euo pipefail

DB_PATH="${1:-/tmp/msp-demo.db}"
PORT="${PORT:-8080}"

rm -f "$DB_PATH"
.venv/bin/msp-command-center init-demo --db "$DB_PATH"

.venv/bin/msp-command-center serve --host 127.0.0.1 --port "$PORT" --db "$DB_PATH" --quiet &
SERVER_PID=$!
trap 'kill "$SERVER_PID" 2>/dev/null || true' EXIT

for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:${PORT}/api/health" >/dev/null 2>&1; then
    break
  fi
  sleep 0.2
done

echo "=== Health Check ==="
curl -fsS "http://127.0.0.1:${PORT}/api/health"
echo ""

echo "=== Executive Markdown Report (acme-fin) ==="
curl -fsS "http://127.0.0.1:${PORT}/api/clients/acme-fin/report?format=md"
