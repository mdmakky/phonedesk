import unittest

from realink.ui.mirror_window import top_pull


class GestureTest(unittest.TestCase):
    def test_pull_down_from_the_top_edge(self):
        self.assertTrue(top_pull(0.01, 0.3))
        self.assertFalse(top_pull(0.2, 0.6))    # an ordinary scroll
        self.assertFalse(top_pull(0.01, 0.05))  # too short
