import re
from dataclasses import dataclass

from .bus import EngineError

SERVICE = "org.pipewire.Telephony"
ROOT = "/org/pipewire/Telephony"
AG = SERVICE + ".AudioGateway1"
CALL = SERVICE + ".Call1"
MANAGER = "org.freedesktop.DBus.ObjectManager"
NO_PHONE = "No phone on Bluetooth. Pair and connect it in Settings > Bluetooth."


@dataclass(frozen=True)
class Call:
    path: str
    number: str
    state: str


class Calls:
    def __init__(self, bus):
        self.bus = bus

    def _objects(self, path, iface):
        found = self.bus.call(path, MANAGER, "GetManagedObjects") or {}
        return {p: props[iface] for p, props in found.items() if iface in props}

    def _gateways(self):
        return list(self._objects(ROOT, AG))

    def available(self):
        try:
            return bool(self._gateways())
        except EngineError:
            return False

    def address(self):
        for props in self._objects(ROOT, AG).values():
            return props.get("Address")
        return None

    def list(self):
        return [Call(path, p.get("Name") or p.get("LineIdentification") or "Unknown", p.get("State", ""))
                for gateway in self._gateways()
                for path, p in self._objects(gateway, CALL).items()]

    def dial(self, number):
        number = re.sub(r"[\s\-()]", "", number)
        if not re.fullmatch(r"\+?[0-9*#]+", number):
            raise EngineError("Enter a phone number")
        gateways = self._gateways()
        if not gateways:
            raise EngineError(NO_PHONE)
        self.bus.call(gateways[0], AG, "Dial", "(s)", (number,))

    def send_tones(self, digits):
        if not re.fullmatch(r"[0-9*#]+", digits):
            raise ValueError(digits)
        self.bus.call(self._first(), AG, "SendTones", "(s)", (digits,))

    def hold(self):
        """Hold the active call and pick up a waiting one, or resume a held one."""
        self.bus.call(self._first(), AG, "HoldAndAnswer")

    def swap(self):
        self.bus.call(self._first(), AG, "SwapCalls")

    def _first(self):
        gateways = self._gateways()
        if not gateways:
            raise EngineError(NO_PHONE)
        return gateways[0]

    def answer(self, call_path):
        self.bus.call(call_path, CALL, "Answer")

    def hangup(self, call_path):
        self.bus.call(call_path, CALL, "Hangup")
