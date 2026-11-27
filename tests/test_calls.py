import unittest

from realink.engine.bus import EngineError
from realink.engine.calls import AG, CALL, ROOT, Call, Calls
from tests.fakebus import FakeBus

GATEWAY = ROOT + "/ag1"
OM = "GetManagedObjects"


def fake(calls=None):
    bus = FakeBus()
    bus.returns[(ROOT, OM)] = {GATEWAY: {AG: {}}}
    bus.returns[(GATEWAY, OM)] = calls or {}
    return bus


class CallsTest(unittest.TestCase):
    def test_lists_current_calls(self):
        props = {"LineIdentification": "+880100", "Name": "", "State": "incoming"}
        bus = fake({GATEWAY + "/call1": {CALL: props}})
        self.assertEqual(Calls(bus).list(), [Call(GATEWAY + "/call1", "+880100", "incoming")])

    def test_dial_cleans_the_number(self):
        bus = fake()
        Calls(bus).dial(" +880 17-00 (1) ")
        self.assertIn((GATEWAY, "Dial", ("+88017001",)), bus.calls)

    def test_dial_rejects_junk(self):
        for number in ("", "   ", "abc", "12;AT+X"):
            bus = fake()
            with self.assertRaises(EngineError):
                Calls(bus).dial(number)
            self.assertNotIn("Dial", [c[1] for c in bus.calls])

    def test_no_bluetooth_phone(self):
        bus = FakeBus()
        bus.returns[(ROOT, OM)] = {}
        self.assertFalse(Calls(bus).available())
        with self.assertRaisesRegex(EngineError, "Bluetooth"):
            Calls(bus).dial("123")
