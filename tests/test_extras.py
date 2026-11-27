import tempfile
import unittest
from pathlib import Path

from realink import settings
from realink.engine.devices import device_path
from realink.engine.features import Features
from realink.engine.messages import Attachment, Message, Messages, is_new_sms, parse
from realink.engine.thumbs import cache_path, prune
from tests.fakebus import FakeBus


class SignalTest(unittest.TestCase):
    def test_signal(self):
        bus = FakeBus()
        path, iface = device_path("c", "connectivity_report"), "org.kde.kdeconnect.device.connectivity_report"
        self.assertIsNone(Features(bus, "c").signal())
        bus.props[(path, iface, "cellularNetworkStrength")] = 3
        bus.props[(path, iface, "cellularNetworkType")] = "EDGE"
        self.assertEqual(Features(bus, "c").signal(), (3, "EDGE"))
        bus.props[(path, iface, "cellularNetworkStrength")] = -1
        self.assertIsNone(Features(bus, "c").signal())


class MmsTest(unittest.TestCase):
    def test_attachments_are_parsed_and_requested(self):
        raw = (1, "", [("1",)], 5, 1, 0, 2, 3, -1, [(7, "image/jpeg", "AAAA", "PART_7")])
        self.assertEqual(parse(raw).attachments, (Attachment(7, "image/jpeg", "AAAA", "PART_7"),))
        bus = FakeBus()
        Messages(bus, "c").request_attachment(parse(raw).attachments[0])
        self.assertEqual(bus.calls, [(device_path("c"), "requestAttachmentFile", (7, "PART_7"))])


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


class ThumbTest(unittest.TestCase):
    def test_cache_key_follows_file_changes_and_prune_keeps_newest(self):
        with tempfile.TemporaryDirectory() as d:
            photo, cache = Path(d, "p.jpg"), Path(d, "cache")
            photo.write_bytes(b"1")
            first = cache_path(photo, cache)
            self.assertEqual(first, cache_path(photo, cache))
            photo.write_bytes(b"22")
            self.assertNotEqual(first, cache_path(photo, cache))
            self.assertIsNone(cache_path(Path(d, "gone.jpg"), cache))
            cache.mkdir()
            import os
            for i in range(5):
                f = cache / f"{i}.png"
                f.touch()
                os.utime(f, (i, i))
            prune(cache, keep=2)
            self.assertEqual(sorted(p.name for p in cache.iterdir()), ["3.png", "4.png"])


class SettingsTest(unittest.TestCase):
    def test_round_trip_and_bad_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "x", "settings.json")
            self.assertEqual(settings.load(path), {"accent": "system", "sms_alerts": True, "theme": "system"})
            settings.save({"accent": "coral", "sms_alerts": False, "theme": "dark"}, path)
            self.assertEqual(settings.load(path)["accent"], "coral")
            self.assertEqual(settings.load(path)["theme"], "dark")
            for bad in ("{oops", "[1]", '{"accent": "}evil{", "sms_alerts": 3, "theme": "neon"}'):
                path.write_text(bad)
                self.assertEqual(settings.load(path), {"accent": "system", "sms_alerts": True, "theme": "system"})
