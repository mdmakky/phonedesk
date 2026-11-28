import tempfile
import time
import unittest
from pathlib import Path

from realink import settings
from realink.engine.calls import AG, ROOT, Calls
from tests.fakebus import FakeBus


class CallControlTest(unittest.TestCase):
    def fake(self):
        bus = FakeBus()
        bus.returns[(ROOT, "GetManagedObjects")] = {ROOT + "/ag1": {AG: {}}}
        return bus

    def test_tones_only_keypad_characters(self):
        bus = self.fake()
        Calls(bus).send_tones("1*#")
        self.assertIn((ROOT + "/ag1", "SendTones", ("1*#",)), bus.calls)
        with self.assertRaises(ValueError):
            Calls(bus).send_tones("1;x")

    def test_hold_and_swap(self):
        bus = self.fake()
        Calls(bus).hold()
        Calls(bus).swap()
        self.assertEqual([c[1] for c in bus.calls if c[0].endswith("ag1")], ["HoldAndAnswer", "SwapCalls"])


class MuteStoreTest(unittest.TestCase):
    def test_muted_apps_expire_and_bad_values_are_dropped(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "s.json")
            now = time.time()
            settings.save({**settings.DEFAULTS, "muted": {"Chat": now + 60, "Old": now - 1},
                           "favourites": ["a.b", 3]}, path)
            values = settings.load(path)
            self.assertEqual(list(values["muted"]), ["Chat"])
            self.assertEqual(values["favourites"], ["a.b"])
            path.write_text('{"muted": {"x": "soon"}, "favourites": "a"}')
            self.assertEqual((settings.load(path)["muted"], settings.load(path)["favourites"]), ({}, []))
