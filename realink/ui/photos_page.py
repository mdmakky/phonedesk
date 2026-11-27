import threading
from concurrent.futures import ThreadPoolExecutor

from gi.repository import Gdk, GdkPixbuf, Gio, GLib

from ..engine.bus import EngineError
from ..engine.photos import mount, recent
from .widgets import Gtk


class PhotosPage(Gtk.Box):
    def __init__(self, toast):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                         margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
        self.toast, self.bus, self.device_id, self.roots = toast, None, None, []
        self.attempted = False
        self.pool = ThreadPoolExecutor(max_workers=2)
        bar = Gtk.Box(spacing=6)
        self.load = Gtk.Button(label="Refresh")
        self.load.connect("clicked", lambda _b: self._start())
        self.browse = Gtk.Button(label="Browse phone files", sensitive=False)
        self.browse.connect("clicked", lambda _b: self._open(Gio.File.new_for_path(self.roots[0])))
        self.status = Gtk.Label(wrap=True, xalign=0, hexpand=True)
        for w in (self.load, self.browse, self.status):
            bar.append(w)
        self.store = Gio.ListStore(item_type=Gio.File)
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", lambda _f, item: item.set_child(
            Gtk.Picture(width_request=160, height_request=160, content_fit=Gtk.ContentFit.COVER)))
        factory.connect("bind", self._bind)
        grid = Gtk.GridView(model=Gtk.NoSelection(model=self.store), factory=factory,
                            single_click_activate=True, max_columns=8)
        grid.connect("activate", lambda _g, i: self._open(self.store.get_item(i)))
        self.append(bar)
        self.append(Gtk.ScrolledWindow(vexpand=True, child=grid))

    def set_device(self, bus, device_id):
        if device_id != self.device_id:
            self.bus, self.device_id, self.roots = bus, device_id, []
            self.store.remove_all()
            self.browse.set_sensitive(False)
            self.attempted = False
            self.status.set_label("")

    def load_once(self):
        # first load is automatic, the button reloads or retries
        if not self.attempted:
            self._start()

    def _open(self, file):
        Gtk.FileLauncher(file=file).launch(self.get_root(), None, None)

    def _start(self):
        bus, device_id = self.bus, self.device_id
        self.attempted = True
        self.load.set_sensitive(False)
        self.status.set_label("Connecting to phone storage…")

        def work():
            try:
                roots = mount(bus, device_id)
                result = roots, recent(roots), None
            except EngineError as e:
                result = [], [], str(e)
            GLib.idle_add(self._done, device_id, *result)

        threading.Thread(target=work, daemon=True).start()

    def _done(self, device_id, roots, photos, error):
        self.load.set_sensitive(True)
        if device_id != self.device_id:
            return
        self.roots = roots
        self.browse.set_sensitive(bool(roots))
        self.store.splice(0, self.store.get_n_items(), [Gio.File.new_for_path(str(p)) for p in photos])
        if error:
            self.status.set_label(f"{error}. Allow file access for KDE Connect on the phone.")
        else:
            self.status.set_label("" if photos else "No photos found.")

    def _bind(self, _factory, item):
        picture, file = item.get_child(), item.get_item()
        picture.set_paintable(None)
        picture.set_alternative_text(file.get_basename())
        picture.target = file.get_path()

        def work(path):
            try:
                thumb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 320, 320, True)
                texture = Gdk.Texture.new_for_pixbuf(thumb.apply_embedded_orientation())
            except GLib.Error:
                return  # unreadable format stays blank, still opens on click
            GLib.idle_add(lambda: picture.target == path and picture.set_paintable(texture) and False)

        self.pool.submit(work, file.get_path())
