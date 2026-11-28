import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from gi.repository import Gdk, GdkPixbuf, Gio, GLib

from ..engine.bus import EngineError
from ..engine.photos import mount, recent
from ..engine.thumbs import CACHE, cache_path, prune
from .widgets import Adw, Gtk, button


class PhotosPage(Gtk.Box):
    def __init__(self, toast):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                         margin_top=24, margin_start=24, margin_end=24)
        self.toast, self.bus, self.device_id, self.roots = toast, None, None, []
        self.source, self.ids, self.full_file = None, {}, None  # source: the phone app's photos
        self.attempted = False
        self.pool = ThreadPoolExecutor(max_workers=2)
        self.pool.submit(prune)
        title = Gtk.Label(label="Photos", xalign=0)
        title.add_css_class("page-title")
        self.status = Gtk.Label(wrap=True, xalign=0)
        self.status.add_css_class("dim")
        self.load = Gtk.Button(label="Refresh")
        self.load.connect("clicked", lambda _b: self.reload())
        self.browse = Gtk.Button(label="Browse phone files", sensitive=False)
        self.browse.connect("clicked", lambda _b: self._open(Gio.File.new_for_path(self.roots[0])))
        bar = Gtk.Box(spacing=8)
        bar.append(self.status)
        for link in (self.load, self.browse):
            link.add_css_class("link-action")
            bar.append(link)
        self.store = Gio.ListStore(item_type=Gio.File)
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", lambda _f, item: item.set_child(
            Gtk.Picture(width_request=221, height_request=216, content_fit=Gtk.ContentFit.COVER,
                        can_shrink=True)))
        factory.connect("bind", self._bind)
        grid = Gtk.GridView(model=Gtk.NoSelection(model=self.store), factory=factory,
                            single_click_activate=True, max_columns=8, min_columns=2)
        grid.connect("activate", lambda _g, i: self.view(i))
        self.append(title)
        self.append(bar)
        self.views = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, vexpand=True)
        self.views.add_named(Gtk.ScrolledWindow(vexpand=True, child=grid,
                                                hscrollbar_policy=Gtk.PolicyType.NEVER), "grid")
        self.views.add_named(self._viewer(), "photo")
        self.append(self.views)
        self.index = 0

    def _viewer(self):
        bar = Gtk.Box(spacing=4)
        for icon, tip, action in (("go-previous-symbolic", "Back to photos", self._close),
                                  ("media-skip-backward-symbolic", "Previous photo", lambda: self.view(self.index - 1)),
                                  ("media-skip-forward-symbolic", "Next photo", lambda: self.view(self.index + 1))):
            bar.append(button(icon, tip, action))
        self.photo_name = Gtk.Label(hexpand=True, xalign=0, ellipsize=3, margin_start=8)
        bar.append(self.photo_name)
        for text, action in (("Open", lambda: self._open(self._current())), ("Copy", self._copy),
                             ("Save as\u2026", self._save), ("Delete", self._delete)):
            b = Gtk.Button(label=text)
            b.add_css_class("flat")
            if text == "Delete":
                b.add_css_class("destructive-action")
            b.connect("clicked", lambda _b, a=action: a())
            bar.append(b)
        self.big = Gtk.Picture(vexpand=True, content_fit=Gtk.ContentFit.CONTAIN, can_shrink=True)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_bottom=16)
        box.append(bar)
        box.append(self.big)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._keys)
        box.add_controller(keys)
        return box

    def _keys(self, _c, key, _code, _state):
        moves = {Gdk.KEY_Left: -1, Gdk.KEY_Right: 1}
        if key in moves:
            self.view(self.index + moves[key])
        elif key == Gdk.KEY_Escape:
            self._close()
        else:
            return False
        return True

    def _current(self):
        return self.full_file or self.store.get_item(self.index)

    def view(self, index):
        count = self.store.get_n_items()
        if not count:
            self._close()
            return
        self.index = max(0, min(index, count - 1))
        item = self.store.get_item(self.index)
        photo = self.ids.get(item.get_path())
        self.views.set_visible_child_name("photo")
        if photo is None:
            self.full_file = None
            self.photo_name.set_label(item.get_basename())
            self.big.set_file(item)
            return
        # the phone app sends the original on demand; show the thumbnail meanwhile
        self.full_file = None
        self.photo_name.set_label(photo["name"])
        self.big.set_file(item)
        source, wanted = self.source, self.index

        def work():
            try:
                path, error = source.full(photo["id"]), None
            except EngineError as e:
                path, error = None, str(e)
            GLib.idle_add(shown, path, error)

        def shown(path, error):
            if error:
                self.toast(f"Could not open the photo: {error}")
            elif self.index == wanted:
                self.full_file = Gio.File.new_for_path(path)
                self.big.set_file(self.full_file)
            return False

        threading.Thread(target=work, daemon=True).start()

    def _close(self):
        self.views.set_visible_child_name("grid")

    def _copy(self):
        try:
            texture = Gdk.Texture.new_from_file(self._current())
        except GLib.Error as e:
            self.toast(f"Could not copy: {e.message}")
            return
        # PyGObject has no set_texture; a content provider holding the texture is the same thing
        self.get_clipboard().set_content(Gdk.ContentProvider.new_for_value(texture))
        self.toast("Photo copied")

    def _save(self):
        source = self._current()

        def done(dialog, result):
            try:
                target = dialog.save_finish(result)
                source.copy(target, Gio.FileCopyFlags.OVERWRITE, None, None, None)
                self.toast(f"Saved {target.get_basename()}")
            except GLib.Error as e:
                if not e.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED):
                    self.toast(f"Could not save: {e.message}")

        Gtk.FileDialog(initial_name=source.get_basename()).save(self.get_root(), None, done)

    def _delete(self):
        if self.source:
            self.toast("Delete this photo on the phone. Android asks there before another app may delete it.")
            return
        file = self._current()
        ask = Adw.AlertDialog(heading="Delete this photo from the phone?",
                              body=f"{file.get_basename()} will be removed from the phone. This can't be undone.")
        ask.add_response("cancel", "Cancel")
        ask.add_response("delete", "Delete")
        ask.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)

        def answered(_d, answer):
            if answer != "delete":
                return
            try:
                file.delete(None)
            except GLib.Error as e:
                self.toast(f"Could not delete: {e.message}")
                return
            found, position = self.store.find(file)
            if found:
                self.store.remove(position)
            self.toast("Photo deleted")
            self.view(self.index)

        ask.connect("response", answered)
        ask.present(self)

    def set_device(self, bus, device_id, source=None):
        """source: CompanionPhotos from the phone app; None reads phone storage through KDE Connect."""
        if device_id != self.device_id:
            self.bus, self.device_id, self.roots = bus, device_id, []
            self.source, self.ids = source, {}
            self.store.remove_all()
            self.browse.set_sensitive(False)
            self.attempted = False
            self.status.set_label("")

    def reload(self):
        if (self.bus or self.source) and self.load.get_sensitive():
            self._start()

    def load_once(self):
        # first load is automatic, the button reloads or retries; nothing to load before a phone is known
        if not self.attempted and (self.bus or self.source):
            self._start()

    def _open(self, file):
        Gtk.FileLauncher(file=file).launch(self.get_root(), None, None)

    def _start(self):
        bus, device_id = self.bus, self.device_id
        self.attempted = True
        self.load.set_sensitive(False)
        self.status.set_label("Connecting to phone storage…")
        source = self.source

        def work():
            try:
                if source:
                    result = [], source.fetch(), None
                else:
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
        if self.source:
            # placeholder paths in the thumbnail cache; _bind asks the phone for each one in view
            self.ids = {str(self.source.cache / f"thumb-{p['id']}.jpg"): p for p in photos}
            files = [Gio.File.new_for_path(path) for path in self.ids]
        else:
            files = [Gio.File.new_for_path(str(p)) for p in photos]
        self.store.splice(0, self.store.get_n_items(), files)
        if error:
            where = "PhoneDesk" if self.source else "KDE Connect"
            self.status.set_label(f"{error}. Allow photo access for {where} on the phone.")
        else:
            now = datetime.now().strftime("%d-%m-%Y at %H:%M")
            self.status.set_label(f"Last updated on {now}" if photos else "No photos found.")

    def _bind(self, _factory, item):
        picture, file = item.get_child(), item.get_item()
        picture.set_paintable(None)
        picture.set_alternative_text(file.get_basename())
        picture.target = file.get_path()
        photo = self.ids.get(file.get_path())
        if photo is not None:
            picture.set_alternative_text(photo["name"])
            source = self.source

            def fetch(path):
                try:
                    texture = Gdk.Texture.new_from_filename(source.thumbnail(photo["id"]))
                except (EngineError, GLib.Error):
                    return  # stays blank; clicking still asks for the original
                GLib.idle_add(lambda: picture.target == path and picture.set_paintable(texture) and False)

            self.pool.submit(fetch, file.get_path())
            return

        def work(path):
            cached = cache_path(path)
            try:
                if cached and cached.is_file():
                    texture = Gdk.Texture.new_from_filename(str(cached))
                else:
                    thumb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 320, 320, True)
                    thumb = thumb.apply_embedded_orientation()
                    texture = Gdk.Texture.new_for_pixbuf(thumb)
                    if cached:
                        try:
                            CACHE.mkdir(parents=True, exist_ok=True)
                            thumb.savev(str(cached), "png", [], [])
                        except (OSError, GLib.Error):
                            pass  # the cache is only a speed-up
            except GLib.Error:
                return  # unreadable format stays blank, still opens on click
            GLib.idle_add(lambda: picture.target == path and picture.set_paintable(texture) and False)

        self.pool.submit(work, file.get_path())
