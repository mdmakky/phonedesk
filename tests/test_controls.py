import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from realink import settings
from realink.engine.calls import AG, CALL, ROOT, Calls
from realink.engine.mirror import App, Mirror, launcher_entry, recent_packages
from tests.fakebus import FakeBus
from tests.test_mirror import mirror


class PhoneControlTest(unittest.TestCase):
    def test_dnd_reads_zen_mode(self):
        self.assertFalse(mirror(shell="0\n")[0].dnd("S"))
        self.assertTrue(mirror(shell="1\n")[0].dnd("S"))

    def test_set_dnd(self):
        m, run = mirror(shell="")
        m.set_dnd("S", True)
        m.set_dnd("S", False)
        self.assertEqual([c[0][-1] for c in run.calls], ["on", "off"])

    def test_ringer_rejects_unknown_mode(self):
        with self.assertRaises(ValueError):
            mirror(shell="")[0].set_ringer("S", 7)

    def test_recent_packages_in_order_without_duplicates_or_launcher(self):
        text = ("  realActivity={com.whatsapp/.Main}\n  realActivity=com.sec.android.app.launcher/.Home\n"
                "  realActivity={org.a.b/org.a.b.X}\n  realActivity=com.whatsapp/.Other\n")
        self.assertEqual(recent_packages(text, {"com.sec.android.app.launcher"}), ["com.whatsapp", "org.a.b"])


class LauncherTest(unittest.TestCase):
    def test_entry_quotes_and_rejects_bad_package(self):
        text = launcher_entry(App("My \"Chat\"\nApp", "org.example.chat"), "/opt/s dir/scrcpy", "S:1")
        self.assertIn("Name=My \"Chat\" App\n", text)
        self.assertIn('Exec="/opt/s dir/scrcpy" --serial=S:1 --new-display --start-app=org.example.chat', text)
        with self.assertRaises(ValueError):
            launcher_entry(App("x", "bad;rm"), "/s", "S")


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
