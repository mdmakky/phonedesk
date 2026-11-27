import subprocess
import tempfile
import threading

from gi.repository import GLib

from ..engine.bus import EngineError
from ..engine.mirror import ENABLE, Mirror
from .widgets import Adw, Gtk, label


class AppsPage(Gtk.Box):
    def __init__(self, toast, mirror=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10,
                         margin_top=24, margin_start=24, margin_end=18, margin_bottom=16)
        self.toast, self.mirror = toast, mirror or Mirror()
        self.addresses, self.serial, self.all_apps, self.busy = [], None, [], False
        self.icons = {}

        title = label("page-title", "Apps")
        title.set_hexpand(True)
        self.screen_button = Gtk.Button(label="Mirror phone screen", sensitive=False)
        self.screen_button.add_css_class("link-action")
        self.screen_button.connect("clicked", lambda _b: self.open_app(None))
        refresh = Gtk.Button(label="Refresh")
        refresh.add_css_class("link-action")
        refresh.connect("clicked", lambda _b: self.load())
        header = Gtk.Box(spacing=8)
        for w in (title, self.screen_button, refresh):
            header.append(w)
        self.status = label("dim")

        # pairing form, shown until adb can see the phone
        self.address = Gtk.Entry(placeholder_text="IP address:port")
        self.address.update_property([Gtk.AccessibleProperty.LABEL], ["Pairing IP address and port"])
        self.code = Gtk.Entry(placeholder_text="6 digit code", max_length=6,
                              input_purpose=Gtk.InputPurpose.DIGITS)
        self.code.update_property([Gtk.AccessibleProperty.LABEL], ["Pairing code"])
        pair = Gtk.Button(label="Pair")
        pair.add_css_class("suggested-action")
        pair.connect("clicked", lambda _b: self._pair())
        self.code.connect("activate", lambda _e: self._pair())
        self.form = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, visible=False,
                            halign=Gtk.Align.START, width_request=340)
        steps = label("body", f"{ENABLE}.\nTap “Pair device with pairing code” "
                              "and type what the phone shows.\nUse this only on a network you trust.")
        for w in (steps, self.address, self.code, pair):
            self.form.append(w)

        self.search = Gtk.SearchEntry(placeholder_text="Search apps", visible=False)
        self.search.connect("search-changed", lambda _e: self._fill())
        self.grid = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, valign=Gtk.Align.START,
                                max_children_per_line=8, min_children_per_line=3, homogeneous=True)
        self.grid.connect("child-activated", lambda _g, child: self.open_app(child.app))
        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER, child=self.grid)
        for w in (header, self.status, self.form, self.search, scroll):
            self.append(w)
        self.connect("map", lambda _w: self.serial or self.load())

    def set_addresses(self, addresses):
        if addresses != self.addresses:
            self.addresses, self.serial, self.all_apps = addresses, None, []
            self.screen_button.set_sensitive(False)
            self._fill()
            if self.get_mapped():
                self.load()

    def _background(self, message, work, done):
        """Run a slow adb call off the UI thread, one at a time."""
        if self.busy:
            return
        self.busy = True
        self.status.set_label(message)

        def run():
            try:
                result, error = work(), None
            except EngineError as e:
                result, error = None, str(e)
            GLib.idle_add(finish, result, error)

        def finish(result, error):
            self.busy = False
            self.status.set_label(error or "")
            done(result, error)
            return False

        threading.Thread(target=run, daemon=True).start()

    def load(self):
        if not self.mirror.installed():
            self.status.set_label("scrcpy is not installed. See README.md, section Screen mirroring.")
            return
        if not self.addresses:
            self.status.set_label("Phone not reachable.")
            return
        mirror, addresses = self.mirror, self.addresses

        def work():
            serial = mirror.serial(addresses)
            if not serial:
                mirror.connect(addresses)
                serial = mirror.serial(addresses)
            if not serial:
                raise EngineError("The phone has not authorised this computer. Pair it below.")
            return serial, mirror.apps(serial)

        self._background("Looking for the phone…", work, self._loaded)

    def _loaded(self, result, error):
        self.form.set_visible(error is not None)
        self.serial, self.all_apps = result if result else (None, [])
        self.screen_button.set_sensitive(self.serial is not None)
        self.search.set_visible(bool(self.all_apps))
        self._fill()
        if self.all_apps:
            self._load_icons()

    def _load_icons(self):
        # second step, so the list is usable while icons are still being drawn
        mirror, serial, packages = self.mirror, self.serial, [a.package for a in self.all_apps]

        def done(icons, error):
            if icons:
                self.icons = icons
                self._fill()

        self._background("Getting app icons\u2026", lambda: mirror.icons(serial, packages), done)

    def _pair(self):
        address, code = self.address.get_text(), self.code.get_text()

        def done(_result, error):
            if not error:
                self.code.set_text("")
                self.load()

        self._background("Pairing…", lambda: self.mirror.pair(address, code), done)

    def _fill(self):
        self.grid.remove_all()
        query = self.search.get_text().strip().lower()
        for app in self.all_apps:
            if query and query not in app.name.lower():
                continue
            face = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_top=4, margin_bottom=4,
                           width_request=100)
            if app.package in self.icons:
                face.append(Gtk.Image(file=str(self.icons[app.package]), pixel_size=48))
            else:
                face.append(Adw.Avatar(size=48, text=app.name, show_initials=True))
            name = Gtk.Label(label=app.name, ellipsize=3, width_request=82, max_width_chars=10)
            name.add_css_class("caption")
            face.append(name)
            child = Gtk.FlowBoxChild(child=face, tooltip_text=app.name)
            child.app = app
            self.grid.append(child)

    def open_app(self, app):
        """Open one app in its own window, or the whole screen when app is None."""
        if not self.serial:
            self.load()
            return
        try:
            errors = tempfile.TemporaryFile("w+")
            process = subprocess.Popen(self.mirror.command(self.serial, app),
                                       stdout=subprocess.DEVNULL, stderr=errors)
        except (OSError, EngineError) as e:
            self.toast(str(e))
            return

        def check():
            if process.poll() not in (None, 0):
                errors.seek(0)
                lines = [l for l in errors.read().splitlines() if "ERROR" in l]
                self.toast(lines[-1] if lines else "Screen mirroring stopped unexpectedly")
                self.serial = None
                return False
            return process.poll() is None  # keep watching while the window is open

        GLib.timeout_add_seconds(2, check)
