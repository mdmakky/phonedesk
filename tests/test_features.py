import unittest

from realink.engine.bus import EngineError
from realink.engine.devices import device_path
from realink.engine.features import Features
from tests.fakebus import FakeBus


class FeaturesTest(unittest.TestCase):
    def test_send_files_encodes_uris(self):
        bus = FakeBus()
        Features(bus, "c").send_files(["/tmp/a b#ছবি.png"])
        [(_, _, args)] = bus.calls
        self.assertEqual(args[0], ["file:///tmp/a%20b%23%E0%A6%9B%E0%A6%AC%E0%A6%BF.png"])

    def test_battery_none_when_plugin_missing(self):
        self.assertIsNone(Features(FakeBus(), "c").battery())

    def test_unknown_media_action_rejected(self):
        with self.assertRaises(ValueError):
            Features(FakeBus(), "c").media_action("Quit")

    def test_empty_clipboard_not_sent(self):
        bus = FakeBus()
        Features(bus, "c").send_clipboard("")
        self.assertEqual(bus.calls, [])

    def test_clipboard_goes_as_shared_text(self):
        bus = FakeBus()
        Features(bus, "c").send_clipboard("হ্যালো")
        self.assertEqual(bus.calls, [(device_path("c", "share"), "shareText", ("হ্যালো",))])

    def test_has_is_false_when_daemon_fails(self):
        bus = FakeBus()
        bus.returns[(device_path("c"), "hasPlugin")] = EngineError("gone")
        self.assertFalse(Features(bus, "c").has("share"))
