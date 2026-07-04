#!/usr/bin/env bash
# Run on the server from the app root: bash scripts/diagnose-telegram-on-server.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
COMPOSE=(docker compose -f docker-compose.yml -f docker-compose.prod.yml)
ENV="${ROOT}/.env"

read_env() {
	grep -E "^${1}=" "$ENV" 2>/dev/null | head -1 | cut -d= -f2- | tr -d '\r' || true
}

APP_BASE="$(read_env APP_BASE_URL)"
if [[ -z "$APP_BASE" ]]; then
	echo "APP_BASE_URL is missing in $ENV" >&2
	exit 1
fi
APP_BASE="${APP_BASE%/}"

echo "==> Health"
curl -sk --max-time 10 "${APP_BASE}/health" || echo FAIL
echo

echo "==> TELEGRAM_* in .env (secrets masked)"
for key in TELEGRAM_BOT_TOKEN TELEGRAM_WEBHOOK_SECRET TELEGRAM_BOT_USERNAME TELEGRAM_PROXY_URL; do
	val="$(read_env "$key")"
	if [[ -z "$val" ]]; then
		echo "$key=(empty)"
	else
		echo "$key=len:${#val}"
	fi
done

TG="$(read_env TELEGRAM_BOT_TOKEN)"
SEC="$(read_env TELEGRAM_WEBHOOK_SECRET)"

echo "==> Outbound api.telegram.org from API container (no proxy)"
"${COMPOSE[@]}" exec -T api curl -s --max-time 15 -o /dev/null -w "HTTP %{http_code}\n" "https://api.telegram.org" || echo FAIL

if [[ -n "$(read_env TELEGRAM_PROXY_URL)" ]]; then
	echo "==> TELEGRAM_PROXY_URL is set in .env — bot replies use proxy"
else
	echo "==> TELEGRAM_PROXY_URL is empty — if outbound fails above, set proxy in .env"
fi

echo "==> getWebhookInfo"
if [[ -n "$TG" ]]; then
	"${COMPOSE[@]}" exec -T api curl -s --max-time 15 "https://api.telegram.org/bot${TG}/getWebhookInfo" || echo FAIL
	echo
fi

echo "==> Test webhook POST (with secret header if configured)"
payload='{"update_id":0,"message":{"message_id":1,"from":{"id":1,"first_name":"Test"},"chat":{"id":1,"type":"private"},"text":"/start"}}'
if [[ -n "$SEC" ]]; then
	curl -sk --max-time 10 -X POST "${APP_BASE}/telegram/webhook" \
		-H "Content-Type: application/json" \
		-H "X-Telegram-Bot-Api-Secret-Token: ${SEC}" \
		-d "$payload" -w "\nHTTP %{http_code}\n" || true
else
	curl -sk --max-time 10 -X POST "${APP_BASE}/telegram/webhook" \
		-H "Content-Type: application/json" \
		-d "$payload" -w "\nHTTP %{http_code}\n" || true
fi

echo "==> Last API log lines"
"${COMPOSE[@]}" logs --no-color --tail 40 api 2>&1
