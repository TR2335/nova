#!/usr/bin/env bash
# local-services/status: check what's running
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
cd "$REPO_ROOT"

is_port_open() {
  lsof -i :"$1" -sTCP:LISTEN >/dev/null 2>&1
}

echo "=== Service Status ==="
echo ""

# Infrastructure
echo "Infrastructure:"
for PAIR in "5432:PostgreSQL" "6379:Redis" "5001:WuKongIM-API" "5100:WuKongIM-TCP" "5200:WuKongIM-WS"; do
  PORT="${PAIR%%:*}"
  NAME="${PAIR#*:}"
  if is_port_open "$PORT"; then
    printf "  ✓ %-20s :%s\n" "$NAME" "$PORT"
  else
    printf "  ✗ %-20s :%s\n" "$NAME" "$PORT"
  fi
done

echo ""
echo "Minimum services:"
for PAIR in "8000:nova-api" "8081:nova-ai"; do
  PORT="${PAIR%%:*}"
  NAME="${PAIR#*:}"
  if is_port_open "$PORT"; then
    printf "  ✓ %-20s :%s\n" "$NAME" "$PORT"
  else
    printf "  ✗ %-20s :%s\n" "$NAME" "$PORT"
  fi
done

echo ""
echo "Optional services:"
for PAIR in "18082:nova-rag" "8003:nova-platform" "8004:nova-workflow" "8090:nova-plugin-runtime" "8085:nova-device-control" "5173:nova-web" "5174:nova-widget-js"; do
  PORT="${PAIR%%:*}"
  NAME="${PAIR#*:}"
  if is_port_open "$PORT"; then
    printf "  ✓ %-20s :%s\n" "$NAME" "$PORT"
  else
    printf "  · %-20s :%s (not running)\n" "$NAME" "$PORT"
  fi
done

# Quick health check on API if running
echo ""
if is_port_open 8000; then
  echo "API health:"
  if curl -sf http://localhost:8000/health >/dev/null 2>&1; then
    echo "  ✓ GET /health OK"
  elif curl -sf http://localhost:8000/api/v1/health >/dev/null 2>&1; then
    echo "  ✓ GET /api/v1/health OK"
  else
    echo "  ⚠ Port open but health check failed"
  fi
fi
