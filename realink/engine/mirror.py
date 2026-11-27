"""Screen mirroring and phone apps through scrcpy and adb over wireless debugging."""
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .bus import EngineError

DEFAULT_ROOT = Path.home() / ".local/share/realink/scrcpy"
ENABLE = "Turn on Developer options > Wireless debugging on the phone"


@dataclass(frozen=True)
class App:
    name: str
    package: str


def parse_apps(text):
    found = re.findall(r"^\s*[-*]\s+(.+?)\s+([A-Za-z]\w*(?:\.\w+)+)\s*$", text, re.M)
    return sorted((App(*pair) for pair in found), key=lambda a: a.name.lower())


class Mirror:
    def __init__(self, root=DEFAULT_ROOT, run=subprocess.run):
        self.scrcpy, self.adb, self._run = f"{root}/scrcpy", f"{root}/adb", run

    def installed(self):
        return Path(self.scrcpy).is_file() and Path(self.adb).is_file()

    def _output(self, args, timeout=30, **kwargs):
        try:
            done = self._run(args, capture_output=True, text=True, timeout=timeout, **kwargs)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise EngineError(f"{Path(args[0]).name} did not respond: {e}") from e
        return done.stdout + done.stderr

    def serial(self, addresses):
        """The authorised adb device that is the paired phone, or None."""
        for line in self._output([self.adb, "devices"]).splitlines():
            serial, _, state = line.partition("\t")
            if state.strip() == "device" and serial.rsplit(":", 1)[0] in addresses:
                return serial
        return None

    def pair(self, address, code):
        address, code = address.strip(), code.strip()
        if not re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}:\d{1,5}", address):
            raise EngineError("Enter the IP:port shown on the phone")
        if not re.fullmatch(r"\d{6}", code):
            raise EngineError("Enter the 6 digit pairing code")
        output = self._output([self.adb, "pair", address], input=code + "\n")
        if "Successfully paired" not in output:
            raise EngineError("Pairing failed. Open a new pairing code on the phone and retry.")

    def connect(self, addresses):
        for line in self._output([self.adb, "mdns", "services"]).splitlines():
            parts = line.split()
            if len(parts) >= 3 and "_adb-tls-connect" in parts[1] and parts[2].rsplit(":", 1)[0] in addresses:
                if "connected to" in self._output([self.adb, "connect", parts[2]]):
                    return
        raise EngineError(f"Could not reach the phone. {ENABLE}, and pair once.")

    def apps(self, serial):
        return parse_apps(self._output([self.scrcpy, f"--serial={serial}", "--list-apps"], timeout=90))

    def command(self, serial, app=None):
        if app is None:
            return [self.scrcpy, f"--serial={serial}", "--window-title=Phone screen"]
        if not re.fullmatch(r"[A-Za-z]\w*(\.\w+)+", app.package):
            raise EngineError("Unknown app")
        return [self.scrcpy, f"--serial={serial}", "--new-display", f"--start-app={app.package}",
                f"--window-title={app.name}"]
