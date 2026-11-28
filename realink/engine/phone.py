"""The REA Link phone app, reached through LinkServer. Same shape as the other engine classes."""
import base64
import binascii
import hashlib
from pathlib import Path

from .bus import EngineError
from .notifications import Note

ICON_CACHE = Path.home() / ".cache/realink/notify-icons"
LIMIT = 4000
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class Companion:
    def __init__(self, server):
        self.server, self.phones, self.callbacks = server, {}, []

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
