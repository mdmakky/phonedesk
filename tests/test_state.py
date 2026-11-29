import unittest

from realink.engine.calls import Call
from realink.ui.state import call_ended, ringing, view_state


class ViewStateTest(unittest.TestCase):
    def test_states(self):
        s20 = {"id": "p1", "name": "S20", "model": "SM"}
        self.assertEqual(view_state([], None), ("setup", None))
        self.assertEqual(view_state([s20], None), ("offline", s20))
        self.assertEqual(view_state([s20], {**s20, "battery": 50}), ("ready", {**s20, "battery": 50}))
        # a phone connected but no longer in the list (just removed) is not shown
        self.assertEqual(view_state([], s20), ("setup", None))
        pixel = {"id": "p2", "name": "Pixel", "model": "G"}
        self.assertEqual(view_state([s20, pixel], None, preferred="p2"), ("offline", pixel))
        # the chosen phone is away but another is connected: use the connected one
        self.assertEqual(view_state([s20, pixel], s20, preferred="p2"), ("ready", s20))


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


class CallTimeTest(unittest.TestCase):
    def test_short_relative_times(self):
        from datetime import datetime
        from realink.ui.state import call_time
        now = datetime(2026, 11, 30, 10, 0)
        self.assertEqual(call_time(datetime(2026, 11, 30, 9, 5), now), "Today 09:05")
        self.assertEqual(call_time(datetime(2026, 11, 29, 21, 21), now), "Yesterday 21:21")
        self.assertEqual(call_time(datetime(2026, 11, 26, 8, 0), now), "Thursday")
        self.assertEqual(call_time(datetime(2026, 11, 2, 8, 0), now), "2 Nov")
        self.assertEqual(call_time(datetime(2025, 11, 2, 8, 0), now), "2 Nov 2025")
