import subprocess
import unittest

from realink.engine import audio


class Run:
    def __init__(self, out):
        self.out, self.calls = out, []

    def __call__(self, args, **kw):
        self.calls.append(args)
        return subprocess.CompletedProcess(args, 0, self.out, "")


class MicTest(unittest.TestCase):
    def test_read_and_set_mute(self):
        self.assertTrue(audio.mic_muted(Run("Volume: 1.00 [MUTED]\n")))
        self.assertFalse(audio.mic_muted(Run("Volume: 1.00\n")))
        run = Run("")
        audio.set_mic_muted(True, run)
        self.assertEqual(run.calls[0], ["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "1"])
