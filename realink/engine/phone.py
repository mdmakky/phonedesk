"""The PhoneDesk phone app, reached through LinkServer. Same shape as the other engine classes."""
import base64
import binascii
import hashlib
import re
from pathlib import Path

from .bus import EngineError
import threading
from datetime import datetime

from .messages import Message, clean_number
from .notifications import Note
from .phonebook import Entry
from ..link.transfer import CHUNK, Incoming, chunks, new_id

ICON_CACHE = Path.home() / ".cache/realink/notify-icons"
PHOTO_CACHE = Path.home() / ".cache/realink/phone-photos"
ART_CACHE = Path.home() / ".cache/realink/media-art"
JPEG_MAGIC = b"\xff\xd8\xff"
DOWNLOADS = Path.home() / "Downloads"
LIMIT = 4000
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class Companion:
    def __init__(self, server):
        self.server, self.phones, self.callbacks = server, {}, []
        self.sms_callbacks, self.latest = [], {}  # thread -> newest Message
        self.book, self.book_ready = None, threading.Event()
        self.waiters = {}  # (reply type, id) -> [Event, reply]
        self.downloads, self.incoming, self.file_callbacks, self.clip_callbacks = DOWNLOADS, None, [], []
        self.mirror_callbacks, self.note_callbacks, self.shot_callbacks = [], [], []
        self.art_cache = ART_CACHE
        self.url_callbacks, self.preferred = [], None
        self.fetches, self.transfers = {}, {}  # fetch id -> Incoming; transfer id -> fetch id
        self.camera_callbacks = []

    def on_change(self, callback):
        self.callbacks.append(callback)

    def _changed(self):
        for callback in self.callbacks:
            callback()

    def handle(self, kind, data):
        """Feed server events here, on the UI thread."""
        if kind == "online":
            self.phones[data["id"]] = {**data, "battery": None, "notes": {}, "access": None, "photos": [],
                                       "status": {}}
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
                fresh = phone["notes"].pop(data.get("id"), None) is None  # re-insert so it counts as newest
                self._add_note(phone, data)
                if fresh and data.get("id") in phone["notes"]:
                    for callback in self.note_callbacks:
                        callback("posted", phone["notes"][data["id"]])
            elif kind == "notification.removed":
                gone = phone["notes"].pop(data.get("id"), None)
                if gone:
                    for callback in self.note_callbacks:
                        callback("removed", gone)
            elif kind == "status":
                phone["status"] = _status(data)
            elif kind == "media.art":
                phone["art"] = self._art_file(data.get("data"))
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
            elif kind in ("photo.thumb", "photo.full"):
                waiter = self.waiters.get((kind, data.get("id")))
                if waiter:
                    waiter[1] = data
                    waiter[0].set()
                return
            elif kind == "photos" and isinstance(data.get("items"), list):
                phone["photos"] = [p for p in data["items"] if isinstance(p, dict) and isinstance(p.get("id"), int)
                                   and isinstance(p.get("date"), int)]
                waiter = self.waiters.get(("photos", None))
                if waiter:
                    waiter[1] = data
                    waiter[0].set()
            elif kind == "files":
                waiter = self.waiters.get(("files", data.get("path")))
                if waiter:
                    waiter[1] = data
                    waiter[0].set()
                return
            elif kind == "files.error":
                waiter = self.waiters.get(("file.got", data.get("for")))
                if waiter:
                    waiter[1] = {"error": str(data.get("error") or "failed")}
                    waiter[0].set()
                return
            elif kind in ("file.begin", "file.chunk", "file.end") and self._fetched(kind, data):
                return
            elif kind in ("file.begin", "file.chunk", "file.end"):
                self._file(kind, data)
                return
            elif kind == "clipboard":
                if isinstance(data.get("text"), str):
                    for callback in self.clip_callbacks:
                        callback(data["text"][:1024 * 1024])
                return
            elif kind == "apps":
                waiter = self.waiters.get(("apps", None))
                if waiter:
                    waiter[1] = data
                    waiter[0].set()
                return
            elif kind == "url.open":
                url = data.get("url")
                # only web pages: a link must never open a local file or run script
                if isinstance(url, str) and len(url) <= 2048 and re.fullmatch(r"https?://\S+", url):
                    for callback in self.url_callbacks:
                        callback(url)
                return
            elif kind == "wallpaper":
                colours = data.get("colors")
                phone["wallpaper"] = [c for c in colours if isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c)][:3] \
                    if isinstance(colours, list) else []
            elif kind == "photo.new":
                photo_id = data.get("id")
                if isinstance(photo_id, int) and not isinstance(photo_id, bool):
                    shot = {"id": photo_id, "name": str(data.get("name") or "Screenshot")[:200]}
                    for callback in self.shot_callbacks:
                        callback(shot)
                return
            elif kind == "camera.stopped":
                reason = data.get("reason")
                for callback in self.camera_callbacks:
                    callback(reason if isinstance(reason, str) else "")
                return
            elif kind == "mirror.stopped":
                reason = data.get("reason")
                for callback in self.mirror_callbacks:
                    callback(reason if isinstance(reason, str) else "")
                return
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
            raise EngineError("The PhoneDesk phone app is not connected")

    def active(self):
        """The phone the user picked when it is connected, else the first connected one."""
        return self.phones.get(self.preferred) or next(iter(self.phones.values()), None)

    def battery(self):
        phone = self.active()
        return phone["battery"] if phone else None

    def ring(self):
        self.send({"type": "ring"})

    def _status(self, key):
        phone = self.active()
        return phone["status"].get(key) if phone else None

    def dnd(self):
        return self._status("dnd")

    def ringer(self):
        return self._status("ringer")

    def signal(self):
        return self._status("signal")

    def media(self):
        return self._status("media")

    def set_dnd(self, on):
        self.send({"type": "dnd.set", "on": bool(on)})

    def set_ringer(self, mode):
        if mode not in (0, 1, 2):
            raise ValueError(mode)
        self.send({"type": "ringer.set", "mode": mode})

    def media_action(self, action):
        if action not in ("PlayPause", "Next", "Previous"):
            raise ValueError(action)
        self.send({"type": "media.action", "action": action})

    def mirror_start(self, max_side=1280, fps=30):
        """The phone asks its user for consent, then opens the video connection to LinkServer."""
        self.send({"type": "mirror.start", "max": max_side, "fps": fps})

    def mirror_stop(self):
        self.send({"type": "mirror.stop"})

    def on_url(self, callback):
        """callback(url): the user shared a web link on the phone to open here."""
        self.url_callbacks.append(callback)

    def wallpaper(self):
        """Up to three "#rrggbb" colours of the phone's wallpaper, main colour first."""
        phone = self.active()
        return phone.get("wallpaper", []) if phone else []

    def on_screenshot(self, callback):
        """callback({id, name}): the phone just saved a screenshot."""
        self.shot_callbacks.append(callback)

    def on_note(self, callback):
        """callback(kind, note): "posted" for a notification new on the phone, "removed" when it goes."""
        self.note_callbacks.append(callback)

    def camera_start(self, facing="back", max_side=1280, fps=30):
        """The phone's camera as a PC webcam; video comes on the video connection with kind camera."""
        if facing not in ("back", "front"):
            raise ValueError(facing)
        self.send({"type": "camera.start", "facing": facing, "max": max_side, "fps": fps})

    def camera_stop(self):
        self.send({"type": "camera.stop"})

    def on_camera_stopped(self, callback):
        """callback(reason): the phone stopped the camera, or could not start it."""
        self.camera_callbacks.append(callback)

    def on_mirror_stopped(self, callback):
        """callback(reason): the phone ended mirroring or its user declined it."""
        self.mirror_callbacks.append(callback)

    def touch(self, phase, x, y):
        """Live touch from the mirror window: down, then moves as the pointer moves, then up."""
        if phase not in ("down", "move", "up"):
            raise ValueError(phase)
        self.send({"type": "input.touch", "phase": phase, "x": _unit(x), "y": _unit(y)})

    def tap(self, x, y):
        self.send({"type": "input.tap", "x": _unit(x), "y": _unit(y)})

    def long_press(self, x, y):
        self.send({"type": "input.long", "x": _unit(x), "y": _unit(y)})

    def swipe(self, x1, y1, x2, y2, ms):
        self.send({"type": "input.swipe", "x1": _unit(x1), "y1": _unit(y1), "x2": _unit(x2), "y2": _unit(y2),
                   "ms": max(1, min(int(ms), 5000))})

    def key(self, name):
        if name not in KEYS:
            raise ValueError(name)
        self.send({"type": "input.key", "key": name})

    def type_text(self, text):
        if text:
            self.send({"type": "input.text", "text": str(text)[:1000]})

    def apps(self, timeout=20):
        """([(package, name, png bytes or None)] launchable on the phone, [recently used packages, newest first]).
        Blocks: call it off the UI thread."""
        reply = self.ask({"type": "apps.request"}, "apps", None, timeout)
        out = []
        for item in reply.get("items") or []:
            if not isinstance(item, dict) or not isinstance(item.get("package"), str):
                continue
            try:
                icon = base64.b64decode(item.get("icon") or "", validate=True)
            except (binascii.Error, ValueError):
                icon = b""
            out.append((item["package"], str(item.get("name") or item["package"]),
                        icon if icon.startswith(PNG_MAGIC) else None))
        listed = {package for package, _name, _icon in out}
        recent = [p for p in reply.get("recent") or [] if isinstance(p, str) and p in listed]
        return out, recent

    def open_app(self, package):
        self.send({"type": "app.open", "package": package})

    def _art_file(self, data):
        """Album art as a cached JPEG path, or None when the phone has none or sent something else."""
        try:
            jpeg = base64.b64decode(data or "", validate=True)
        except (binascii.Error, ValueError):
            return None
        if not jpeg.startswith(JPEG_MAGIC):
            return None
        path = self.art_cache / (hashlib.sha256(jpeg).hexdigest() + ".jpg")
        try:
            self.art_cache.mkdir(parents=True, exist_ok=True)
            if not path.is_file():
                path.write_bytes(jpeg)
        except OSError:
            return None
        return str(path)

    def player(self):
        """{title, artist, playing, app, position, duration} of the phone's media, or None."""
        return self._status("player")

    def volume(self):
        """(level, max) of the phone's media volume, or None."""
        return self._status("volume")

    def art(self):
        phone = self.active()
        return phone.get("art") if phone else None

    def seek(self, ms):
        self.send({"type": "media.seek", "ms": max(0, int(ms))})

    def set_volume(self, level):
        if not isinstance(level, int) or level < 0:
            raise ValueError(level)
        self.send({"type": "volume.set", "level": level})

    def _fetched(self, kind, data):
        """A file the Files tab asked for: goes to its folder, not Downloads. True when handled."""
        if kind == "file.begin" and data.get("for") in self.fetches:
            self.transfers[data.get("id")] = data["for"]
        fetch_id = self.transfers.get(data.get("id"))
        if fetch_id is None:
            return False
        incoming = self.fetches[fetch_id]
        if kind == "file.begin":
            incoming.begin(data.get("id"), data.get("name"), data.get("size"))
        elif kind == "file.chunk":
            incoming.chunk(data.get("id"), data.get("data"))
        else:
            self.transfers.pop(data.get("id"), None)
            path = incoming.end(data.get("id"))
            waiter = self.waiters.get(("file.got", fetch_id))
            if waiter:
                waiter[1] = {"path": str(path)} if path else {"error": "the file did not arrive whole"}
                waiter[0].set()
        return True

    def files(self, path, timeout=20):
        """Entries of a folder on the phone: [{name, dir, size, mtime}]. Blocks: call it off the UI thread."""
        reply = self.ask({"type": "files.list", "path": path}, "files", path, timeout)
        error = reply.get("error")
        if error == "access":
            raise EngineError("Allow All files access for PhoneDesk on the phone")
        if error:
            raise EngineError("That folder is not on the phone any more")
        out = []
        for item in reply.get("items") or []:
            name = item.get("name") if isinstance(item, dict) else None
            if not isinstance(name, str) or not name or "/" in name or name in (".", ".."):
                continue
            number = lambda key: item.get(key) if isinstance(item.get(key), int) and not isinstance(item.get(key), bool) else 0
            out.append({"name": name, "dir": item.get("dir") is True, "size": number("size"), "mtime": number("mtime")})
        return out

    def fetch_file(self, path, folder, timeout=300):
        """Copy one phone file into folder and return its local path. Blocks: call it off the UI thread."""
        fetch_id = new_id()
        self.fetches[fetch_id] = Incoming(folder)
        try:
            reply = self.ask({"type": "files.get", "path": path, "id": fetch_id}, "file.got", fetch_id, timeout)
        finally:
            self.fetches.pop(fetch_id, None)
        if reply.get("error"):
            raise EngineError(f"Could not get the file: {reply['error']}")
        return reply["path"]

    def _file(self, kind, data):
        if self.incoming is None or self.incoming.folder != self.downloads:
            self.incoming = Incoming(self.downloads)
        if kind == "file.begin":
            self.incoming.begin(data.get("id"), data.get("name"), data.get("size"))
        elif kind == "file.chunk":
            self.incoming.chunk(data.get("id"), data.get("data"))
        else:
            path = self.incoming.end(data.get("id"))
            if path:
                for callback in self.file_callbacks:
                    callback(path)

    def on_file(self, callback):
        self.file_callbacks.append(callback)

    def on_clipboard(self, callback):
        self.clip_callbacks.append(callback)

    def ask(self, message, reply_type, reply_id, timeout):
        """Send and wait for the matching reply. Blocks: call it off the UI thread."""
        waiter = self.waiters[(reply_type, reply_id)] = [threading.Event(), None]
        try:
            self.send(message)
            if not waiter[0].wait(timeout):
                raise EngineError("The phone did not answer")
            return waiter[1]
        finally:
            self.waiters.pop((reply_type, reply_id), None)

    def phonebook(self, timeout=20):
        """(contacts, call history) from the phone. Blocks: call it off the UI thread."""
        self.book_ready.clear()
        self.send({"type": "phonebook.request"})
        if not self.book_ready.wait(timeout):
            raise EngineError("The phone did not send its contacts and calls")
        return self.book


KEYS = ("back", "home", "recents", "notifications", "quick_settings", "enter", "backspace")


def _unit(value):
    return round(min(max(float(value), 0.0), 1.0), 4)


def _status(data):
    """Phone state in the shapes the side panel already uses; anything malformed becomes unknown."""
    out = {}
    if isinstance(data.get("dnd"), bool):
        out["dnd"] = data["dnd"]
    if data.get("ringer") in (0, 1, 2) and not isinstance(data.get("ringer"), bool):
        out["ringer"] = data["ringer"]
    signal = data.get("signal")
    if isinstance(signal, dict) and signal.get("bars") in range(5) and isinstance(signal.get("type"), str):
        out["signal"] = (signal["bars"], signal["type"])
    media = data.get("media")
    if isinstance(media, dict) and isinstance(media.get("title"), str) and isinstance(media.get("playing"), bool):
        out["media"] = (media["title"][:200], str(media.get("artist") or "")[:200], media["playing"])

        def ms(key):
            value = media.get(key)
            return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None

        out["player"] = {"title": out["media"][0], "artist": out["media"][1], "playing": media["playing"],
                         "app": str(media.get("app") or "")[:100], "position": ms("position"), "duration": ms("duration")}
    volume = data.get("volume")
    if isinstance(volume, dict):
        level, top = volume.get("level"), volume.get("max")
        if all(isinstance(v, int) and not isinstance(v, bool) for v in (level, top)) and 0 <= level <= top and top > 0:
            out["volume"] = (level, top)
    return out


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
    """What the Messages page calls: conversations, threads, sending and replies."""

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
    """What the side panel calls: list, dismiss, reply and clear."""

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


class CompanionPhotos:
    """Recent phone photos. Thumbnails and originals are cached in a private folder."""

    def __init__(self, companion, cache=PHOTO_CACHE):
        self.companion, self.cache = companion, Path(cache)

    def request(self, count=100):
        self.companion.send({"type": "photos.request", "count": min(count, 200)})

    def fetch(self, count=100, timeout=20):
        """Ask for the newest photos and wait for the list. Blocks."""
        self.companion.ask({"type": "photos.request", "count": min(count, 200)}, "photos", None, timeout)
        return self.items()

    def items(self):
        phone = self.companion.active()
        return phone["photos"] if phone else []

    def _fetch(self, kind, photo_id, timeout):
        name = f"{kind}-{photo_id}.jpg"
        path = self.cache / name
        if path.is_file():
            return str(path)
        reply = self.companion.ask({"type": f"photo.{kind}.request", "id": photo_id}, f"photo.{kind}", photo_id, timeout)
        if reply.get("error"):
            raise EngineError(str(reply["error"]))
        try:
            data = base64.b64decode(reply.get("data") or "", validate=True)
        except (binascii.Error, ValueError) as e:
            raise EngineError("The phone sent a damaged picture") from e
        self.cache.mkdir(parents=True, exist_ok=True, mode=0o700)
        part = path.with_suffix(".part")
        part.write_bytes(data)
        part.chmod(0o600)
        part.rename(path)
        return str(path)

    def thumbnail(self, photo_id, timeout=15):
        return self._fetch("thumb", photo_id, timeout)

    def full(self, photo_id, timeout=60):
        return self._fetch("full", photo_id, timeout)


def send_files(companion, paths, folder=""):
    """Blocks while sending: call it off the UI thread. folder: a phone folder from the Files tab,
    or "" for the phone's Downloads."""
    for path in map(Path, paths):
        tid = new_id()
        with path.open("rb") as f:
            begin = {"type": "file.begin", "id": tid, "name": path.name, "size": path.stat().st_size}
            companion.send({**begin, "dir": folder} if folder else begin)
            while block := f.read(CHUNK):
                for message in chunks(block, tid):
                    companion.send(message)
        companion.send({"type": "file.end", "id": tid})


def send_clipboard(companion, text):
    if text:
        companion.send({"type": "clipboard", "text": text[:1024 * 1024]})
