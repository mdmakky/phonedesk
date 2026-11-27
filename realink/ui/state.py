from ..engine.bus import EngineError


def view_state(devices):
    try:
        device = devices.active()
    except EngineError:
        return "no-engine", None
    if device is None:
        return "setup", None
    return ("ready" if device.reachable else "offline"), device


def call_ended(previous, current):
    return bool({c.path for c in previous or []} - {c.path for c in current})


RINGING = ("incoming", "waiting")


def ringing(previous, current):
    """Return (calls that just started ringing, paths that just stopped)."""
    before = {c.path for c in previous or [] if c.state in RINGING}
    now = {c.path for c in current if c.state in RINGING}
    return [c for c in current if c.path in now - before], sorted(before - now)
