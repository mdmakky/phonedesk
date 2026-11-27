"""SMS through KDE Connect. Message struct order is from conversationmessage.h (v26.08)."""
import re
from dataclasses import dataclass

from gi.repository import GLib

from .bus import EngineError
from .devices import device_path

IFACE = "org.kde.kdeconnect.device.conversations"
INBOX = 1


@dataclass(frozen=True)
class Message:
    thread: int
    uid: int
    body: str
    numbers: tuple
    date: int  # milliseconds since the epoch
    incoming: bool
    read: bool


def parse(raw):
    _event, body, addresses, date, kind, read, thread, uid = raw[:8]
    return Message(thread, uid, body, tuple(a[0] for a in addresses), date, kind == INBOX, bool(read))


class Messages:
    def __init__(self, bus, device_id):
        self.bus = bus
        self.path = device_path(device_id)  # conversations live on the device object

    def _call(self, method, signature="()", args=()):
        return self.bus.call(self.path, IFACE, method, signature, args)

    def request_all(self):
        self._call("requestAllConversationThreads")

    def conversations(self):
        latest = [parse(raw) for raw in self._call("activeConversations") or []]
        return sorted(latest, key=lambda m: m.date, reverse=True)

    def request_thread(self, thread, count=50):
        self._call("requestConversation", "(xii)", (thread, 0, count))

    def on_message(self, callback):
        for signal in ("conversationCreated", "conversationUpdated"):
            self.bus.subscribe(self.path, IFACE, signal, lambda _p, args: callback(parse(args[0])))

    def reply(self, thread, text):
        if not text.strip():
            return False
        self._call("replyToConversation", "(xsav)", (thread, text, []))
        return True

    def send(self, number, text):
        if not text.strip():
            return False
        number = re.sub(r"[\s\-()]", "", number)
        if not re.fullmatch(r"\+?[0-9*#]+", number):
            raise EngineError("Enter a phone number")
        self._call("sendWithoutConversation", "(avsav)", ([GLib.Variant("(s)", (number,))], text, []))
        return True
