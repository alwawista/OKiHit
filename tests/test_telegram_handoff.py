import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from app.core.deliveries import (
    claim_order_for_telegram,
    ensure_telegram_claim_token,
    is_claim_expired,
    parse_claim_start_payload,
)
from app.ok.messages import (
    build_order_telegram_start_payload,
    build_ok_song_ready_keyboard,
    build_ok_song_ready_message,
    build_telegram_claim_link,
)
from app.telegram.webhook import (
    MSG_ALREADY_CLAIMED,
    MSG_EXPIRED,
    MSG_SUCCESS,
    _extract_start_payload,
    process_telegram_update,
)
from app.telegram.adapter import TelegramNotifier


class ParseOkPayloadTests(unittest.TestCase):
    def test_parses_valid_payload(self) -> None:
        self.assertEqual(
            parse_claim_start_payload("claim_abcDEF123_-xyz789"),
            "abcDEF123_-xyz789",
        )

    def test_rejects_invalid_payload(self) -> None:
        self.assertIsNone(parse_claim_start_payload("tg_123"))
        self.assertIsNone(parse_claim_start_payload("ok_123"))
        self.assertIsNone(parse_claim_start_payload("start"))


class StartPayloadExtractionTests(unittest.TestCase):
    def test_extracts_payload_from_start_command(self) -> None:
        self.assertEqual(
            _extract_start_payload("/start claim_abcDEF123_-xyz789"),
            "claim_abcDEF123_-xyz789",
        )

    def test_returns_none_without_payload(self) -> None:
        self.assertIsNone(_extract_start_payload("/start"))
        self.assertIsNone(_extract_start_payload("hello"))


class TelegramDeepLinkTests(unittest.TestCase):
    def setUp(self) -> None:
        from tests.test_env import configure_test_settings

        os.environ["TELEGRAM_BOT_USERNAME"] = "MySongBot"
        configure_test_settings()

    def test_builds_start_payload(self) -> None:
        order = SimpleNamespace(
            telegram_claim_token="fixed_token_123456789",
            telegram_claim_expires_at=None,
        )
        self.assertEqual(build_order_telegram_start_payload(order), "claim_fixed_token_123456789")

    def test_builds_claim_link(self) -> None:
        order = SimpleNamespace(
            telegram_claim_token="fixed_token_123456789",
            telegram_claim_expires_at=None,
        )
        link = build_telegram_claim_link(order)  # type: ignore[arg-type]
        self.assertEqual(link, "https://t.me/MySongBot?start=claim_fixed_token_123456789")


class OkSongReadyMessageTests(unittest.TestCase):
    def setUp(self) -> None:
        from tests.test_env import configure_test_settings

        os.environ["APP_BASE_URL"] = "https://example.com"
        os.environ["TELEGRAM_BOT_USERNAME"] = "MySongBot"
        configure_test_settings()

    def test_message_contains_listen_and_telegram_links(self) -> None:
        order = SimpleNamespace(
            id="00000000-0000-0000-0000-000000000001",
            song_title="Для Кати",
            lyrics="Катя, ты светишь ярче всех звёзд",
            result_url="https://example.com/song/1",
            source_provider_user_id="777",
            telegram_claim_token="fixed_token_123456789",
            telegram_claim_expires_at=None,
        )
        message = build_ok_song_ready_message(order)
        keyboard = build_ok_song_ready_keyboard(order)
        self.assertIn("Для Кати", message)
        self.assertNotIn("«", message)
        self.assertEqual(
            keyboard["keyboard"]["buttons"][0][0]["url"],
            "https://example.com/song/1",
        )
        self.assertEqual(
            keyboard["keyboard"]["buttons"][1][0]["url"],
            "https://t.me/MySongBot?start=claim_fixed_token_123456789",
        )


class ClaimOrderTests(unittest.IsolatedAsyncioTestCase):
    async def test_ensure_claim_token_sets_ttl(self) -> None:
        order = SimpleNamespace(telegram_claim_token=None, telegram_claim_expires_at=None)
        token = ensure_telegram_claim_token(order)  # type: ignore[arg-type]
        self.assertTrue(token)
        self.assertEqual(order.telegram_claim_token, token)
        self.assertIsNotNone(order.telegram_claim_expires_at)

    async def test_claim_expiration(self) -> None:
        expired = SimpleNamespace(
            telegram_claim_expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)
        )
        active = SimpleNamespace(
            telegram_claim_expires_at=datetime.now(timezone.utc) + timedelta(days=1)
        )
        self.assertTrue(is_claim_expired(expired))  # type: ignore[arg-type]
        self.assertFalse(is_claim_expired(active))  # type: ignore[arg-type]

    async def test_claim_marks_order_once(self) -> None:
        order = SimpleNamespace(telegram_claimed_at=None)
        session = AsyncMock()
        session.flush = AsyncMock()

        first = await claim_order_for_telegram(session, order=order)  # type: ignore[arg-type]
        self.assertTrue(first)
        self.assertIsNotNone(order.telegram_claimed_at)

        second = await claim_order_for_telegram(session, order=order)  # type: ignore[arg-type]
        self.assertFalse(second)


class TelegramWebhookHandlerTests(unittest.IsolatedAsyncioTestCase):
    async def test_start_without_payload_shows_menu(self) -> None:
        session = AsyncMock()
        session.commit = AsyncMock()
        client = AsyncMock()
        client.send_message = AsyncMock()

        with (
            patch("app.telegram.adapter.TelegramApiClient", return_value=client),
            patch(
                "app.telegram.webhook.resolve_telegram_user",
                new=AsyncMock(return_value=(SimpleNamespace(), False)),
            ),
            patch("app.telegram.handlers.clear_session", new=AsyncMock()),
            patch("app.telegram.handlers.get_session", new=AsyncMock(return_value={})),
        ):
            await process_telegram_update(
                session,
                {"message": {"chat": {"id": 1}, "from": {"id": 42}, "text": "/start"}},
            )

        client.send_message.assert_awaited()
        self.assertIn("OKiHit", client.send_message.await_args.kwargs["text"])
        session.commit.assert_awaited_once()

    async def test_rejects_already_claimed_order(self) -> None:
        session = AsyncMock()
        order = SimpleNamespace(
            id="order-1",
            source_provider="ok",
            source_provider_user_id="777",
            telegram_claimed_at=datetime.now(timezone.utc),
            mp3_path="/tmp/song.mp3",
            song_title="Хит",
        )
        client = AsyncMock()
        client.send_message = AsyncMock()

        with (
            patch("app.telegram.webhook.TelegramApiClient", return_value=client),
            patch(
                "app.telegram.webhook.get_ready_order_by_claim_token",
                new=AsyncMock(return_value=order),
            ),
        ):
            await process_telegram_update(
                session,
                {
                    "message": {
                        "chat": {"id": 10},
                        "from": {"id": 99, "first_name": "Ivan"},
                        "text": "/start claim_fixed_token_123456789",
                    }
                },
            )

        client.send_message.assert_awaited_once_with(chat_id=10, text=MSG_ALREADY_CLAIMED)

    async def test_sends_mp3_on_first_claim(self) -> None:
        session = AsyncMock()
        session.commit = AsyncMock()
        order = SimpleNamespace(
            id="order-2",
            source_provider="ok",
            source_provider_user_id="777",
            telegram_claimed_at=None,
            mp3_path="/tmp/song.mp3",
            song_title="День рождения",
        )
        client = AsyncMock()
        client.send_message = AsyncMock()
        client.send_audio = AsyncMock()

        with (
            patch("app.telegram.webhook.TelegramApiClient", return_value=client),
            patch(
                "app.telegram.webhook.get_ready_order_by_claim_token",
                new=AsyncMock(return_value=order),
            ),
            patch(
                "app.telegram.webhook.resolve_telegram_user",
                new=AsyncMock(return_value=(SimpleNamespace(), False)),
            ),
            patch("app.telegram.webhook.audit", new=AsyncMock()),
        ):
            await process_telegram_update(
                session,
                {
                    "message": {
                        "chat": {"id": 20},
                        "from": {"id": 88, "first_name": "Anna"},
                        "text": "/start claim_fixed_token_123456789",
                    }
                },
            )

        client.send_audio.assert_awaited_once()
        kwargs = client.send_audio.await_args.kwargs
        self.assertEqual(kwargs["chat_id"], 20)
        self.assertEqual(kwargs["file_path"], "/tmp/song.mp3")
        self.assertEqual(kwargs["caption"], MSG_SUCCESS)
        session.commit.assert_awaited_once()

    async def test_rejects_expired_claim(self) -> None:
        session = AsyncMock()
        order = SimpleNamespace(
            id="order-3",
            source_provider="ok",
            source_provider_user_id="777",
            telegram_claimed_at=None,
            telegram_claim_expires_at=datetime.now(timezone.utc) - timedelta(days=1),
            mp3_path="/tmp/song.mp3",
            song_title="Хит",
        )
        client = AsyncMock()
        client.send_message = AsyncMock()

        with (
            patch("app.telegram.webhook.TelegramApiClient", return_value=client),
            patch(
                "app.telegram.webhook.get_ready_order_by_claim_token",
                new=AsyncMock(return_value=order),
            ),
        ):
            await process_telegram_update(
                session,
                {
                    "message": {
                        "chat": {"id": 30},
                        "from": {"id": 88, "first_name": "Anna"},
                        "text": "/start claim_fixed_token_123456789",
                    }
                },
            )

        client.send_message.assert_awaited_once_with(chat_id=30, text=MSG_EXPIRED)


class TelegramSongDeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_send_song_ready_sends_mp3_file(self) -> None:
        from tests.test_env import configure_test_settings

        configure_test_settings()
        order_id = uuid4()
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
            tmp.write(b"ID3fake")
            mp3_path = tmp.name

        db_order = SimpleNamespace(
            id=order_id,
            source_provider_user_id="12345",
            song_title="День рождения",
            mp3_path=mp3_path,
            result_url="https://example.com/song/1",
        )
        db_session = AsyncMock()
        db_session.get = AsyncMock(return_value=db_order)
        db_session.commit = AsyncMock()
        client = AsyncMock()
        client.send_message = AsyncMock()
        client.send_audio = AsyncMock()

        class SessionContext:
            async def __aenter__(self):
                return db_session

            async def __aexit__(self, exc_type, exc, tb):
                return False

        class SessionMaker:
            def __call__(self):
                return SessionContext()

        try:
            with (
                patch("app.telegram.adapter.get_session_maker", return_value=SessionMaker()),
                patch("app.telegram.adapter.TelegramApiClient", return_value=client),
            ):
                await TelegramNotifier.send_song_ready(db_order)  # type: ignore[arg-type]
        finally:
            os.unlink(mp3_path)

        client.send_audio.assert_awaited_once()
        kwargs = client.send_audio.await_args.kwargs
        self.assertEqual(kwargs["chat_id"], "12345")
        self.assertEqual(kwargs["file_path"], mp3_path)
        self.assertEqual(kwargs["title"], "День рождения")


if __name__ == "__main__":
    unittest.main()
