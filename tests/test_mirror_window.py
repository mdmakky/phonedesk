import unittest

from realink.ui.mirror_window import gesture, top_pull


class GestureTest(unittest.TestCase):
    def test_tap_long_and_swipe(self):
        self.assertEqual(gesture(2, 3, 120), "tap")
        self.assertEqual(gesture(0, 0, 700), "long")
        self.assertEqual(gesture(0, -120, 200), "swipe")

    def test_pull_down_from_the_top_edge(self):
        self.assertTrue(top_pull(0.01, 0.3))
        self.assertFalse(top_pull(0.2, 0.6))    # an ordinary scroll
        self.assertFalse(top_pull(0.01, 0.05))  # too short
