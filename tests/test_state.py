import unittest

from realink.engine.bus import EngineError
from realink.engine.devices import Device
from realink.ui.state import view_state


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
