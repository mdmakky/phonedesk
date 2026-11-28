"""Screen mirroring and phone apps through scrcpy and adb over wireless debugging."""
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .bus import EngineError

DEFAULT_ROOT = Path.home() / ".local/share/realink/scrcpy"
ICON_JAR = Path(__file__).parent.parent / "android/icons.jar"
ICON_CACHE = Path.home() / ".cache/realink/icons"
ON_PHONE = "/data/local/tmp/realink"
PACKAGE = r"[A-Za-z]\w*(\.\w+)+"
ENABLE = "Turn on Developer options > Wireless debugging on the phone"


@dataclass(frozen=True)
class App:
    name: str
    package: str


def recent_packages(text, skip=()):
    """Packages from `dumpsys activity recents`, newest first."""
    found = []
    for package in re.findall(r"realActivity=\{?([\w.]+)/", text):
        if package not in found and package not in skip:
            found.append(package)
    return found


def launcher_entry(app, root, icon="phone-symbolic"):
    """A desktop launcher that opens one phone app in its own window.
    The adb port changes between sessions, so PhoneDesk finds the phone when it runs."""
    if not re.fullmatch(PACKAGE, app.package):
        raise ValueError(app.package)
    name = " ".join(app.name.split())
    return ("[Desktop Entry]\nType=Application\n"
            f"Name={name}\nComment=Phone app through PhoneDesk\n"
            f'Exec=env "PYTHONPATH={root}" python3 -m realink --open-app {app.package}\n'
            f"Icon={icon}\nTerminal=false\nCategories=Utility;\n")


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

    def icons(self, serial, packages, cache=ICON_CACHE, jar=ICON_JAR):
        """Return {package: png path}, drawing the missing ones on the phone."""
        # names reach the phone's shell, so only well-formed package names go through
        packages = [p for p in packages if re.fullmatch(PACKAGE, p)]
        missing = [p for p in packages if not (cache / f"{p}.png").is_file()]
        if missing and jar.is_file():
            cache.mkdir(parents=True, exist_ok=True)
            adb = [self.adb, "-s", serial]
            try:
                self._output([*adb, "push", str(jar), f"{ON_PHONE}/icons.jar"])
                self._output([*adb, "shell", f"CLASSPATH={ON_PHONE}/icons.jar app_process / Icons "
                              f"{ON_PHONE}/icons {' '.join(missing)}"], timeout=120)
                self._output([*adb, "pull", f"{ON_PHONE}/icons/.", str(cache)], timeout=120)
            finally:
                self._output([*adb, "shell", f"rm -rf {ON_PHONE}"])
        return {p: cache / f"{p}.png" for p in packages if (cache / f"{p}.png").is_file()}

    def _shell(self, serial, *args):
        return self._output([self.adb, "-s", serial, "shell", *args])

    def dnd(self, serial):
        return self._shell(serial, "settings", "get", "global", "zen_mode").strip() not in ("0", "")

    def set_dnd(self, serial, on):
        self._shell(serial, "cmd", "notification", "set_dnd", "on" if on else "off")

    def ringer(self, serial, jar=ICON_JAR):
        """0 silent, 1 vibrate, 2 normal; None if unknown."""
        found = re.search(r"ringer=(\d)", self._helper(serial, jar, "--ringer"))
        return int(found.group(1)) if found else None

    def set_ringer(self, serial, mode, jar=ICON_JAR):
        if mode not in (0, 1, 2):
            raise ValueError(mode)
        self._helper(serial, jar, f"--ringer {mode}")

    def _helper(self, serial, jar, arguments):
        if not jar.is_file():
            raise EngineError("Run realink/android/build.sh first")
        adb = [self.adb, "-s", serial]
        try:
            self._output([*adb, "push", str(jar), f"{ON_PHONE}/icons.jar"])
            return self._output([*adb, "shell", f"CLASSPATH={ON_PHONE}/icons.jar app_process / Icons {arguments}"])
        finally:
            self._output([*adb, "shell", f"rm -rf {ON_PHONE}"])

    def recent(self, serial):
        return recent_packages(self._shell(serial, "dumpsys", "activity", "recents"),
                               {"com.sec.android.app.launcher", "com.google.android.apps.nexuslauncher",
                                "com.android.launcher3"})

    def has_notification_access(self, serial):
        listeners = self._output([self.adb, "-s", serial, "shell", "settings", "get", "secure",
                                  "enabled_notification_listeners"])
        return any(item.startswith("org.kde.kdeconnect_tp/") for item in listeners.strip().split(":"))

    def open_notification_settings(self, serial):
        # the owner flips the switch on the phone, this app never grants it
        self._output([self.adb, "-s", serial, "shell", "am", "start", "-a",
                      "android.settings.ACTION_NOTIFICATION_LISTENER_SETTINGS"])

    def command(self, serial, app=None):
        if app is None:
            return [self.scrcpy, f"--serial={serial}", "--window-title=Phone screen"]
        if not re.fullmatch(PACKAGE, app.package):
            raise EngineError("Unknown app")
        return [self.scrcpy, f"--serial={serial}", "--new-display", f"--start-app={app.package}",
                f"--window-title={app.name}"]
