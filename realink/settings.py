import json
import os
import time
from pathlib import Path

ACCENTS = {"system": None, "coral": "#e5645a", "blue": "#0071e3", "green": "#2e8b57"}
THEMES = ("system", "light", "dark")
DEFAULTS = {"accent": "system", "sms_alerts": True, "note_alerts": True, "theme": "system", "muted": {}, "favourites": [], "phone": None, "camera": "back", "camera_preview": True}


def _path():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "realink/settings.json"


def load(path=None):
    values = {**DEFAULTS, "muted": {}, "favourites": []}
    try:
        stored = json.loads((path or _path()).read_text())
        if stored.get("accent") in ACCENTS:
            values["accent"] = stored["accent"]
        muted = stored.get("muted")
        if isinstance(muted, dict):  # app name -> unix time the mute ends
            values["muted"] = {k: v for k, v in muted.items()
                               if isinstance(k, str) and isinstance(v, (int, float)) and v > time.time()}
        favourites = stored.get("favourites")
        if isinstance(favourites, list):
            values["favourites"] = [p for p in favourites if isinstance(p, str)]
        if stored.get("theme") in THEMES:
            values["theme"] = stored["theme"]
        if stored.get("camera") in ("back", "front"):
            values["camera"] = stored["camera"]
        if isinstance(stored.get("phone"), str):
            values["phone"] = stored["phone"]  # the phone picked in Settings › My Devices
        for key in ("sms_alerts", "note_alerts", "camera_preview"):
            if isinstance(stored.get(key), bool):
                values[key] = stored[key]
    except (OSError, ValueError, AttributeError):
        pass  # missing or damaged file falls back to the defaults
    return values


def save(values, path=None):
    path = path or _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values))
