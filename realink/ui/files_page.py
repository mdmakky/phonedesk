"""The phone's storage, browsed from the PC: open, save, and drop files into a phone folder."""
import threading
from datetime import datetime
from pathlib import Path

from gi.repository import Gdk, Gio, GLib

from ..engine.bus import EngineError
from ..engine.phone import send_files
from .widgets import Gtk, label

OPENED = Path.home() / ".cache/realink/phone-files"  # files opened from the phone, not kept


def size_text(size):
    for unit in ("bytes", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "bytes" else f"{size:.1f} {unit}"
        size /= 1024
    return ""


class FilesPage(Gtk.Box):
    def __init__(self, toast):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10,
                         margin_top=24, margin_start=24, margin_end=18, margin_bottom=16)
        self.toast, self.companion = toast, None  # companion: set by the app
        self.path, self.entries, self.busy = "", {}, False

        title = label("page-title", "Files")
        title.set_hexpand(True)
        self.up = Gtk.Button(icon_name="go-up-symbolic", tooltip_text="Up one folder")
        self.up.connect("clicked", lambda _b: self.open_folder(self.path.rpartition("/")[0]))
        refresh = Gtk.Button(label="Refresh")
        refresh.add_css_class("link-action")
        refresh.connect("clicked", lambda _b: self.open_folder(self.path))
        add = Gtk.Button(label="Add files")
        add.add_css_class("link-action")
        add.connect("clicked", lambda _b: self._choose())
        header = Gtk.Box(spacing=8)
        for w in (title, add, refresh):
            header.append(w)
        self.where = label("dim")
        self.where.set_hexpand(True)
        self.where.set_ellipsize(1)
        self.where.set_wrap(False)
        bar = Gtk.Box(spacing=8)
        bar.append(self.up)
        bar.append(self.where)
        self.status = label("dim")

        # a virtual list: phone folders such as DCIM/Camera hold thousands of files
        self.names = Gtk.StringList()
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", lambda _f, item: item.set_child(self._row()))
        factory.connect("bind", self._bind)
        self.list = Gtk.ListView(model=Gtk.NoSelection(model=self.names), factory=factory,
                                 single_click_activate=False, vexpand=True)
        self.list.add_css_class("conversations")
        self.list.connect("activate", lambda _l, position: self._activate(self.names.get_string(position)))
        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER, child=self.list)

        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect("drop", lambda _t, files, _x, _y: self._upload([f.get_path() for f in files.get_files()]))
        scroll.add_controller(drop)
        for w in (header, bar, self.status, scroll):
            self.append(w)
        self.connect("map", lambda _w: self.entries or self.open_folder(self.path))

    def _row(self):
        line = Gtk.Box(spacing=12, margin_top=6, margin_bottom=6, margin_start=8, margin_end=8)
        line.icon = Gtk.Image(pixel_size=24)
        line.name = Gtk.Label(xalign=0, hexpand=True, ellipsize=3, use_markup=False)
        line.detail = label("dim")
        line.detail.set_wrap(False)
        for w in (line.icon, line.name, line.detail):
            line.append(w)
        menu = Gtk.GestureClick(button=3)
        menu.connect("pressed", lambda _g, _n, x, y, l=line: self._menu(l, x, y))
        line.add_controller(menu)
        return line

    def _bind(self, _factory, item):
        line, name = item.get_child(), item.get_item().get_string()
        entry = self.entries.get(name)
        line.entry_name = name
        if entry is None:
            return
        line.name.set_label(name)
        if entry["dir"]:
            line.icon.set_from_icon_name("folder-symbolic")
            line.detail.set_label("")
        else:
            kind, _uncertain = Gio.content_type_guess(name, None)
            line.icon.set_from_gicon(Gio.content_type_get_symbolic_icon(kind))
            when = datetime.fromtimestamp(entry["mtime"] / 1000).strftime("%d-%m-%Y") if entry["mtime"] else ""
            line.detail.set_label(" · ".join(filter(None, (size_text(entry["size"]), when))))

    def _join(self, name):
        return f"{self.path}/{name}" if self.path else name

    def _background(self, message, work, done):
        if self.busy or not (self.companion and self.companion.active()):
            return
        self.busy = True
        self.status.set_label(message)

        def run():
            try:
                result, error = work(), None
            except (EngineError, OSError) as e:
                result, error = None, str(e)
            GLib.idle_add(finish, result, error)

        def finish(result, error):
            self.busy = False
            self.status.set_label(error or "")
            if error is None:
                done(result)
            return False

        threading.Thread(target=run, daemon=True).start()

    def open_folder(self, path):
        companion = self.companion

        def done(items):
            self.path = path
            self.entries = {i["name"]: i for i in items}
            self.names.splice(0, self.names.get_n_items(), list(self.entries))
            self.where.set_label("Phone storage" + (" › " + path.replace("/", " › ") if path else ""))
            self.up.set_sensitive(bool(path))
            if not items:
                self.status.set_label("This folder is empty.")

        self._background("Opening…", lambda: companion.files(path), done)

    def _activate(self, name):
        entry = self.entries.get(name)
        if entry is None:
            return
        if entry["dir"]:
            self.open_folder(self._join(name))
            return
        self._fetch(name, OPENED, lambda path: Gtk.FileLauncher(file=Gio.File.new_for_path(path)).launch(
            self.get_root(), None, None))

    def _fetch(self, name, folder, then):
        companion, path = self.companion, self._join(name)
        self._background(f"Getting {name} from your phone…", lambda: companion.fetch_file(path, folder), then)

    def _menu(self, line, x, y):
        name = getattr(line, "entry_name", None)
        entry = self.entries.get(name)
        if entry is None or entry["dir"]:
            return
        downloads = Path(GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD) or Path.home() / "Downloads")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        popover = Gtk.Popover(child=box, has_arrow=False)
        popover.set_parent(line)
        popover.set_pointing_to(Gdk.Rectangle(int(x), int(y), 1, 1))
        for text, action in (("Open", lambda: self._activate(name)),
                             ("Save to Downloads", lambda: self._fetch(
                                 name, downloads, lambda path: self.toast(f"Saved to {path}")))):
            item = Gtk.Button(child=Gtk.Label(label=text, xalign=0))
            item.add_css_class("flat")
            item.connect("clicked", lambda _b, a=action: (popover.popdown(), a()))
            box.append(item)
        popover.connect("closed", lambda p: GLib.idle_add(p.unparent))
        popover.popup()

    def _upload(self, paths):
        paths = [p for p in paths if p]
        if not paths:
            self.toast("Only local files can be sent")
            return False
        companion, folder = self.companion, self.path

        def done(_result):
            self.toast(f"Sent {len(paths)} file(s) to {folder or 'phone storage'}")
            self.open_folder(folder)

        self._background(f"Sending {len(paths)} file(s)…", lambda: send_files(companion, paths, folder or "/"), done)
        return True

    def _choose(self):
        def done(dialog, result):
            try:
                self._upload([f.get_path() for f in dialog.open_multiple_finish(result)])
            except GLib.Error:
                pass  # dialog dismissed
        Gtk.FileDialog().open_multiple(self.get_root(), None, done)
