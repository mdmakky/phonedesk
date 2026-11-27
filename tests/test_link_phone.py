import unittest

from realink.engine.phone import Companion


class FakeServer:
    def __init__(self):
        self.sent = []
        self.up = set()

    def send(self, phone_id, message):
        self.sent.append((phone_id, message))
        return phone_id in self.up

    def connected(self):
        return set(self.up)


class CompanionTest(unittest.TestCase):
    def setUp(self):
        self.server, self.changes = FakeServer(), []
        self.c = Companion(self.server)
        self.c.on_change(lambda: self.changes.append(1))

    def test_online_battery_ring_offline(self):
        self.assertIsNone(self.c.active())
        self.server.up.add("p1")
        self.c.handle("online", {"id": "p1", "name": "S20", "model": "SM"})
        self.assertEqual(self.c.active()["name"], "S20")
        self.assertIsNone(self.c.battery())
        self.c.handle("message", {"phone": "p1", "type": "battery", "level": 77, "charging": False})
        self.assertEqual(self.c.battery(), (77, False))
        self.c.ring()
        self.assertEqual(self.server.sent[-1], ("p1", {"type": "ring"}))
        self.server.up.discard("p1")
        self.c.handle("offline", {"id": "p1"})
        self.assertIsNone(self.c.active())
        self.assertGreaterEqual(len(self.changes), 3)

    def test_bad_battery_values_ignored(self):
        self.c.handle("online", {"id": "p1", "name": "S20", "model": ""})
        for bad in ({"level": 140, "charging": True}, {"level": "x", "charging": True}, {"level": 5}):
            self.c.handle("message", {"phone": "p1", "type": "battery", **bad})
        self.assertIsNone(self.c.battery())

    def test_ring_without_phone_raises(self):
        from realink.engine.bus import EngineError
        with self.assertRaises(EngineError):
            self.c.ring()
