import base64
import tempfile
import threading
import unittest
from pathlib import Path

from realink.link.transfer import Incoming, chunks, safe_name


class SafeNameTest(unittest.TestCase):
    def test_names(self):
        for given, wanted in (("../../etc/passwd", "passwd"), ("a/b\\c.txt", "c.txt"), ("", "file"),
                              ("..", "file"), (".bashrc", "bashrc"), ("ছবি 1.jpg", "ছবি 1.jpg"),
                              ("x\x00\ny.png", "xy.png"), ("a" * 300 + ".jpg", "a" * 196 + ".jpg")):
            self.assertEqual(safe_name(given), wanted, given)


class IncomingTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.folder = Path(self.dir.name)
        self.inc = Incoming(self.folder)

    def tearDown(self):
        self.dir.cleanup()

    def feed(self, tid, name, data, size=None):
        self.inc.begin(tid, name, len(data) if size is None else size)
        for message in chunks(data, tid, size=3):
            self.inc.chunk(message["id"], message["data"])
        return self.inc.end(tid)

    def test_receives_without_overwriting(self):
        first = self.feed("a", "../note.txt", b"hello")
        second = self.feed("b", "note.txt", b"world")
        self.assertEqual((first.name, first.read_bytes()), ("note.txt", b"hello"))
        self.assertEqual((second.name, second.read_bytes()), ("note (1).txt", b"world"))
        self.assertEqual(first.parent, self.folder)

    def test_wrong_size_or_too_many_bytes_leaves_nothing(self):
        self.assertIsNone(self.feed("a", "short.bin", b"abc", size=10))
        self.inc.begin("b", "long.bin", 2)
        self.inc.chunk("b", base64.b64encode(b"abcdef").decode())
        self.assertIsNone(self.inc.end("b"))
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_unknown_ids_and_bad_data_are_ignored(self):
        self.inc.chunk("nope", "AAAA")
        self.assertIsNone(self.inc.end("nope"))
        self.inc.begin("c", "x.bin", 3)
        self.inc.chunk("c", "!!!")
        self.assertIsNone(self.inc.end("c"))
        self.assertEqual(list(self.folder.iterdir()), [])


class ChunksTest(unittest.TestCase):
    def test_round_trip(self):
        data = bytes(range(256)) * 9
        parts = list(chunks(data, "t", size=1000))
        self.assertEqual(len(parts), 3)
        self.assertEqual(b"".join(base64.b64decode(p["data"]) for p in parts), data)
        self.assertEqual(parts[0]["type"], "file.chunk")
