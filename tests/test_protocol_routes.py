import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class InputRoutesTest(unittest.TestCase):
    def test_every_input_message_the_pc_sends_is_routed_on_the_phone(self):
        # input.touch once reached the phone and was dropped: its type was missing from LinkService
        sent = set(re.findall(r'"type": "(input\.[a-z]+)"', (ROOT / "realink/engine/phone.py").read_text()))
        routed = (ROOT / "android/app/src/main/java/io/github/realink/LinkService.kt").read_text()
        self.assertTrue(sent)
        self.assertEqual({t for t in sent if f'"{t}"' not in routed}, set())
