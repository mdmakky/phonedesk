import logging
import sys

from gi.repository import GLib

from .ui.app import App

logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")

if "--open-app" in sys.argv:
    # from a desktop launcher: hand the package to the running PhoneDesk, or start it with that request
    package = sys.argv[sys.argv.index("--open-app") + 1]
    app = App(background=True, open_app=package)
    app.register(None)
    if app.get_is_remote():
        app.activate_action("open-app", GLib.Variant("s", package))
        sys.exit(0)
    sys.exit(app.run(sys.argv[:1]))

background = "--background" in sys.argv
sys.exit(App(background=background).run([a for a in sys.argv if a != "--background"]))
