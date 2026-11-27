import tempfile
import unittest
from pathlib import Path

from realink import autostart


class AutostartTest(unittest.TestCase):
    def test_enable_and_disable(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d, "autostart")
            self.assertFalse(autostart.enabled(folder))
            autostart.set_enabled(True, folder, root=Path("/home/x/My Apps/rea"))
            self.assertTrue(autostart.enabled(folder))
            text = (folder / "io.github.realink.desktop").read_text()
            self.assertIn('Exec=env "PYTHONPATH=/home/x/My Apps/rea" python3 -m realink --background\n', text)
            autostart.set_enabled(False, folder)
            self.assertFalse(autostart.enabled(folder))
            autostart.set_enabled(False, folder)  # disabling twice is fine
