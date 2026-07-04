import unittest

from app.telegram.keyboards import decode_callback, encode_callback


class TelegramCallbackCodecTests(unittest.TestCase):
    def test_roundtrip_cmd(self) -> None:
        data = encode_callback(cmd="record")
        self.assertEqual(decode_callback(data), {"cmd": "record"})

    def test_roundtrip_voice(self) -> None:
        data = encode_callback(voice="male")
        self.assertEqual(decode_callback(data), {"voice": "male"})

    def test_roundtrip_genre(self) -> None:
        data = encode_callback(genre="tsoy")
        self.assertEqual(decode_callback(data), {"genre": "tsoy"})


if __name__ == "__main__":
    unittest.main()
