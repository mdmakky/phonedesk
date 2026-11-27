import os
import tempfile
import unittest
from pathlib import Path

from realink.engine.bus import EngineError
from realink.engine.devices import device_path
from realink.engine.photos import mount, recent
from tests.fakebus import FakeBus

SFTP = device_path("c", "sftp")


class PhotosTest(unittest.TestCase):
    def test_newest_first_limited_images_only(self):
        with tempfile.TemporaryDirectory() as root:
            def make(name, mtime):
                p = Path(root, name)
                p.parent.mkdir(parents=True, exist_ok=True)
                p.touch()
                os.utime(p, (mtime, mtime))
            make("DCIM/old.JPG", 1)
            make("DCIM/new.png", 3)
            make("Pictures/mid.webp", 2)
            make("DCIM/note.txt", 9)
            make("DCIM/.thumbnails/t.jpg", 9)
            make("Download/other.jpg", 9)
            self.assertEqual([p.name for p in recent([root], limit=2)], ["new.png", "mid.webp"])

    def test_mount_returns_directories(self):
        bus = FakeBus()
        bus.returns[(SFTP, "mountAndWait")] = True
        bus.returns[(SFTP, "getDirectories")] = {"/m/0": "Internal"}
        self.assertEqual(mount(bus, "c"), ["/m/0"])

    def test_mount_failure_carries_reason(self):
        bus = FakeBus()
        bus.returns[(SFTP, "mountAndWait")] = False
        bus.returns[(SFTP, "getMountError")] = "sshfs not found"
        with self.assertRaisesRegex(EngineError, "sshfs not found"):
            mount(bus, "c")
