import hashlib
import hmac
import unittest
from decimal import Decimal
from urllib.parse import quote
from uuid import uuid4

from app.moderation.profanity import contains_profanity
from app.payments.yoomoney import build_label, parse_label, verify_notification_signature


class ProfanityTests(unittest.TestCase):
    def test_blocks_profanity(self) -> None:
        self.assertTrue(contains_profanity("напиши с матом про друга"))

    def test_allows_clean_text(self) -> None:
        self.assertFalse(contains_profanity("День рождения у Ивана, он любит гитару"))


class YuMoneyLabelTests(unittest.TestCase):
    def test_roundtrip_label(self) -> None:
        order_id = uuid4()
        label = build_label(
            provider="telegram",
            provider_user_id="12345",
            pack_id="pack_1",
            order_id=order_id,
        )
        provider, provider_user_id, pack_id, parsed_order_id = parse_label(label)
        self.assertEqual(provider, "telegram")
        self.assertEqual(provider_user_id, "12345")
        self.assertEqual(pack_id, "pack_1")
        self.assertEqual(parsed_order_id, order_id)


class YuMoneySignatureTests(unittest.TestCase):
    def test_signature_verification(self) -> None:
        import os

        from tests.test_env import configure_test_settings
        from app.config import get_settings

        os.environ["YOOMONEY_NOTIFICATION_SECRET"] = "test_secret"
        configure_test_settings()
        settings = get_settings()

        params = {
            "notification_type": "p2p-incoming",
            "operation_id": "op-123",
            "amount": "290.00",
            "currency": "643",
            "datetime": "2026-05-31T12:00:00Z",
            "sender": "410010000000001",
            "codepro": "false",
            "label": "12345:pack_1",
        }
        sign_string = "&".join(
            f"{key}={quote(str(value), safe='')}" for key, value in sorted(params.items())
        )
        params["sign"] = hmac.new(
            settings.yoomoney_notification_secret.encode("utf-8"),
            sign_string.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        self.assertTrue(verify_notification_signature(params))


class PackPriceTests(unittest.TestCase):
    def test_pack_price(self) -> None:
        from app.payments.packs import PACKS

        self.assertEqual(PACKS["pack_1"].price_rub, Decimal("290.00"))
        self.assertEqual(PACKS["pack_1"].hits, 1)


class SunoPromptTests(unittest.TestCase):
    def test_build_suno_tags_for_custom_genre(self) -> None:
        from types import SimpleNamespace

        from app.generation.prompts import build_suno_tags

        order = SimpleNamespace(genre="custom", custom_genre="джаз-фанк", voice_gender="female")
        self.assertEqual(build_suno_tags(order), "джаз-фанк, женский вокал")


class SunoResponseTests(unittest.TestCase):
    def test_extract_audio_url_from_result_list(self) -> None:
        from app.generation.suno import extract_audio_url

        body = {"status": "success", "result": ["https://cdn.example.com/track.mp3"]}
        self.assertEqual(extract_audio_url(body), "https://cdn.example.com/track.mp3")

    def test_extract_audio_url_from_full_response(self) -> None:
        from app.generation.suno import extract_audio_url

        body = {
            "status": "success",
            "result": [],
            "full_response": [{"audio_url": "https://cdn.example.com/track2.mp3"}],
        }
        self.assertEqual(extract_audio_url(body), "https://cdn.example.com/track2.mp3")


if __name__ == "__main__":
    unittest.main()
