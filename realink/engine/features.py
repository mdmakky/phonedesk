from pathlib import Path

from .bus import EngineError
from .devices import DEVICE, device_path

PREFIX = "org.kde.kdeconnect.device."
MEDIA_ACTIONS = ("PlayPause", "Next", "Previous")


class Features:
    def __init__(self, bus, device_id):
        self.bus, self.device_id = bus, device_id

    def _path(self, plugin):
        return device_path(self.device_id, plugin)

    def _call(self, plugin, method, signature="()", args=()):
        return self.bus.call(self._path(plugin), PREFIX + plugin, method, signature, args)

    def _get(self, plugin, prop):
        return self.bus.get(self._path(plugin), PREFIX + plugin, prop)

    def has(self, name):
        try:
            return bool(self.bus.call(device_path(self.device_id), DEVICE, "hasPlugin",
                                      "(s)", ("kdeconnect_" + name,)))
        except EngineError:
            return False

    def battery(self):
        try:
            charge = self._get("battery", "charge")
            return (charge, self._get("battery", "isCharging")) if charge >= 0 else None
        except EngineError:
            return None

    def signal(self):
        """(bars 0-4, network type) or None."""
        try:
            bars = self._get("connectivity_report", "cellularNetworkStrength")
            kind = self._get("connectivity_report", "cellularNetworkType")
        except EngineError:
            return None
        return (min(bars, 4), kind) if bars >= 0 else None

    def ring(self):
        self._call("findmyphone", "ring")

    def send_files(self, paths):
        if paths:
            self._call("share", "shareUrls", "(as)", ([Path(p).as_uri() for p in paths],))

    def send_clipboard(self, text):
        # the D-Bus sendClipboard takes no content, so text goes through the share plugin
        if text:
            self._call("share", "shareText", "(s)", (text,))

    def media(self):
        try:
            return tuple(self._get("mprisremote", p) for p in ("title", "artist", "isPlaying"))
        except EngineError:
            return None

    def media_action(self, action):
        if action not in MEDIA_ACTIONS:
            raise ValueError(action)
        self._call("mprisremote", "sendAction", "(s)", (action,))

    def request_players(self):
        self._call("mprisremote", "requestPlayerList")

    def on_file_received(self, callback):
        self.bus.subscribe(self._path("share"), PREFIX + "share", "shareReceived",
                           lambda _p, args: callback(args[0]))

    def on_change(self, callback):
        for plugin, signal in (("battery", "refreshed"), ("mprisremote", "propertiesChanged")):
            self.bus.subscribe(self._path(plugin), PREFIX + plugin, signal,
                               lambda _p, _a: callback())
