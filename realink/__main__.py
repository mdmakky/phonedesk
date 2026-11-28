import sys


def open_app(package):
    """Open one phone app window without the main window (used by launcher entries)."""
    import os
    from .engine.bus import Bus, EngineError
    from .engine.devices import Devices
    from .engine.mirror import App, Mirror
    try:
        devices = Devices(Bus())
        phone = devices.active()
        mirror = Mirror()
        addresses = devices.addresses(phone.id) if phone else []
        serial = mirror.serial(addresses)
        if not serial:
            mirror.connect(addresses)
            serial = mirror.serial(addresses)
        if not serial:
            raise EngineError("Phone not reachable over Wireless debugging")
        command = mirror.command(serial, App(package, package))
    except EngineError as e:
        print(f"PhoneDesk: {e}", file=sys.stderr)
        return 1
    os.execv(command[0], command)


if "--open-app" in sys.argv:
    sys.exit(open_app(sys.argv[sys.argv.index("--open-app") + 1]))

import logging  # noqa: E402

from .ui.app import App  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")

background = "--background" in sys.argv
sys.exit(App(background=background).run([a for a in sys.argv if a != "--background"]))
