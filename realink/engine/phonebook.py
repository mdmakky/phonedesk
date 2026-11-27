"""Contacts and call history over Bluetooth PBAP. Held in memory only, never stored."""
import os
import quopri
import re
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime

from gi.repository import GLib

from .bus import EngineError

SERVICE = "org.bluez.obex"
ROOT = "/org/bluez/obex"
CLIENT = SERVICE + ".Client1"
BOOK = SERVICE + ".PhonebookAccess1"
TRANSFER = SERVICE + ".Transfer1"
KINDS = {"DIALED": "Outgoing", "RECEIVED": "Incoming", "MISSED": "Missed"}


@dataclass(frozen=True)
class Entry:
    name: str
    numbers: tuple
    kind: str
    when: datetime | None


def _value(params, value):
    if "QUOTED-PRINTABLE" in params.upper():
        value = quopri.decodestring(value.encode()).decode("utf-8", "replace")
    return re.sub(r"\\(.)", r"\1", value).strip()


def parse(text):
    text = text.replace("\r\n", "\n")
    soft_break = re.compile(r"(QUOTED-PRINTABLE[^\n]*)=\n")
    while soft_break.search(text):
        text = soft_break.sub(r"\1", text)
    text = re.sub(r"\n[ \t]", "", text)
    entries = []
    for block in re.findall(r"BEGIN:VCARD\n(.*?)END:VCARD", text, re.S):
        name, numbers, kind, when = "", [], "", None
        for line in block.split("\n"):
            key, _, value = line.partition(":")
            field, _, params = key.partition(";")
            field = field.upper()
            if field == "FN":
                name = _value(params, value)
            elif field == "TEL" and value.strip():
                numbers.append(value.strip())
            elif field == "X-IRMC-CALL-DATETIME":
                kind = KINDS.get(params.upper().replace("TYPE=", ""), "")
                try:
                    when = datetime.strptime(value.strip()[:15], "%Y%m%dT%H%M%S")
                except ValueError:
                    pass
        if name or numbers:
            entries.append(Entry(name, tuple(numbers), kind, when))
    return entries


def fetch(bus, address):
    """Return (contacts, history). Blocks for several seconds."""
    session = bus.call(ROOT, CLIENT, "CreateSession", "(sa{sv})",
                       (address, {"Target": GLib.Variant("s", "pbap")}), timeout_ms=60000)
    try:
        return _pull(bus, session, "pb"), _pull(bus, session, "cch")
    finally:
        bus.call(ROOT, CLIENT, "RemoveSession", "(o)", (session,))


def _pull(bus, session, book):
    bus.call(session, BOOK, "Select", "(ss)", ("int", book))
    handle, target = tempfile.mkstemp(prefix="realink-")  # private to this user
    os.close(handle)
    try:
        # PullAll returns (transfer, properties); Bus.call hands back the first
        transfer = bus.call(session, BOOK, "PullAll", "(sa{sv})",
                            (target, {"Format": GLib.Variant("s", "vcard30")}), timeout_ms=60000)
        for _ in range(300):
            try:
                status = bus.get(transfer, TRANSFER, "Status")
            except EngineError:
                break  # obexd removes a finished transfer
            if status == "error":
                raise EngineError("The phone refused contact access")
            if status == "complete":
                break
            time.sleep(0.2)
        else:
            raise EngineError("Timed out reading the phonebook")
        with open(target, encoding="utf-8", errors="replace") as f:
            return parse(f.read())
    finally:
        if os.path.exists(target):
            os.remove(target)


def name_lookup(contacts):
    """Return number -> contact name, falling back to the number itself."""
    def key(number):
        digits = re.sub(r"\D", "", number)
        # long numbers match on the tail so +880... and 0... agree
        return digits[-10:] if len(digits) >= 7 else number

    names = {key(n): c.name for c in contacts if c.name for n in c.numbers}
    return lambda number: names.get(key(number), number)
