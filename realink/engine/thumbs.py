"""Keys and upkeep for the photo thumbnail cache."""
import hashlib
from pathlib import Path

CACHE = Path.home() / ".cache/realink/thumbs"


def cache_path(photo, cache=CACHE):
    try:
        info = Path(photo).stat()
    except OSError:
        return None
    key = f"{photo}|{info.st_mtime_ns}|{info.st_size}"
    return cache / (hashlib.sha256(key.encode()).hexdigest() + ".png")


def prune(cache=CACHE, keep=600):
    try:
        files = sorted(cache.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in files[keep:]:
            old.unlink(missing_ok=True)
    except OSError:
        pass
