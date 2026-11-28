"""Phone apps listed by the PhoneDesk phone app, and desktop launchers that open one."""
import re
from dataclasses import dataclass

PACKAGE = r"[A-Za-z][\w]*(\.[A-Za-z][\w]*)+"


@dataclass(frozen=True)
class App:
    name: str
    package: str


def launcher_entry(app, root, icon="phone-symbolic"):
    """A desktop launcher: asks the running PhoneDesk to open this phone app and show the screen."""
    if not re.fullmatch(PACKAGE, app.package):
        raise ValueError(app.package)
    name = " ".join(app.name.split())
    return ("[Desktop Entry]\nType=Application\n"
            f"Name={name}\nComment=Phone app through PhoneDesk\n"
            f'Exec=env "PYTHONPATH={root}" python3 -m realink --open-app {app.package}\n'
            f"Icon={icon}\nTerminal=false\nCategories=Utility;\n")
