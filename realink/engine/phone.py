"""The REA Link phone app, reached through LinkServer. Same shape as the other engine classes."""
import base64
import binascii
import hashlib
from pathlib import Path

from .bus import EngineError
import threading
from datetime import datetime

from .messages import Message, clean_number
from .notifications import Note
from .phonebook import Entry

ICON_CACHE = Path.home() / ".cache/realink/notify-icons"
LIMIT = 4000
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class Companion:
    def __init__(self, server):
        self.server, self.phones, self.callbacks = server, {}, []
        self.sms_callbacks, self.latest = [], {}  # thread -> newest Message
        self.book, self.book_ready = None, threading.Event()

    def on_change(self, callback):
        self.callbacks.append(callback)

    def _changed(self):
        for callback in self.callbacks:
            callback()

    def handle(self, kind, data):
        """Feed server events here, on the UI thread."""
        if kind == "online":
            self.phones[data["id"]] = {**data, "battery": None, "notes": {}, "access": None}
        elif kind == "offline":
            self.phones.pop(data.get("id"), None)
            self.latest.clear()
        elif kind == "message" and data.get("phone") in self.phones:
            phone = self.phones[data["phone"]]
            level, charging = data.get("level"), data.get("charging")
            kind = data.get("type")
            if kind == "battery" and isinstance(level, int) and 0 <= level <= 100 \
                    and isinstance(charging, bool):
                phone["battery"] = (level, charging)
            elif kind == "notifications.all" and isinstance(data.get("items"), list):
                phone["notes"] = {}
                for item in data["items"]:
                    self._add_note(phone, item)
            elif kind == "notification.posted":
                phone["notes"].pop(data.get("id"), None)  # re-insert so it counts as newest
                self._add_note(phone, data)
            elif kind == "notification.removed":
                phone["notes"].pop(data.get("id"), None)
            elif kind == "notifications.access" and isinstance(data.get("granted"), bool):
                phone["access"] = data["granted"]
            elif kind in ("sms.conversations", "sms.thread", "sms.changed"):
                for message in filter(None, map(_message, data.get("items") or [])):
                    newest = self.latest.get(message.thread)
                    if newest is None or message.date >= newest.date:
                        self.latest[message.thread] = message
                    for callback in self.sms_callbacks:
                        callback(message)
                return  # the pages listen to messages themselves
            elif kind == "phonebook":
                self.book = (_entries(data.get("contacts"), contact=True), _entries(data.get("calls")))
                self.book_ready.set()
                return
        else:
            return
        self._changed()

    @staticmethod
    def _add_note(phone, item):
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            return
        text = {k: item[k][:LIMIT] if isinstance(item.get(k), str) else "" for k in ("app", "title", "text")}
        flags = {k: item.get(k) is True for k in ("dismissable", "replyable")}
        phone["notes"][item["id"]] = {"id": item["id"], **text, **flags, "icon": item.get("icon")}

    def notes(self):
        phone = self.active()
        return list(phone["notes"].values()) if phone else []

    def forget_note(self, note_id):
        phone = self.active()
        if phone and phone["notes"].pop(note_id, None) is not None:
            self._changed()

    def notification_access(self):
        phone = self.active()
        return phone["access"] if phone else None

    def send(self, message):
        phone = self.active()
        if not phone or not self.server.send(phone["id"], message):
            raise EngineError("The REA Link phone app is not connected")

    def active(self):
        return next(iter(self.phones.values()), None)

    def battery(self):
        phone = self.active()
        return phone["battery"] if phone else None

    def ring(self):
        self.send({"type": "ring"})

    def phonebook(self, timeout=20):
        """(contacts, call history) from the phone. Blocks: call it off the UI thread."""
        self.book_ready.clear()
        self.send({"type": "phonebook.request"})
        if not self.book_ready.wait(timeout):
            raise EngineError("The phone did not send its contacts and calls")
        return self.book


def _message(item):
    """A phone message object, or None if it is not well formed."""
    if not isinstance(item, dict):
        return None
    numbers = item.get("numbers")
    fields = (item.get("thread"), item.get("uid"), item.get("date"))
    if not all(isinstance(f, int) for f in fields) or not isinstance(numbers, list) \
            or not all(isinstance(n, str) for n in numbers):
        return None
    return Message(item["thread"], item["uid"], str(item.get("body") or "")[:LIMIT], tuple(numbers),
                   item["date"], item.get("incoming") is True, item.get("read") is True)


def _entries(items, contact=False):
    out = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        if contact:
            numbers = item.get("numbers")
            if isinstance(item.get("name"), str) and isinstance(numbers, list):
                out.append(Entry(item["name"], tuple(n for n in numbers if isinstance(n, str)), "", None))
        elif isinstance(item.get("number"), str) and isinstance(item.get("date"), int):
            kind = item.get("kind") if item.get("kind") in ("Incoming", "Outgoing", "Missed") else ""
            name = item.get("name") if isinstance(item.get("name"), str) else ""
            out.append(Entry(name, (item["number"],), kind, datetime.fromtimestamp(item["date"] / 1000)))
    return out


class CompanionMessages:
    """The same methods the Messages page calls on the KDE Connect engine."""

    def __init__(self, companion):
        self.companion = companion

    def conversations(self):
        return sorted(self.companion.latest.values(), key=lambda m: m.date, reverse=True)

    def request_all(self):
        self.companion.send({"type": "sms.conversations.request"})

    def request_thread(self, thread, count=50):
        self.companion.send({"type": "sms.thread.request", "thread": thread, "count": min(count, 200)})

    def on_message(self, callback):
        self.companion.sms_callbacks.append(callback)

    def on_attachment(self, callback):
        pass  # shortcut: no MMS pictures from the phone app yet, add with MMS support

    def request_attachment(self, attachment):
        raise EngineError("Pictures are not supported by the phone app yet")

    def _send(self, numbers, text, files):
        if files:
            raise EngineError("Sending pictures is not supported by the phone app yet")
        if not text.strip():
            return False
        self.companion.send({"type": "sms.send", "numbers": list(numbers), "text": text})
        return True

    def reply(self, thread, text, files=()):
        newest = self.companion.latest.get(thread)
        if newest is None:
            raise EngineError("Unknown conversation")
        return self._send(newest.numbers, text, files)

    def send(self, number, text, files=()):
        if not text.strip() and not files:
            return False
        return self._send([clean_number(number)], text, files)


def _icon_file(data, cache):
    """Write a base64 PNG once and return its path, or "" if it is not a PNG."""
    if not isinstance(data, str) or not data:
        return ""
    try:
        png = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError):
        return ""
    if not png.startswith(PNG_MAGIC):
        return ""
    path = cache / (hashlib.sha256(png).hexdigest() + ".png")
    if not path.is_file():
        try:
            cache.mkdir(parents=True, exist_ok=True)
            path.write_bytes(png)
        except OSError:
            return ""
    return str(path)


class CompanionNotifications:
    """The same methods the side panel calls on the KDE Connect notifications engine."""

    def __init__(self, companion, cache=ICON_CACHE):
        self.companion, self.cache = companion, cache

    def list(self):
        return [Note(n["id"], n["app"], n["title"], n["text"], _icon_file(n["icon"], self.cache),
                     n["dismissable"], n["id"] if n["replyable"] else "")
                for n in reversed(self.companion.notes())]

    def dismiss(self, note_id):
        self.companion.send({"type": "notification.dismiss", "id": note_id})
        self.companion.forget_note(note_id)  # hide now; the phone's "removed" confirms it later

    def reply(self, note_id, message):
        if message.strip():
            self.companion.send({"type": "notification.reply", "id": note_id, "text": message})

    def clear(self):
        for note in self.list():
            if note.dismissable:
                self.dismiss(note.id)

    def on_change(self, callback):
        self.companion.on_change(callback)
