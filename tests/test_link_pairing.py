import hashlib
import json
import re
import tempfile
import unittest
from pathlib import Path

from realink.link.pairing import Pairing

PHONE = {"id": "p1", "name": "S20", "model": "SM-G981B"}


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class PairingTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name, "phones.json")
        self.clock = Clock()
        self.p = Pairing(self.path, clock=self.clock)

    def tearDown(self):
        self.dir.cleanup()

    def test_code_gives_token_once_and_only_hash_is_stored(self):
        code = self.p.offer()
        self.assertRegex(code, r"^\d{6}$")
        token = self.p.accept(code, PHONE)
        self.assertRegex(token, r"^[0-9a-f]{64}$")
        stored = self.path.read_text()
        self.assertNotIn(token, stored)
        self.assertIn(hashlib.sha256(token.encode()).hexdigest(), stored)
        self.assertIsNone(self.p.accept(code, PHONE))
        self.assertEqual(self.p.verify(token)["name"], "S20")
        self.assertIsNone(self.p.verify("0" * 64))

    def test_expiry_wrong_code_and_no_offer(self):
        self.assertIsNone(self.p.accept("123456", PHONE))
        code = self.p.offer()
        self.assertIsNone(self.p.accept("000000" if code != "000000" else "111111", PHONE))
        self.clock.now += 301
        self.assertIsNone(self.p.accept(code, PHONE))

    def test_repairing_replaces_and_forget(self):
        old = self.p.accept(self.p.offer(), PHONE)
        new = self.p.accept(self.p.offer(), PHONE)
        self.assertEqual(len(self.p.phones()), 1)
        self.assertIsNone(self.p.verify(old))
        self.assertIsNotNone(self.p.verify(new))
        self.p.forget("p1")
        self.assertEqual(self.p.phones(), [])

    def test_damaged_file_and_bad_phone_info(self):
        self.path.write_text("{oops")
        self.assertEqual(Pairing(self.path).phones(), [])
        self.assertIsNone(self.p.accept(self.p.offer(), {"id": 5}))

    def test_qr_text(self):
        text = self.p.qr_text("192.168.1.2", 47820, "ab" * 32, "123456", "My PC #1")
        self.assertEqual(text, "realink://pair?h=192.168.1.2&p=47820&f=" + "ab" * 32 + "&c=123456&n=My%20PC%20%231")


class GuessingTest(unittest.TestCase):
    def test_five_wrong_codes_burn_the_offer(self):
        import tempfile
        from pathlib import Path
        from realink.link.pairing import Pairing
        with tempfile.TemporaryDirectory() as d:
            p = Pairing(Path(d, "phones.json"))
            code = p.offer()
            wrong = f"{(int(code) + 1) % 10 ** 6:06d}"
            phone = {"id": "p1", "name": "S20"}
            for _ in range(5):
                self.assertIsNone(p.accept(wrong, phone))
            self.assertIsNone(p.accept(code, phone))  # guessing on the network cannot win
            self.assertIsNotNone(p.accept(p.offer(), phone))  # a fresh code works
