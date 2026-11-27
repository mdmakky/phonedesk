from dataclasses import dataclass

from .bus import EngineError
from .devices import device_path

IFACE = "org.kde.kdeconnect.device.notifications"
NOTE = IFACE + ".notification"


@dataclass(frozen=True)
class Note:
    id: str
    app: str
    title: str
    text: str
    icon_path: str
    dismissable: bool
    reply_id: str


class Notifications:
    def __init__(self, bus, device_id):
        self.bus = bus
        self.path = device_path(device_id, "notifications")

    def list(self):
        notes = []
        for id in self.bus.call(self.path, IFACE, "activeNotifications") or []:
            try:
                notes.append(Note(id, *(self.bus.get(f"{self.path}/{id}", NOTE, p) for p in
                             ("appName", "title", "text", "iconPath", "dismissable", "replyId"))))
            except EngineError:
                continue  # removed while being read
        return notes

    def dismiss(self, note_id):
        self.bus.call(f"{self.path}/{note_id}", NOTE, "dismiss")

    def clear(self):
        for note in self.list():
            if note.dismissable:
                self.dismiss(note.id)

    def reply(self, note_id, message):
        if message.strip():
            self.bus.call(f"{self.path}/{note_id}", NOTE, "sendReply", "(s)", (message,))

    def on_change(self, callback):
        for signal in ("notificationPosted", "notificationUpdated",
                       "notificationRemoved", "allNotificationsRemoved"):
            self.bus.subscribe(self.path, IFACE, signal, lambda _p, _a: callback())
