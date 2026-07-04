import os
import unittest

from app.ok.birthday_parser import (
    extract_date_hint,
    extract_honoree_name,
    format_birthday_date,
    is_congratulation_context,
    parse_congratulation_message,
)
from app.ok.oauth import build_oauth_state, parse_oauth_state


class BirthdayParserTests(unittest.TestCase):
    def test_detects_congratulation_context(self) -> None:
        self.assertTrue(is_congratulation_context("Хочу поздравить Катю с днём рождения"))

    def test_extracts_honoree_name(self) -> None:
        self.assertEqual(extract_honoree_name("Поздравить Катю с днём рождения"), "Катю")

    def test_parses_full_signal(self) -> None:
        signal = parse_congratulation_message(
            "У Кати сегодня день рождения, она любит гитару"
        )
        self.assertIsNotNone(signal)
        assert signal is not None
        self.assertEqual(signal.honoree_name, "Кати")
        self.assertEqual(signal.confidence, "high")
        self.assertEqual(signal.date_hint, "сегодня")

    def test_extracts_relative_date_hint(self) -> None:
        self.assertEqual(extract_date_hint("У Иры день рождения завтра"), "завтра")
        self.assertEqual(extract_date_hint("Поздравить Андрея в пятницу"), "в пятницу")

    def test_ignores_regular_chat(self) -> None:
        self.assertIsNone(parse_congratulation_message("Привет, как дела?"))

    def test_formats_birthday_date(self) -> None:
        self.assertEqual(format_birthday_date("2026-06-15"), "15.06")


class OkOAuthStateTests(unittest.TestCase):
    def setUp(self) -> None:
        from tests.test_env import configure_test_settings

        os.environ["SECRET_KEY"] = "test-secret-key"
        configure_test_settings()

    def test_state_roundtrip(self) -> None:
        state = build_oauth_state("12345")
        self.assertEqual(parse_oauth_state(state), "12345")
        self.assertIsNone(parse_oauth_state("tampered:state"))


if __name__ == "__main__":
    unittest.main()
