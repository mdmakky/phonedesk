import hashlib
import ssl
import stat
import tempfile
import unittest
from pathlib import Path

from realink.link.identity import ensure_identity


class IdentityTest(unittest.TestCase):
    def test_created_private_reused_and_fingerprinted(self):
        with tempfile.TemporaryDirectory() as d:
            first = ensure_identity(Path(d, "realink"))
            for f in (first.cert, first.key):
                self.assertEqual(stat.S_IMODE(f.stat().st_mode), 0o600)
            self.assertEqual(ensure_identity(Path(d, "realink")).fingerprint, first.fingerprint)
            der = ssl.PEM_cert_to_DER_cert(first.cert.read_text())
            self.assertEqual(first.fingerprint, hashlib.sha256(der).hexdigest())
