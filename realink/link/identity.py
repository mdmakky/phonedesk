"""The PC's TLS certificate. The phone pins its fingerprint from the pairing QR code."""
import hashlib
import os
import ssl
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Identity:
    cert: Path
    key: Path
    fingerprint: str


def fingerprint_of(pem_text):
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem_text)).hexdigest()


def ensure_identity(folder, run=subprocess.run):
    folder = Path(folder)
    cert, key = folder / "pc.crt", folder / "pc.key"
    if not (cert.is_file() and key.is_file()):
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        old = os.umask(0o077)
        try:
            run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
                 "-nodes", "-days", "3650", "-subj", "/CN=realink-pc",
                 "-keyout", str(key), "-out", str(cert)], check=True, capture_output=True)
        finally:
            os.umask(old)
        for f in (cert, key):
            f.chmod(0o600)
    return Identity(cert, key, fingerprint_of(cert.read_text()))
