#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

COMPOSE_PROJECT="${COMPOSE_PROJECT_NAME:-okihit}"
COMPOSE=(docker compose -p "$COMPOSE_PROJECT" -f docker-compose.yml -f docker-compose.prod.yml)

if [[ ! -f .env ]]; then
	echo "Missing .env — copy EnvExample and fill secrets first." >&2
	exit 1
fi

# Normalize Windows line endings; fix a prior bug that glued POSTGRES_PASSWORD to HOST_WEB_PORT.
sed -i 's/\r$//' .env
sed -i 's/^HOST_WEB_PORT=\([0-9]*\)POSTGRES_PASSWORD=.*/HOST_WEB_PORT=\1/' .env

_ensure_env_newline() {
	if [[ -s .env ]] && [[ -n "$(tail -c1 .env 2>/dev/null || true)" ]]; then
		printf '\n' >> .env
	fi
}

_set_env_var() {
	local key="$1"
	local value="$2"
	if grep -q "^${key}=" .env 2>/dev/null; then
		sed -i "s|^${key}=.*|${key}=${value}|" .env
	else
		_ensure_env_newline
		printf '%s=%s\n' "$key" "$value" >> .env
	fi
}

# POSTGRES_PASSWORD in .env must match the DB (and DATABASE_URL). Sync on deploy.
set -a
# shellcheck disable=SC1091
source .env 2>/dev/null || true
set +a
PG_PASS="${POSTGRES_PASSWORD:-okihit}"
PG_USER="${POSTGRES_USER:-okihit}"
PG_DB="${POSTGRES_DB:-okihit}"
DOCKER_DB_URL="postgresql+asyncpg://${PG_USER}:${PG_PASS}@postgres:5432/${PG_DB}"
_set_env_var POSTGRES_PASSWORD "$PG_PASS"
_set_env_var DATABASE_URL "$DOCKER_DB_URL"
_set_env_var POSTGRES_USER "$PG_USER"
_set_env_var POSTGRES_DB "$PG_DB"

echo "==> Building OKiHit images..."
"${COMPOSE[@]}" build
echo "==> Starting postgres/redis/tor..."
"${COMPOSE[@]}" up -d postgres redis tor
for _ in $(seq 1 30); do
	if "${COMPOSE[@]}" exec -T postgres pg_isready -U "$PG_USER" -d "$PG_DB" >/dev/null 2>&1; then
		break
	fi
	sleep 2
done
"${COMPOSE[@]}" exec -T postgres psql -U "$PG_USER" -d postgres -c "ALTER USER ${PG_USER} WITH PASSWORD '${PG_PASS}';" >/dev/null

echo "==> Starting OKiHit stack..."
"${COMPOSE[@]}" up -d

echo "==> Waiting for API health..."
for _ in $(seq 1 30); do
	if "${COMPOSE[@]}" exec -T api python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" >/dev/null 2>&1; then
		break
	fi
	sleep 2
done

echo "==> Service status"
"${COMPOSE[@]}" ps

echo "==> Waiting for Tor bootstrap (up to 120s)..."
for i in $(seq 1 60); do
	if "${COMPOSE[@]}" logs --no-color --tail 80 tor 2>/dev/null | grep -q "Bootstrapped 100%"; then
		echo "Tor bootstrapped (${i})"
		break
	fi
	sleep 2
done

echo "==> Registering webhooks (if tokens configured)..."
if "${COMPOSE[@]}" logs --no-color --tail 80 tor 2>/dev/null | grep -q "Bootstrapped 100%" \
	&& timeout 90 "${COMPOSE[@]}" exec -T api env PYTHONPATH=/app python -u scripts/register_webhooks.py; then
	:
else
	echo "Webhook registration timed out or failed."
	echo "Telegram: run from Windows after Tor check OK: .\\scripts\\register-telegram-via-tor.ps1 -SkipTorStart"
fi

DOMAIN="$(grep -E '^APP_DOMAIN=' .env 2>/dev/null | cut -d= -f2- | tr -d '\r\"' || true)"
DOMAIN="${DOMAIN:-example.com}"
echo "Done. Check https://${DOMAIN}/health"
