"""The REA Link phone app, reached through LinkServer. Same shape as the other engine classes."""
from .bus import EngineError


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
            self.phones[data["id"]] = {**data, "battery": None}
        elif kind == "offline":
            self.phones.pop(data.get("id"), None)
        elif kind == "message" and data.get("phone") in self.phones:
            phone = self.phones[data["phone"]]
            level, charging = data.get("level"), data.get("charging")
            if data.get("type") == "battery" and isinstance(level, int) and 0 <= level <= 100 \
                    and isinstance(charging, bool):
                phone["battery"] = (level, charging)
        else:
            return
        self._changed()

    def active(self):
        return next(iter(self.phones.values()), None)

    def battery(self):
        phone = self.active()
        return phone["battery"] if phone else None

    def ring(self):
        phone = self.active()
        if not phone or not self.server.send(phone["id"], {"type": "ring"}):
            raise EngineError("The REA Link phone app is not connected")
