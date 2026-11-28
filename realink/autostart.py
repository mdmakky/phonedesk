"""Start PhoneDesk hidden at login, through the standard XDG autostart folder."""
import os
from pathlib import Path

FILE = "io.github.realink.desktop"
ROOT = Path(__file__).resolve().parent.parent


def _folder():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart"


def enabled(folder=None):
    return ((folder or _folder()) / FILE).is_file()


def set_enabled(on, folder=None, root=ROOT):
    folder = folder or _folder()
    if not on:
        (folder / FILE).unlink(missing_ok=True)
        return
    folder.mkdir(parents=True, exist_ok=True)
    (folder / FILE).write_text(
        "[Desktop Entry]\nType=Application\nName=PhoneDesk\n"
        f'Exec=env "PYTHONPATH={root}" python3 -m realink --background\n'
        "Icon=phone-symbolic\nTerminal=false\n")
