import tempfile
import unittest
from pathlib import Path

from realink.ui.camera import loopback_device


class LoopbackTest(unittest.TestCase):
    def test_finds_the_labelled_device_only(self):
        with tempfile.TemporaryDirectory() as d:
            sysfs = Path(d)
            for name, label in (("video0", "HD User Facing"), ("video4", "PhoneDesk camera\n")):
                (sysfs / name).mkdir()
                (sysfs / name / "name").write_text(label)
            self.assertEqual(loopback_device(sysfs), "/dev/video4")
            (sysfs / "video4" / "name").write_text("Dummy video device")
            self.assertIsNone(loopback_device(sysfs))
