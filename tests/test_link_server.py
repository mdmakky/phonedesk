import queue
import socket
import ssl
import tempfile
import time
import unittest
from pathlib import Path

from realink.link.frames import FrameReader, encode
from realink.link.identity import ensure_identity
from realink.link.pairing import Pairing
from realink.link.server import LinkServer

PHONE = {"id": "p1", "name": "S20", "model": "SM"}


class Client:
    """A phone stand-in: TLS with the PC certificate pinned by fingerprint."""

    def __init__(self, port, fingerprint):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
        self.sock = context.wrap_socket(socket.create_connection(("127.0.0.1", port), timeout=5))
        import hashlib
        assert hashlib.sha256(self.sock.getpeercert(binary_form=True)).hexdigest() == fingerprint
        self.reader, self.pending = FrameReader(), []

    def send(self, message):
        self.sock.sendall(encode(message))

    def receive(self):
        while not self.pending:
            data = self.sock.recv(65536)
            if not data:
                return None
            self.pending += self.reader.feed(data)
        return self.pending.pop(0)

    def close(self):
        self.sock.close()


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.identity = ensure_identity(Path(self.dir.name))
        self.pairing = Pairing(Path(self.dir.name, "phones.json"))
        self.events = queue.Queue()
        self.video = queue.Queue()
        self.server = LinkServer(self.identity, self.pairing, lambda kind, data: self.events.put((kind, data)),
                                 port=0, host="127.0.0.1",
                                 on_video=lambda phone, packets: self.video.put((phone, packets)))
        self.server.start()

    def tearDown(self):
        self.server.stop()
        self.dir.cleanup()

    def client(self):
        return Client(self.server.port, self.identity.fingerprint)

    def event(self, kind):
        while True:
            got, data = self.events.get(timeout=5)
            if got == kind:
                return data

    def paired_token(self):
        c = self.client()
        c.send({"type": "pair.request", "code": self.pairing.offer(), **PHONE})
        reply = c.receive()
        c.close()
        return reply["token"]

    def test_pairing_right_and_wrong_code(self):
        self.assertRegex(self.paired_token(), r"^[0-9a-f]{64}$")
        self.assertEqual(self.event("paired")["id"], "p1")
        self.pairing.offer()
        c = self.client()
        c.send({"type": "pair.request", "code": "000000x", **PHONE})
        self.assertEqual(c.receive()["type"], "pair.denied")
        self.assertIsNone(c.receive())
        self.event("pair.failed")  # the PC hears it, so its pairing dialog can show a fresh code

    def test_hello_battery_ring_and_offline(self):
        token = self.paired_token()
        c = self.client()
        c.send({"type": "hello", "token": token, **PHONE})
        self.assertEqual(c.receive()["type"], "hello.ok")
        self.assertEqual(self.event("online")["id"], "p1")
        c.send({"type": "battery", "level": 80, "charging": True})
        self.assertEqual(self.event("message")["level"], 80)
        self.assertTrue(self.server.send("p1", {"type": "ring"}))
        self.assertEqual(c.receive()["type"], "ring")
        c.close()
        self.assertEqual(self.event("offline")["id"], "p1")
        self.assertFalse(self.server.send("p1", {"type": "ring"}))

    def test_strangers_are_refused(self):
        c = self.client()
        c.send({"type": "hello", "token": "0" * 64, **PHONE})
        self.assertEqual(c.receive()["type"], "hello.denied")
        c2 = self.client()
        c2.send({"type": "battery", "level": 1, "charging": False})
        self.assertIsNone(c2.receive())
        raw = socket.create_connection(("127.0.0.1", self.server.port), timeout=5)
        raw.sendall(b"\x16garbage that is not tls")
        raw.close()
        self.assertRegex(self.paired_token(), r"^[0-9a-f]{64}$")  # still serving

    def test_reconnect_does_not_report_offline(self):
        token = self.paired_token()
        first = self.client()
        first.send({"type": "hello", "token": token, **PHONE})
        first.receive()
        self.event("online")
        second = self.client()
        second.send({"type": "hello", "token": token, **PHONE})
        second.receive()
        self.event("online")
        self.assertIsNone(first.receive())  # the stale link is really closed, not left hanging
        time.sleep(0.3)
        kinds = []
        while not self.events.empty():
            kinds.append(self.events.get()[0])
        self.assertNotIn("offline", kinds)
        self.assertEqual(self.server.connected(), {"p1"})

    def test_video_connection_hands_over_to_binary_packets(self):
        import struct
        token = self.paired_token()
        v = self.client()
        v.send({"type": "video.hello", "token": token, "id": "p1", "width": 1080, "height": 2400})
        self.assertEqual(v.receive()["type"], "video.ok")
        self.assertEqual(self.video.get(timeout=5), ("p1", {"width": 1080, "height": 2400, "kind": "screen"}))
        body = b"\x00\x00\x00\x01\x67"
        v.sock.sendall(struct.pack(">IQB", 9 + len(body), 42, 1) + body)
        self.assertEqual(self.video.get(timeout=5), ("p1", [(42, 1, body)]))
        # the PC acknowledges frames, so the phone never has more than a couple in flight
        self.assertEqual(struct.unpack(">I", v.sock.recv(4))[0], 1)
        v.sock.sendall(struct.pack(">IQB", 9 + len(body), 43, 0) + body + struct.pack(">IQB", 9 + len(body), 44, 0) + body)
        self.video.get(timeout=5)
        acked = 0
        while acked < 3:
            acked = struct.unpack(">I", v.sock.recv(4))[0]
        self.assertEqual(acked, 3)
        v.close()
        self.assertEqual(self.video.get(timeout=5), ("p1", None))
        self.assertEqual(self.server.connected(), set())  # a video link is not the phone's main link

    def test_video_connection_with_a_wrong_token_is_refused(self):
        self.paired_token()
        v = self.client()
        v.send({"type": "video.hello", "token": "0" * 64, "id": "p1", "width": 1, "height": 1})
        self.assertEqual(v.receive()["type"], "video.denied")
        self.assertIsNone(v.receive())
        self.assertTrue(self.video.empty())

    def test_camera_video_is_marked(self):
        token = self.paired_token()
        v = self.client()
        v.send({"type": "video.hello", "token": token, "id": "p1", "width": 1280, "height": 720, "kind": "camera"})
        self.assertEqual(v.receive()["type"], "video.ok")
        self.assertEqual(self.video.get(timeout=5), ("p1", {"width": 1280, "height": 720, "kind": "camera"}))
        v.close()
