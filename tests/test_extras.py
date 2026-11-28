import tempfile
import unittest
from pathlib import Path

from realink import settings
from realink.engine.messages import Message, is_new_sms


class SmsAlertTest(unittest.TestCase):
    def test_only_fresh_unread_incoming_once(self):
        def msg(uid, date, incoming=True, read=False):
            return Message(1, uid, "x", ("1",), date, incoming, read)
        seen = set()
        self.assertFalse(is_new_sms(msg(1, 50), 100, seen))  # older than app start
        self.assertFalse(is_new_sms(msg(2, 200, incoming=False), 100, seen))
        self.assertFalse(is_new_sms(msg(3, 200, read=True), 100, seen))
        self.assertTrue(is_new_sms(msg(4, 200), 100, seen))
        self.assertFalse(is_new_sms(msg(4, 200), 100, seen))


class SettingsTest(unittest.TestCase):
    def test_round_trip_and_bad_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "x", "settings.json")
            self.assertEqual(settings.load(path), settings.DEFAULTS)
            settings.save({"accent": "coral", "sms_alerts": False, "theme": "dark"}, path)
            self.assertEqual(settings.load(path)["accent"], "coral")
            self.assertEqual(settings.load(path)["theme"], "dark")
            for bad in ("{oops", "[1]", '{"accent": "}evil{", "sms_alerts": 3, "theme": "neon"}'):
                path.write_text(bad)
                self.assertEqual(settings.load(path), settings.DEFAULTS)
