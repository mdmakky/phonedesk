import os
from pathlib import Path

from .bus import EngineError
from .devices import device_path

IFACE = "org.kde.kdeconnect.device.sftp"
SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic"}


def mount(bus, device_id):
    path = device_path(device_id, "sftp")
    if not bus.call(path, IFACE, "mountAndWait", timeout_ms=40000):
        raise EngineError(bus.call(path, IFACE, "getMountError") or "could not mount phone storage")
    return list(bus.call(path, IFACE, "getDirectories") or {})


def recent(roots, limit=100):
    found = []
    for root in map(Path, roots):
        folders = [root] if root.name in ("DCIM", "Pictures") else [root / "DCIM", root / "Pictures"]
        for folder in folders:
            for directory, subdirs, files in os.walk(folder):
                subdirs[:] = [d for d in subdirs if not d.startswith(".")]
                for name in files:
                    path = Path(directory, name)
                    if name.startswith(".") or path.suffix.lower() not in SUFFIXES:
                        continue
                    try:
                        found.append((path.stat().st_mtime, path))
                    except OSError:
                        continue
    return [path for _, path in sorted(found, reverse=True)[:limit]]
