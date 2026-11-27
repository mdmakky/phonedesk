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
