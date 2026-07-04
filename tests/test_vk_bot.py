import os
import unittest

from app.vk.callback import verify_vk_callback
from app.vk.handlers import parse_callback_payload
from app.vk.keyboards import callback_button, inline_keyboard


class VkPayloadTests(unittest.TestCase):
    def test_parse_json_payload(self) -> None:
        self.assertEqual(parse_callback_payload('{"cmd":"record"}'), {"cmd": "record"})

    def test_callback_button_payload(self) -> None:
        btn = callback_button(text="Старт", payload={"cmd": "start"})
        self.assertEqual(btn["action"]["type"], "callback")
        self.assertIn("cmd", btn["action"]["payload"])


class VkCallbackVerifyTests(unittest.TestCase):
    def setUp(self) -> None:
        from tests.test_env import configure_test_settings

        os.environ["VK_SECRET_KEY"] = "vksecret"
        configure_test_settings()

    def test_verify_secret(self) -> None:
        self.assertTrue(verify_vk_callback({"secret": "vksecret", "type": "message_new"}))
        self.assertFalse(verify_vk_callback({"secret": "wrong", "type": "message_new"}))


class VkKeyboardTests(unittest.TestCase):
    def test_inline_keyboard_shape(self) -> None:
        kb = inline_keyboard([[callback_button(text="A", payload={"cmd": "a"})]])
        self.assertTrue(kb["inline"])
        self.assertEqual(len(kb["buttons"]), 1)


if __name__ == "__main__":
    unittest.main()
