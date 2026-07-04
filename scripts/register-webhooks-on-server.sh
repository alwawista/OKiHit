#!/usr/bin/env bash
# Run on the server from the app root (after deploy).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
COMPOSE=(docker compose -f docker-compose.yml -f docker-compose.prod.yml)

SCRIPT=scripts/register_webhooks.py
if [[ ! -f "$SCRIPT" ]]; then
	echo "Missing $SCRIPT" >&2
	exit 1
fi

if ! "${COMPOSE[@]}" ps --status running --services 2>/dev/null | grep -qx api; then
	echo "API service is not running" >&2
	"${COMPOSE[@]}" ps
	exit 1
fi

echo "==> Register webhooks (timeout 45s)..."
timeout 45 "${COMPOSE[@]}" exec -T api env PYTHONPATH=/app python -u scripts/register_webhooks.py
