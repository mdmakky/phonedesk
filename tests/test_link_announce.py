import unittest

from realink.link.announce import GROUP, SERVER, announce


class FakeBus:
    def __init__(self):
        self.calls = []

    def call(self, path, iface, method, signature="()", args=()):
        self.calls.append((path, iface, method, signature, args))
        return "/Client1/EntryGroup1" if method == "EntryGroupNew" else None


class AnnounceTest(unittest.TestCase):
    def test_registers_service_and_withdraws(self):
        bus = FakeBus()
        withdraw = announce(bus, "REA Link on muse", 47820)
        self.assertEqual([c[2] for c in bus.calls], ["EntryGroupNew", "AddService", "Commit"])
        path, iface, _m, signature, args = bus.calls[1]
        self.assertEqual((path, iface, signature), ("/Client1/EntryGroup1", GROUP, "(iiussssqaay)"))
        self.assertEqual(args[3:8], ("REA Link on muse", "_realink._tcp", "", "", 47820))
        self.assertEqual(bus.calls[0][:3], ("/", SERVER, "EntryGroupNew"))
        withdraw()
        self.assertEqual(bus.calls[-1][2], "Reset")
