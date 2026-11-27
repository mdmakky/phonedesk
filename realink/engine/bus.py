from gi.repository import Gio, GLib

SERVICE = "org.kde.kdeconnect"


class EngineError(Exception):
    pass


class Bus:
    def __init__(self, service=SERVICE, system=False):
        self._service = service
        try:
            self._conn = Gio.bus_get_sync(Gio.BusType.SYSTEM if system else Gio.BusType.SESSION)
        except GLib.Error as e:
            raise EngineError(e.message) from e

    def call(self, path, iface, method, signature="()", args=(), timeout_ms=5000):
        try:
            result = self._conn.call_sync(
                self._service, path, iface, method, GLib.Variant(signature, args),
                None, Gio.DBusCallFlags.NONE, timeout_ms, None)
        except GLib.Error as e:
            raise EngineError(e.message) from e
        values = result.unpack()
        return values[0] if values else None

    def get(self, path, iface, prop):
        return self.call(path, "org.freedesktop.DBus.Properties", "Get", "(ss)", (iface, prop))

    def subscribe(self, path, iface, signal, callback):
        self._conn.signal_subscribe(
            self._service, iface, signal, path, None, Gio.DBusSignalFlags.NONE,
            lambda _c, _s, obj, _i, _n, params: callback(obj, params.unpack()))
