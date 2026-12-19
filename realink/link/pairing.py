"""One-time pairing codes and the tokens paired phones use to reconnect.
Only sha256(token) is kept on disk."""
import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path
from urllib.parse import quote

MAX_WRONG = 5  # wrong codes before an offer is burnt, so a 6-digit code cannot be guessed
CODE_LIFETIME = 300


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Pairing:
    def __init__(self, path, clock=time.time):
        self.path, self.clock = Path(path), clock
        self.code, self.expires = None, 0.0

    def _load(self):
        try:
            data = json.loads(self.path.read_text())
            return {k: v for k, v in data.items() if isinstance(v, dict) and isinstance(v.get("token_sha256"), str)}
        except (OSError, ValueError, AttributeError):
            return {}  # missing or damaged: no paired phones

    def _save(self, phones):
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(phones, f)
        os.replace(tmp, self.path)

    def offer(self):
        self.code = f"{secrets.randbelow(10 ** 6):06d}"
        self.expires = self.clock() + CODE_LIFETIME
        self.wrong = 0
        return self.code

    def accept(self, code, phone):
        valid = (self.code is not None and self.clock() <= self.expires and isinstance(code, str)
                 and hmac.compare_digest(code, self.code))
        if not valid:
            self.wrong = getattr(self, "wrong", 0) + 1
            if self.wrong >= MAX_WRONG:
                self.code = None  # someone is guessing: the PC must show a new code
            return None
        if not all(isinstance(phone.get(k), str) and phone[k] for k in ("id", "name")):
            return None
        self.code = None  # one use
        token = secrets.token_hex(32)
        phones = self._load()
        phones[phone["id"]] = {"id": phone["id"], "name": phone["name"][:80],
                               "model": str(phone.get("model", ""))[:80], "token_sha256": _hash(token)}
        self._save(phones)
        return token

    def verify(self, token):
        if not isinstance(token, str):
            return None
        digest = _hash(token)
        for phone in self._load().values():
            if hmac.compare_digest(phone["token_sha256"], digest):
                return {k: v for k, v in phone.items() if k != "token_sha256"}
        return None

    def phones(self):
        return [{k: v for k, v in p.items() if k != "token_sha256"} for p in self._load().values()]

    def forget(self, phone_id):
        phones = self._load()
        if phones.pop(phone_id, None) is not None:
            self._save(phones)

    @staticmethod
    def qr_text(host, port, fingerprint, code, name):
        return f"realink://pair?h={host}&p={port}&f={fingerprint}&c={code}&n={quote(name, safe='')}"
