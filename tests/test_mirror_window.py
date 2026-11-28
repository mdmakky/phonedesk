import unittest

from realink.ui.mirror_window import gesture


class GestureTest(unittest.TestCase):
    def test_tap_long_and_swipe(self):
        self.assertEqual(gesture(2, 3, 120), "tap")
        self.assertEqual(gesture(0, 0, 700), "long")
        self.assertEqual(gesture(0, -120, 200), "swipe")
