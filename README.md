# OKiHit

Production-first backend for Odnoklassniki, VKontakte, and Telegram bots that create personalized AI songs.

## Architecture

- **OK bot** — order, payment, listen online, share, button to claim MP3 in Telegram
- **VK bot** — order wizard, payment, listen/download links when the song is ready
- **Telegram bot** — full order wizard, payment, MP3 delivery; also accepts `/start claim_*` from OK deep links

## Stack

- FastAPI API and webhooks
- PostgreSQL + SQLAlchemy async + Alembic
- Redis + ARQ worker for automatic generation
- YuMoney / YooKassa payment webhooks with idempotent ledger entries
- YandexGPT for lyrics, Suno V5.5 (GenAPI) for MP3
- OK, VK, and Telegram platform adapters

## Quick start

1. Copy `EnvExample` to `.env` and fill in values.
2. Start PostgreSQL and Redis.
3. Apply migrations: `alembic upgrade head`
4. Run API: `python run.py`
5. Run worker: `arq app.worker.settings.WorkerSettings`

## OK setup

1. Enable group messages in OK group settings and copy `OK_ACCESS_TOKEN`.
2. Set webhook URL in `.env`:
   - `OK_WEBHOOK_URL=https://your-domain.com/ok/callback?secret=YOUR_OK_WEBHOOK_SECRET`
3. Register webhook (once):

```bash
python -c "import asyncio; from app.ok.client import OkApiClient; asyncio.run(OkApiClient().subscribe_webhook())"
```

Required environment values:

- `OK_GROUP_ID`, `OK_ACCESS_TOKEN`, `OK_WEBHOOK_SECRET`, `OK_WEBHOOK_URL`
- `OK_APPLICATION_ID`, `OK_APPLICATION_KEY`, `OK_APPLICATION_SECRET_KEY` (for friends birthdays OAuth)
- `OK_OAUTH_REDIRECT_URL` — must match redirect URI in OK app settings

### Birthday proactive hints

1. User taps **«Дни рождения друзей»** and authorizes OK OAuth once.
2. Daily worker calls `friends.getBirthdays` for active users.
3. If a friend has birthday in next 3 days, bot suggests generating song lyrics.
4. When user writes a congratulation message in chat, parser detects it and offers a free lyrics draft.

## VK setup

1. Create a VK community and enable the bot in community settings.
2. In Callback API settings, set server URL: `https://your-domain.com/vk/callback`
3. Copy `VK_CONFIRMATION_TOKEN`, `VK_SECRET_KEY`, group ID, and community access token into `.env`.

Required environment values:

- `VK_GROUP_ID`, `VK_ACCESS_TOKEN`, `VK_SECRET_KEY`, `VK_CONFIRMATION_TOKEN`

VK sends events to `POST /vk/callback`. After deploy, confirm the server in the VK admin panel (confirmation request returns `VK_CONFIRMATION_TOKEN`).

## Telegram setup

Telegram bot accepts orders directly and also delivers MP3 files from OK orders via claim deep links.

Required environment values:

- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_WEBHOOK_SECRET`
- `TELEGRAM_BOT_USERNAME` (e.g. `your_bot` without `@`)

Webhook URL: `https://your-domain.com/telegram/webhook`

If `api.telegram.org` is unreachable from your network, set `TELEGRAM_PROXY_URL` (e.g. SOCKS proxy) and use `scripts/register-telegram-via-tor.ps1` or `scripts/register_telegram_via_tor.py` to register the webhook.

## Docker

1. Copy `EnvExample` to `.env` and fill in secrets.
2. Install [Docker](https://docs.docker.com/get-docker/) and Docker Compose v2.

In Docker, set `DATABASE_URL` with host `postgres` and `REDIS_URL` with host `redis` (see `EnvExample`). Local runs can use `localhost`.

```bash
docker compose up -d --build
```

If the image build cannot reach PyPI, run `scripts/prepare-docker-wheels.ps1` on the host first, then rebuild.

Services:

| Service | Role |
|---------|------|
| `postgres` | PostgreSQL 16 |
| `redis` | Redis 7 (sessions, ARQ queue) |
| `migrate` | `alembic upgrade head` (runs once) |
| `api` | FastAPI on port 8000 |
| `worker` | ARQ background jobs (generation, cron) |

MP3 files persist in Docker volume `song_storage` (`/app/storage/songs` in containers).

```bash
docker compose ps
docker compose logs -f api worker
docker compose exec api alembic upgrade head
docker compose down
```

Health check: `http://localhost:<HOST_WEB_PORT>/health` (default port in `EnvExample`).

## Production

- Stack: `docker-compose.yml` + `docker-compose.prod.yml` (optional Tor sidecar when Telegram Bot API must go through a proxy).
- Put a reverse proxy (nginx, Caddy, Traefik) in front of the API for HTTPS. Sample configs are in `deploy/`.
- After deploy, register webhooks: `docker compose exec api python scripts/register_webhooks.py` (also runs automatically from `scripts/deploy-vps.sh` when tokens are set).

## Endpoints

- `GET /health` — liveness
- `GET /ready` — database readiness
- `POST /telegram/webhook` — Telegram updates
- `POST /vk/callback` — VK Callback API
- `POST /ok/callback` — OK Bot API webhook
- `POST /payments/yoomoney/notify` — YuMoney webhook
- `GET /pay/{order_id}` — short payment redirect
- `GET /song/{order_id}` — result page
- `GET /admin/*` — admin routes (header `X-Admin-Token`)

## Tests

```bash
python -m compileall app
python -m unittest discover -s tests -p "test_*.py"
```
