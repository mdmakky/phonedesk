import unittest

from realink.engine.bus import EngineError
from realink.engine.devices import DEVICE, ROOT, Devices
from tests.fakebus import FakeBus


def fake_with(*devices):
    bus = FakeBus()
    bus.returns[(ROOT, "devices")] = [d[0] for d in devices]
    for id, name, reachable, state in devices:
        path = f"{ROOT}/devices/{id}"
        for prop, value in (("name", name), ("isReachable", reachable),
                            ("pairState", state), ("verificationKey", "K")):
            bus.props[(path, DEVICE, prop)] = value
    return bus


class DevicesTest(unittest.TestCase):
    def test_active_prefers_paired_reachable(self):
        bus = fake_with(("a", "Tab", True, 0), ("b", "Old", False, 3), ("c", "Pixel", True, 3))
        self.assertEqual(Devices(bus).active().id, "c")

    def test_active_none_when_nothing_paired(self):
        self.assertIsNone(Devices(fake_with(("a", "Tab", True, 0))).active())

    def test_daemon_missing_raises_engine_error(self):
        bus = FakeBus()
        bus.returns[(ROOT, "devices")] = EngineError("no service")
        with self.assertRaises(EngineError):
            Devices(bus).list()

    def test_accept_calls_device_path(self):
        bus = FakeBus()
        Devices(bus).accept("c")
        self.assertIn((ROOT + "/devices/c", "acceptPairing", ()), bus.calls)

    def test_change_signal_reaches_callback(self):
        bus, seen = FakeBus(), []
        Devices(bus).on_change(lambda: seen.append(1))
        bus.emit(ROOT, "org.kde.kdeconnect.daemon", "deviceListChanged")
        self.assertEqual(seen, [1])
