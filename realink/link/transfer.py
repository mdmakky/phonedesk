"""Files sent over the link in base64 chunks. Received names are reduced to a plain file name."""
import base64
import binascii
import re
import secrets
from pathlib import Path

CHUNK = 512 * 1024


def safe_name(name):
    name = re.split(r"[/\\]", str(name))[-1]
    name = "".join(ch for ch in name if ch.isprintable()).strip().lstrip(".")
    if not name:
        return "file"
    stem, dot, ext = name.rpartition(".")
    if dot and len(ext) <= 10 and len(name) > 200:
        return stem[:200 - len(ext) - 1] + "." + ext
    return name[:200]


def free_path(folder, name):
    path = folder / name
    stem, suffix = path.stem, path.suffix
    n = 1
    while path.exists():
        path = folder / f"{stem} ({n}){suffix}"
        n += 1
    return path


def chunks(data, transfer_id, size=CHUNK):
    for start in range(0, len(data), size):
        yield {"type": "file.chunk", "id": transfer_id, "data": base64.b64encode(data[start:start + size]).decode()}


def new_id():
    return secrets.token_hex(8)


class Incoming:
    """Writes transfers to a hidden part file and only names the real file when every byte arrived."""

    def __init__(self, folder):
        self.folder, self.open = Path(folder), {}

    def begin(self, transfer_id, name, size):
        if not isinstance(transfer_id, str) or not isinstance(size, int) or size < 0:
            return
        self.folder.mkdir(parents=True, exist_ok=True)
        part = self.folder / f".realink-{secrets.token_hex(6)}.part"
        self.open[transfer_id] = {"name": safe_name(name), "size": size, "part": part,
                                  "file": part.open("wb"), "got": 0, "bad": False}

    def chunk(self, transfer_id, data):
        t = self.open.get(transfer_id)
        if t is None or t["bad"]:
            return
        try:
            raw = base64.b64decode(data, validate=True)
        except (binascii.Error, ValueError, TypeError):
            t["bad"] = True
            return
        t["got"] += len(raw)
        if t["got"] > t["size"]:
            t["bad"] = True
            return
        t["file"].write(raw)

    def end(self, transfer_id):
        t = self.open.pop(transfer_id, None)
        if t is None:
            return None
        t["file"].close()
        if t["bad"] or t["got"] != t["size"]:
            t["part"].unlink(missing_ok=True)
            return None
        final = free_path(self.folder, t["name"])
        t["part"].rename(final)
        return final
