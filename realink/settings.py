import json
import os
from pathlib import Path

ACCENTS = {"system": None, "coral": "#e5645a", "blue": "#0071e3", "green": "#2e8b57"}
THEMES = ("system", "light", "dark")
DEFAULTS = {"accent": "system", "sms_alerts": True, "theme": "system"}


def _path():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "realink/settings.json"


def load(path=None):
    values = dict(DEFAULTS)
    try:
        stored = json.loads((path or _path()).read_text())
        if stored.get("accent") in ACCENTS:
            values["accent"] = stored["accent"]
        if stored.get("theme") in THEMES:
            values["theme"] = stored["theme"]
        if isinstance(stored.get("sms_alerts"), bool):
            values["sms_alerts"] = stored["sms_alerts"]
    except (OSError, ValueError, AttributeError):
        pass  # missing or damaged file falls back to the defaults
    return values


def save(values, path=None):
    path = path or _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values))
