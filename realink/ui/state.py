def view_state(phones, active, preferred=None):
    """phones: the paired PhoneDesk phones; active: the connected one or None;
    preferred: the phone the user picked, shown while nothing is connected."""
    if not phones:
        return "setup", None
    if active and any(p["id"] == active["id"] for p in phones):
        return "ready", active
    return "offline", next((p for p in phones if p["id"] == preferred), phones[0])


def call_ended(previous, current):
    return bool({c.path for c in previous or []} - {c.path for c in current})


RINGING = ("incoming", "waiting")


def ringing(previous, current):
    """Return (calls that just started ringing, paths that just stopped)."""
    before = {c.path for c in previous or [] if c.state in RINGING}
    now = {c.path for c in current if c.state in RINGING}
    return [c for c in current if c.path in now - before], sorted(before - now)


LIVE = ("incoming", "waiting", "dialing", "alerting", "active", "held")


def primary_call(calls):
    """The call the big call view shows: a ringing one first, then the active one."""
    live = [c for c in calls if c.state in LIVE]
    for states in (RINGING, ("active", "dialing", "alerting"), ("held",)):
        for call in live:
            if call.state in states:
                return call
    return None


def call_status(state, seconds):
    if state == "active":
        h, rest = divmod(int(seconds), 3600)
        m, s = divmod(rest, 60)
        return f"Active · {h}:{m:02d}:{s:02d}" if h else f"Active · {m:02d}:{s:02d}"
    return {"dialing": "Calling…", "alerting": "Calling…", "incoming": "Incoming call",
            "waiting": "Waiting", "held": "On hold"}.get(state, state.capitalize())


def call_time(when, now):
    """Short, relative call times like the reference app: Today 09:05, Yesterday 21:21, Thursday, 2 Nov."""
    days = (now.date() - when.date()).days
    if days == 0:
        return when.strftime("Today %H:%M")
    if days == 1:
        return when.strftime("Yesterday %H:%M")
    if 1 < days < 7:
        return when.strftime("%A")
    return f"{when.day} {when.strftime('%b')}" + ("" if when.year == now.year else f" {when.year}")
