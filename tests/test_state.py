import unittest

from realink.engine.bus import EngineError
from realink.engine.devices import Device
from realink.engine.calls import Call
from realink.ui.state import call_ended, view_state


class Stub:
    def __init__(self, devices=(), error=None):
        self.devices, self.error = devices, error

    def list(self):
        if self.error:
            raise self.error
        return list(self.devices)

    def active(self):
        paired = [d for d in self.list() if d.pair_state == 3]
        return max(paired, key=lambda d: d.reachable, default=None)


class ViewStateTest(unittest.TestCase):
    def test_states(self):
        gone = Device("a", "P", False, 3, "")
        here = Device("b", "P", True, 3, "")
        new = Device("c", "P", True, 0, "")
        self.assertEqual(view_state(Stub(error=EngineError("x"))), ("no-engine", None))
        self.assertEqual(view_state(Stub([new])), ("setup", None))
        self.assertEqual(view_state(Stub([gone])), ("offline", gone))
        self.assertEqual(view_state(Stub([gone, here])), ("ready", here))


class CallEndedTest(unittest.TestCase):
    def test_history_reloads_only_when_a_call_goes_away(self):
        one, two = Call("/c1", "1", "dialing"), Call("/c2", "2", "waiting")
        self.assertFalse(call_ended(None, []))
        self.assertFalse(call_ended([], [one]))
        self.assertFalse(call_ended([one], [Call("/c1", "1", "active")]))
        self.assertTrue(call_ended([one], []))
        self.assertTrue(call_ended([one, two], [two]))
