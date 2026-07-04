import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.ok.client import OkApiClient
from app.ok.handlers import parse_callback_payload
from app.ok.messages import (
    build_ok_song_ready_keyboard,
    build_ok_song_ready_message,
    build_telegram_claim_link,
)
from app.ok.webhook import verify_ok_webhook


class OkUserIdTests(unittest.TestCase):
    def test_normalize_user_id(self) -> None:
        self.assertEqual(OkApiClient.normalize_user_id("user:12345"), "12345")
        self.assertEqual(OkApiClient.normalize_user_id("12345"), "12345")

    def test_format_user_id(self) -> None:
        self.assertEqual(OkApiClient.format_user_id("12345"), "user:12345")
        self.assertEqual(OkApiClient.format_user_id("user:12345"), "user:12345")


class OkPayloadTests(unittest.TestCase):
    def test_parse_json_payload(self) -> None:
        self.assertEqual(parse_callback_payload('{"cmd":"record"}'), {"cmd": "record"})

    def test_parse_plain_payload(self) -> None:
        self.assertEqual(parse_callback_payload("start"), {"cmd": "start"})


class OkSongReadyTests(unittest.TestCase):
    def setUp(self) -> None:
        from tests.test_env import configure_test_settings

        os.environ["APP_BASE_URL"] = "https://example.com"
        os.environ["TELEGRAM_BOT_USERNAME"] = "MySongBot"
        configure_test_settings()

    def test_message_has_no_lyrics_fragment(self) -> None:
        order = SimpleNamespace(
            id="00000000-0000-0000-0000-000000000001",
            song_title="Для Кати",
            lyrics="Катя, ты светишь",
            result_url="https://example.com/song/1",
            source_provider_user_id="777",
        )
        message = build_ok_song_ready_message(order)
        self.assertIn("Для Кати", message)
        self.assertNotIn("«", message)
        self.assertNotIn("t.me", message)

    def test_keyboard_has_listen_and_telegram_links(self) -> None:
        order = SimpleNamespace(
            id="00000000-0000-0000-0000-000000000001",
            song_title="Для Кати",
            result_url="https://example.com/song/1",
            source_provider_user_id="777",
            telegram_claim_token="fixed_token_123456789",
            telegram_claim_expires_at=None,
        )
        keyboard = build_ok_song_ready_keyboard(order)
        buttons = keyboard["keyboard"]["buttons"]
        self.assertEqual(buttons[0][0]["url"], "https://example.com/song/1")
        self.assertEqual(
            buttons[1][0]["url"],
            build_telegram_claim_link(order),  # type: ignore[arg-type]
        )


class OkWebhookSecretTests(unittest.TestCase):
    def setUp(self) -> None:
        from tests.test_env import configure_test_settings

        os.environ["OK_WEBHOOK_SECRET"] = "topsecret"
        configure_test_settings()

    def test_verify_secret(self) -> None:
        self.assertTrue(verify_ok_webhook("topsecret"))
        self.assertFalse(verify_ok_webhook("wrong"))


class OkNotifierTests(unittest.IsolatedAsyncioTestCase):
    async def test_send_song_ready_calls_api(self) -> None:
        from app.ok.adapter import OkNotifier

        order = SimpleNamespace(
            id="00000000-0000-0000-0000-000000000001",
            song_title="Для Кати",
            result_url="https://example.com/song/1",
            source_provider_user_id="777",
            telegram_claim_token="fixed_token_123456789",
            telegram_claim_expires_at=None,
        )
        client = AsyncMock()
        client.send_message_to_user = AsyncMock()
        db_session = AsyncMock()
        db_session.get = AsyncMock(return_value=order)
        db_session.commit = AsyncMock()

        class SessionContext:
            async def __aenter__(self):
                return db_session

            async def __aexit__(self, exc_type, exc, tb):
                return False

        class SessionMaker:
            def __call__(self):
                return SessionContext()

        with (
            patch("app.ok.adapter.OkApiClient", return_value=client),
            patch("app.ok.adapter.get_session_maker", return_value=SessionMaker()),
        ):
            await OkNotifier().send_song_ready(order)  # type: ignore[arg-type]

        client.send_message_to_user.assert_awaited_once()
        kwargs = client.send_message_to_user.await_args.kwargs
        self.assertEqual(kwargs["ok_user_id"], "777")
        self.assertIn("keyboard", kwargs)


class _SessionContext:
    async def __aenter__(self):
        session = AsyncMock()
        session.commit = AsyncMock()
        return session

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _SessionMaker:
    def __call__(self):
        return _SessionContext()


class OkWebhookRoutingTests(unittest.IsolatedAsyncioTestCase):
    async def test_plain_text_goes_to_parser_with_empty_payload(self) -> None:
        from app.ok.webhook import process_ok_callback

        payload = {
            "webhookType": "MESSAGE_CREATED",
            "sender": {"user_id": "user:12345"},
            "message": {"text": "У Кати сегодня день рождения"},
        }

        with (
            patch("app.ok.webhook.get_session_maker", return_value=_SessionMaker()),
            patch("app.ok.webhook.resolve_ok_user", new=AsyncMock()),
            patch("app.ok.webhook.get_session", new=AsyncMock(return_value={})),
            patch("app.ok.webhook.on_incoming_message", new=AsyncMock()) as incoming,
            patch("app.ok.webhook.handle_message", new=AsyncMock()) as handle,
        ):
            await process_ok_callback(payload)

        incoming.assert_awaited_once_with(
            ok_user_id="12345",
            text="У Кати сегодня день рождения",
        )
        handle.assert_awaited_once_with(
            ok_user_id="12345",
            text="У Кати сегодня день рождения",
            payload={},
        )

    async def test_plain_text_in_order_step_skips_parser(self) -> None:
        from app.ok.webhook import process_ok_callback

        payload = {
            "webhookType": "MESSAGE_CREATED",
            "sender": {"user_id": "user:12345"},
            "message": {"text": "Катя любит гитару"},
        }

        with (
            patch("app.ok.webhook.get_session_maker", return_value=_SessionMaker()),
            patch("app.ok.webhook.resolve_ok_user", new=AsyncMock()),
            patch("app.ok.webhook.get_session", new=AsyncMock(return_value={"step": "details"})),
            patch("app.ok.webhook.on_incoming_message", new=AsyncMock()) as incoming,
            patch("app.ok.webhook.handle_message", new=AsyncMock()) as handle,
        ):
            await process_ok_callback(payload)

        incoming.assert_not_awaited()
        handle.assert_awaited_once_with(
            ok_user_id="12345",
            text="Катя любит гитару",
            payload={},
        )

    async def test_callback_payload_goes_to_command_handler_only(self) -> None:
        from app.ok.webhook import process_ok_callback

        payload = {
            "webhookType": "MESSAGE_CALLBACK",
            "callback": {
                "sender": {"user_id": "user:12345"},
                "payload": '{"cmd":"record"}',
            },
        }

        with (
            patch("app.ok.webhook.get_session_maker", return_value=_SessionMaker()),
            patch("app.ok.webhook.resolve_ok_user", new=AsyncMock()),
            patch("app.ok.webhook.on_incoming_message", new=AsyncMock()) as incoming,
            patch("app.ok.webhook.handle_message", new=AsyncMock()) as handle,
        ):
            await process_ok_callback(payload)

        incoming.assert_not_awaited()
        handle.assert_awaited_once_with(
            ok_user_id="12345",
            text="",
            payload={"cmd": "record"},
        )


if __name__ == "__main__":
    unittest.main()
