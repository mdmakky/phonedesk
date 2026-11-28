"""SMS through KDE Connect. Message struct order is from conversationmessage.h (v26.08)."""
import re
from pathlib import Path
from dataclasses import dataclass

from gi.repository import GLib

from .bus import EngineError
from .devices import device_path

IFACE = "org.kde.kdeconnect.device.conversations"
INBOX = 1


@dataclass(frozen=True)
class Attachment:
    part: int
    mime: str
    thumbnail: str  # base64, may be empty
    uid: str


@dataclass(frozen=True)
class Message:
    thread: int
    uid: int
    body: str
    numbers: tuple
    date: int  # milliseconds since the epoch
    incoming: bool
    read: bool
    attachments: tuple = ()


def parse(raw):
    _event, body, addresses, date, kind, read, thread, uid = raw[:8]
    attachments = tuple(Attachment(*a[:4]) for a in (raw[9] if len(raw) > 9 else ()))
    return Message(thread, uid, body, tuple(a[0] for a in addresses), date, kind == INBOX, bool(read),
                   attachments)


def clean_number(number):
    number = re.sub(r"[\s\-()]", "", number)
    if not re.fullmatch(r"\+?[0-9*#]+", number):
        raise EngineError("Enter a phone number")
    return number


def is_new_sms(message, since, seen):
    """True once for each unread incoming message that arrived after `since` (ms)."""
    if not message.incoming or message.read or message.date <= since or message.uid in seen:
        return False
    seen.add(message.uid)
    return True


def _urls(files):
    return [GLib.Variant("s", Path(f).as_uri()) for f in files]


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

    def request_attachment(self, attachment):
        self._call("requestAttachmentFile", "(xs)", (attachment.part, attachment.uid))

    def on_attachment(self, callback):
        self.bus.subscribe(self.path, IFACE, "attachmentReceived",
                           lambda _p, args: callback(args[0], args[1]))

    def reply(self, thread, text, files=()):
        if not text.strip() and not files:
            return False
        self._call("replyToConversation", "(xsav)", (thread, text, _urls(files)))
        return True

    def send(self, number, text, files=()):
        if not text.strip() and not files:
            return False
        number = clean_number(number)
        self._call("sendWithoutConversation", "(avsav)",
                   ([GLib.Variant("(s)", (number,))], text, _urls(files)))
        return True
