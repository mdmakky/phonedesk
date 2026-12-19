import struct
import unittest

from realink.link.video import MAX_PACKET, VideoReader, to_phone
from realink.link.frames import ProtocolError


def packet(pts, flags, data):
    body = struct.pack(">QB", pts, flags) + data
    return struct.pack(">I", len(body)) + body


class VideoReaderTest(unittest.TestCase):
    def test_split_and_joined_packets(self):
        data = packet(1, 1, b"\x00\x00\x00\x01sps") + packet(2, 2, b"frame")
        reader, got = VideoReader(), []
        for i in range(len(data)):
            got += reader.feed(data[i:i + 1])
        self.assertEqual(got, [(1, 1, b"\x00\x00\x00\x01sps"), (2, 2, b"frame")])
        self.assertEqual(len(VideoReader().feed(data)), 2)

    def test_bad_sizes(self):
        for bad in (struct.pack(">I", MAX_PACKET + 1), struct.pack(">I", 3) + b"abc"):
            with self.assertRaises(ProtocolError):
                VideoReader().feed(bad)


class MappingTest(unittest.TestCase):
    def test_letterboxed_point_maps_to_phone_fraction(self):
        # a 1080x2400 phone shown in a 600x800 area: scaled to 360x800, bars of 120 px each side
        self.assertEqual(to_phone(300, 400, 600, 800, 1080, 2400), (0.5, 0.5))
        self.assertEqual(to_phone(120, 0, 600, 800, 1080, 2400), (0.0, 0.0))
        self.assertEqual(to_phone(480, 800, 600, 800, 1080, 2400), (1.0, 1.0))
        self.assertIsNone(to_phone(50, 400, 600, 800, 1080, 2400))   # on the black bar
        self.assertIsNone(to_phone(10, 10, 0, 0, 1080, 2400))         # nothing shown yet


class ClampTest(unittest.TestCase):
    def test_a_drag_leaving_the_picture_stays_on_its_edge(self):
        from realink.link.video import to_phone
        self.assertIsNone(to_phone(-5, 10, 100, 200, 100, 200))
        self.assertEqual(to_phone(-5, 10, 100, 200, 100, 200, clamp=True), (0.0, 0.05))
        self.assertEqual(to_phone(150, 250, 100, 200, 100, 200, clamp=True), (1.0, 1.0))
