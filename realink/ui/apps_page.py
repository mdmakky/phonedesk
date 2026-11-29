import json
import os
import re
import threading
from pathlib import Path

from gi.repository import Gdk, GLib

from .. import settings
from ..autostart import ROOT
from ..engine.apps import App, launcher_entry
from ..engine.bus import EngineError
from .widgets import Adw, Gtk, label

PHONE_ICONS = Path.home() / ".cache/realink/phone-app-icons"
APPS_CACHE = Path.home() / ".cache/realink/phone-apps.json"  # last list, shown at once while it refreshes
LAUNCHERS = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "applications"


class AppsPage(Gtk.Box):
    """The phone's apps, listed by the PhoneDesk phone app. Opening one shows the phone screen."""

    def __init__(self, toast):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10,
                         margin_top=24, margin_start=24, margin_end=18, margin_bottom=16)
        self.toast, self.all_apps, self.recent, self.icons, self.busy = toast, [], [], {}, False
        self.companion, self.show_screen = None, lambda: None  # set by the app

        title = label("page-title", "Apps")
        title.set_hexpand(True)
        screen = Gtk.Button(label="Mirror phone screen")
        screen.add_css_class("link-action")
        screen.connect("clicked", lambda _b: self.open_app(None))
        refresh = Gtk.Button(label="Refresh")
        refresh.add_css_class("link-action")
        refresh.connect("clicked", lambda _b: self.load())
        header = Gtk.Box(spacing=8)
        for w in (title, screen, refresh):
            header.append(w)
        self.status = label("dim")

        self.search = Gtk.SearchEntry(placeholder_text="Search apps", visible=False)
        self.search.connect("search-changed", lambda _e: self._fill())
        sections = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.recent_grid, self.favourite_grid, self.grid = self._grid(), self._grid(), self._grid()
        self.recent_title, self.favourite_title, self.all_title = (
            label("heading", t) for t in ("Recent apps", "Favourites", "All apps"))
        for w in (self.recent_title, self.recent_grid, self.favourite_title, self.favourite_grid,
                  self.all_title, self.grid):
            sections.append(w)
        for heading in (self.recent_title, self.favourite_title, self.all_title):
            heading.set_visible(False)  # until there is something under it
        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER, child=sections)
        waiting = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, valign=Gtk.Align.CENTER, vexpand=True)
        waiting.append(Adw.Spinner(width_request=28, height_request=28))
        hint = Gtk.Label(label="Getting your phone\u2019s apps\u2026")
        hint.add_css_class("dim")
        waiting.append(hint)
        self.view = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=150, vexpand=True)
        self.view.add_named(scroll, "apps")
        self.view.add_named(waiting, "loading")
        for w in (header, self.status, self.search, self.view):
            self.append(w)
        self._from_cache()
        self.loaded = False  # refreshed from the phone in this session
        self.connect("map", lambda _w: self.loaded or self.load())

    def _from_cache(self):
        try:
            cached = json.loads(APPS_CACHE.read_text())
            self.all_apps = [App(name, package) for name, package in cached["apps"]]
            self.recent = [p for p in cached["recent"] if isinstance(p, str)]
        except (OSError, ValueError, KeyError, TypeError):
            return
        self.icons = {a.package: PHONE_ICONS / f"{a.package}.png" for a in self.all_apps
                      if (PHONE_ICONS / f"{a.package}.png").is_file()}
        self.search.set_visible(bool(self.all_apps))
        self._fill()

    def _grid(self):
        grid = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, valign=Gtk.Align.START,
                           max_children_per_line=8, min_children_per_line=3, homogeneous=True)
        grid.connect("child-activated", lambda _g, child: self.open_app(child.app))
        return grid

    def load(self):
        if self.busy or not (self.companion and self.companion.active()):
            return
        self.busy = True
        if not self.all_apps:
            self.view.set_visible_child_name("loading")
        companion = self.companion

        def work():
            apps, icons = [], {}
            PHONE_ICONS.mkdir(parents=True, exist_ok=True)
            listed, recent = companion.apps()
            for package, name, png in listed:
                if not re.fullmatch(r"[\w.]+", package):
                    continue
                apps.append(App(name, package))
                if png:
                    path = PHONE_ICONS / f"{package}.png"
                    path.write_bytes(png)
                    icons[package] = path
            return apps, icons, recent

        def run():
            try:
                result, error = work(), None
            except (EngineError, OSError) as e:
                result, error = None, str(e)
            GLib.idle_add(done, result, error)

        def done(result, error):
            self.busy = False
            self.view.set_visible_child_name("apps")
            self.status.set_label(error or "")
            if result:
                self.all_apps, self.icons, self.recent = result
                self.loaded = True
                try:
                    APPS_CACHE.write_text(json.dumps({"apps": [[a.name, a.package] for a in self.all_apps],
                                                      "recent": self.recent}))
                except OSError:
                    pass  # the cache is only a speed-up
            self.search.set_visible(bool(self.all_apps))
            self._fill()
            return False

        threading.Thread(target=run, daemon=True).start()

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
            heading.set_visible(bool(shown))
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
        """Open one app on the phone, or none, and show the phone screen."""
        try:
            if app:
                self.companion.open_app(app.package)
        except EngineError as e:
            self.toast(str(e))
            return
        self.show_screen()
