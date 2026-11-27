import json
import struct
import unittest

from realink.link.frames import MAX_FRAME, FrameReader, ProtocolError, encode


def raw(payload: bytes) -> bytes:
    return struct.pack(">I", len(payload)) + payload


class FramesTest(unittest.TestCase):
    def test_round_trip_adds_version(self):
        self.assertEqual(FrameReader().feed(encode({"type": "ring"})), [{"type": "ring", "v": 1}])

    def test_byte_by_byte_and_two_in_one(self):
        reader, data = FrameReader(), encode({"type": "a"}) + encode({"type": "b", "x": "ক"})
        got = []
        for i in range(len(data)):
            got += reader.feed(data[i:i + 1])
        self.assertEqual([m["type"] for m in got], ["a", "b"])
        self.assertEqual(len(FrameReader().feed(data)), 2)

    def test_bad_frames(self):
        for bad in (struct.pack(">I", MAX_FRAME + 1), raw(b"nope"), raw(b"[1]"), raw(b'{"type": 3}'),
                    raw(b'{"x": 1}')):
            with self.subTest(bad=bad[:8]), self.assertRaises(ProtocolError):
                FrameReader().feed(bad)

    def test_encode_rejects_missing_type(self):
        with self.assertRaises(ProtocolError):
            encode({"x": 1})
