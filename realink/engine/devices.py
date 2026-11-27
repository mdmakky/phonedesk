from dataclasses import dataclass

from .bus import EngineError

ROOT = "/modules/kdeconnect"
DAEMON = "org.kde.kdeconnect.daemon"
DEVICE = "org.kde.kdeconnect.device"
NOT_PAIRED, REQUESTED, REQUESTED_BY_PEER, PAIRED = range(4)


def device_path(device_id, plugin=""):
    path = f"{ROOT}/devices/{device_id}"
    return f"{path}/{plugin}" if plugin else path


@dataclass(frozen=True)
class Device:
    id: str
    name: str
    reachable: bool
    pair_state: int
    key: str


class Devices:
    def __init__(self, bus):
        self.bus = bus

    def list(self):
        found = []
        for id in self.bus.call(ROOT, DAEMON, "devices", "(bb)", (False, False)) or []:
            try:
                found.append(Device(id, *(self.bus.get(device_path(id), DEVICE, p) for p in
                             ("name", "isReachable", "pairState", "verificationKey"))))
            except EngineError:
                continue  # vanished between listing and reading
        return found

    def active(self):
        paired = [d for d in self.list() if d.pair_state == PAIRED]
        return max(paired, key=lambda d: d.reachable, default=None)

    def addresses(self, id):
        try:
            return list(self.bus.get(device_path(id), DEVICE, "reachableAddresses"))
        except EngineError:
            return []

    def _device_call(self, id, method):
        self.bus.call(device_path(id), DEVICE, method)

    def request_pair(self, id):
        self._device_call(id, "requestPairing")

    def accept(self, id):
        self._device_call(id, "acceptPairing")

    def cancel(self, id):
        self._device_call(id, "cancelPairing")

    def unpair(self, id):
        self._device_call(id, "unpair")

    def on_change(self, callback):
        notify = lambda _path, _args: callback()
        self.bus.subscribe(None, DAEMON, "deviceListChanged", notify)
        for signal in ("pairStateChanged", "reachableChanged", "pluginsChanged"):
            self.bus.subscribe(None, DEVICE, signal, notify)
