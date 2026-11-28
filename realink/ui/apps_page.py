import os
import subprocess
from pathlib import Path
import tempfile
import threading

from gi.repository import Gdk, GLib

from ..engine.bus import EngineError
from .. import settings
from ..autostart import ROOT
import re

from ..engine.mirror import ENABLE, App, Mirror, launcher_entry
from .widgets import Adw, Gtk, label

PHONE_ICONS = Path.home() / ".cache/realink/phone-app-icons"
LAUNCHERS = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "applications"


class AppsPage(Gtk.Box):
    def __init__(self, toast, mirror=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10,
                         margin_top=24, margin_start=24, margin_end=18, margin_bottom=16)
        self.toast, self.mirror = toast, mirror or Mirror()
        self.addresses, self.serial, self.all_apps, self.busy = [], None, [], False
        self.icons = {}
        self.companion, self.via_phone, self.show_screen = None, False, lambda: None  # set by the app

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
        self.recent = []
        sections = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.recent_grid, self.favourite_grid = self._grid(), self._grid()
        self.recent_title, self.favourite_title, self.all_title = (
            label("heading", t) for t in ("Recent apps", "Favourites", "All apps"))
        for w in (self.recent_title, self.recent_grid, self.favourite_title, self.favourite_grid,
                  self.all_title, self.grid):
            sections.append(w)
        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER, child=sections)
        for w in (header, self.status, self.form, self.search, scroll):
            self.append(w)
        self.connect("map", lambda _w: self.serial or self.via_phone or self.load())

    def _grid(self):
        grid = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, valign=Gtk.Align.START,
                           max_children_per_line=8, min_children_per_line=3, homogeneous=True)
        grid.connect("child-activated", lambda _g, child: self.open_app(child.app))
        return grid

    def set_addresses(self, addresses):
        if not self.via_phone and addresses != self.addresses:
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
        if self.companion and self.companion.active():
            self._load_from_phone()
            return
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
            return serial, mirror.apps(serial), mirror.recent(serial)

        self._background("Looking for the phone…", work, self._loaded)

    def _load_from_phone(self):
        """The PhoneDesk phone app lists its apps itself; no adb."""
        companion = self.companion

        def work():
            apps, icons = [], {}
            PHONE_ICONS.mkdir(parents=True, exist_ok=True)
            for package, name, png in companion.apps():
                if not re.fullmatch(r"[\w.]+", package):
                    continue
                apps.append(App(name, package))
                if png:
                    path = PHONE_ICONS / f"{package}.png"
                    path.write_bytes(png)
                    icons[package] = path
            return apps, icons

        def done(result, error):
            self.via_phone = result is not None
            self.all_apps, self.icons = result or ([], {})
            self.recent = []
            self.form.set_visible(False)
            self.screen_button.set_sensitive(self.via_phone)
            self.search.set_visible(bool(self.all_apps))
            self._fill()

        self._background("Getting the phone's apps\u2026", work, done)

    def _loaded(self, result, error):
        self.form.set_visible(error is not None)
        self.serial, self.all_apps, self.recent = result if result else (None, [], [])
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
        query = self.search.get_text().strip().lower()
        by_package = {a.package: a for a in self.all_apps}
        favourites = [by_package[p] for p in settings.load()["favourites"] if p in by_package]
        recent = [by_package[p] for p in self.recent if p in by_package][:8]
        for heading, grid, apps in ((self.recent_title, self.recent_grid, [] if query else recent),
                                    (self.favourite_title, self.favourite_grid, [] if query else favourites),
                                    (self.all_title, self.grid, self.all_apps)):
            grid.remove_all()
            shown = [a for a in apps if not query or query in a.name.lower()]
            heading.set_visible(bool(shown) and bool(self.all_apps))
            for app in shown:
                grid.append(self._tile(app))

    def _tile(self, app):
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
        menu = Gtk.GestureClick(button=3)
        menu.connect("pressed", lambda _g, _n, x, y, c=child: self._menu(c, x, y))
        child.add_controller(menu)
        return child

    def _menu(self, child, x, y):
        app = child.app
        favourites = settings.load()["favourites"]
        launcher = LAUNCHERS / f"realink-{app.package}.desktop"
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        popover = Gtk.Popover(child=box, has_arrow=False)
        popover.set_parent(child)
        popover.set_pointing_to(Gdk.Rectangle(int(x), int(y), 1, 1))
        for text, action in (
                ("Open", lambda: self.open_app(app)),
                ("Remove from favourites" if app.package in favourites else "Add to favourites",
                 lambda: self._favourite(app.package)),
                ("Remove from app launcher" if launcher.exists() else "Add to app launcher",
                 lambda: self._launcher(app, launcher))):
            item = Gtk.Button(child=Gtk.Label(label=text, xalign=0))
            item.add_css_class("flat")
            item.connect("clicked", lambda _b, a=action: (popover.popdown(), a()))
            box.append(item)
        popover.connect("closed", lambda p: GLib.idle_add(p.unparent))
        popover.popup()

    def _favourite(self, package):
        values = settings.load()
        favourites = values["favourites"]
        values["favourites"] = [p for p in favourites if p != package] if package in favourites \
            else favourites + [package]
        try:
            settings.save(values)
        except OSError as e:
            self.toast(f"Could not save: {e}")
        self._fill()

    def _launcher(self, app, path):
        try:
            if path.exists():
                path.unlink()
                self.toast(f"{app.name} removed from the app launcher")
                return
            icon = self.icons.get(app.package)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(launcher_entry(app, ROOT, str(icon) if icon else "phone-symbolic"))
            self.toast(f"{app.name} added to the app launcher")
        except (OSError, ValueError) as e:
            self.toast(f"Could not change the app launcher: {e}")

    def open_app(self, app):
        """Open one app in its own window, or the whole screen when app is None."""
        if self.via_phone:
            try:
                if app:
                    self.companion.open_app(app.package)
            except EngineError as e:
                self.toast(str(e))
                return
            self.show_screen()
            return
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
