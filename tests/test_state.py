import unittest

from realink.engine.bus import EngineError
from realink.engine.devices import Device
from realink.engine.calls import Call
from realink.ui.state import call_ended, ringing, view_state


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


class RingingTest(unittest.TestCase):
    def test_alert_starts_once_and_stops_when_answered_or_gone(self):
        ring, talk = Call("/c1", "1", "incoming"), Call("/c1", "1", "active")
        self.assertEqual(ringing(None, [ring]), ([ring], []))
        self.assertEqual(ringing([ring], [ring]), ([], []))
        self.assertEqual(ringing([ring], [talk]), ([], ["/c1"]))
        self.assertEqual(ringing([ring], []), ([], ["/c1"]))
        waiting = Call("/c2", "2", "waiting")
        self.assertEqual(ringing([talk], [talk, waiting]), ([waiting], []))
        self.assertEqual(ringing([], [Call("/c3", "3", "dialing")]), ([], []))


class CallViewTest(unittest.TestCase):
    def test_primary_prefers_ringing_then_active(self):
        from realink.ui.state import primary_call
        held, ring, talk = Call("/h", "1", "held"), Call("/r", "2", "incoming"), Call("/a", "3", "active")
        self.assertEqual(primary_call([held, talk]), talk)
        self.assertEqual(primary_call([talk, ring]), ring)
        self.assertEqual(primary_call([held]), held)
        self.assertIsNone(primary_call([]))
        self.assertIsNone(primary_call([Call("/d", "4", "disconnected")]))

    def test_status_text(self):
        from realink.ui.state import call_status
        self.assertEqual(call_status("active", 75), "Active · 01:15")
        self.assertEqual(call_status("active", 3725), "Active · 1:02:05")
        self.assertEqual(call_status("dialing", 0), "Calling…")
        self.assertEqual(call_status("alerting", 0), "Calling…")
        self.assertEqual(call_status("incoming", 0), "Incoming call")
        self.assertEqual(call_status("held", 9), "On hold")
        self.assertEqual(call_status("weird", 0), "Weird")
