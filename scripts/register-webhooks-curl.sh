#!/usr/bin/env bash
# Register webhooks from the host (reads APP_BASE_URL and tokens from .env).
set -eu

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${1:-${ROOT}/.env}"
if [[ ! -f "$ENV_FILE" ]]; then
	echo "Missing $ENV_FILE" >&2
	exit 1
fi

read_env() {
	local key="$1"
	grep -E "^${key}=" "$ENV_FILE" | head -1 | cut -d= -f2- | tr -d '\r' | sed 's/^[[:space:]]*//;s/[[:space:]]*$//'
}

APP_BASE="$(read_env APP_BASE_URL)"
if [[ -z "$APP_BASE" ]]; then
	echo "APP_BASE_URL is missing in $ENV_FILE" >&2
	exit 1
fi
APP_BASE="${APP_BASE%/}"

TELEGRAM_BOT_TOKEN="$(read_env TELEGRAM_BOT_TOKEN)"
TELEGRAM_WEBHOOK_SECRET="$(read_env TELEGRAM_WEBHOOK_SECRET)"
OK_ACCESS_TOKEN="$(read_env OK_ACCESS_TOKEN)"
OK_WEBHOOK_URL="$(read_env OK_WEBHOOK_URL)"

echo "==> Telegram"
if [[ -z "$TELEGRAM_BOT_TOKEN" ]]; then
	echo "skipped: TELEGRAM_BOT_TOKEN empty"
else
	SECRET_JSON=""
	if [[ -n "$TELEGRAM_WEBHOOK_SECRET" ]]; then
		SECRET_JSON=", \"secret_token\": \"${TELEGRAM_WEBHOOK_SECRET}\""
	fi
	curl -fsS --max-time 20 "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/setWebhook" \
		-H "Content-Type: application/json" \
		-d "{\"url\": \"${APP_BASE}/telegram/webhook\"${SECRET_JSON}}"
	echo
fi

echo "==> OK"
if [[ -z "$OK_ACCESS_TOKEN" || -z "$OK_WEBHOOK_URL" ]]; then
	echo "skipped: OK_ACCESS_TOKEN or OK_WEBHOOK_URL empty"
else
	curl -fsS --max-time 20 -X POST "https://api.ok.ru/graph/me/subscribe?access_token=${OK_ACCESS_TOKEN}" \
		-H "Content-Type: application/json;charset=utf-8" \
		-d "{\"url\": \"${OK_WEBHOOK_URL}\"}"
	echo
fi

echo "done"
