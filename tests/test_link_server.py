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
        self.server = LinkServer(self.identity, self.pairing, lambda kind, data: self.events.put((kind, data)),
                                 port=0, host="127.0.0.1")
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
