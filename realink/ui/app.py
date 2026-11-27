from gi.repository import Gdk, Gio, GLib

from ..engine.bus import Bus, EngineError
from ..engine.devices import Devices
from ..engine.features import Features
from ..engine.notifications import Notifications
from .onboarding import Onboarding
from .photos_page import PhotosPage
from .side_panel import SidePanel
from .state import view_state
from .widgets import Adw, Gtk, button

NO_ENGINE = "KDE Connect service is not available. Install it with: sudo dnf install kdeconnectd"


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id="io.github.realink")
        self.window = self.bus = self.devices = self.device = None
        self.watched, self.pending = set(), False

    def do_activate(self):
        if self.window is None:
            self._build()
        self.window.present()
        self.refresh()

    def _build(self):
        self.window = Adw.ApplicationWindow(application=self, title="REA Link",
                                            default_width=1000, default_height=680)
        self.toasts = Adw.ToastOverlay()
        self.stack = Gtk.Stack()
        self.stack.add_named(Adw.StatusPage(title="Not available", description=NO_ENGINE,
                                            icon_name="dialog-warning-symbolic"), "no-engine")
        try:
            self.bus = Bus()
            self.devices = Devices(self.bus)
            self.devices.on_change(self.queue_refresh)
        except EngineError:
            pass
        self.setup = Onboarding(self.devices, self.guard)
        self.stack.add_named(self._with_header(self.setup), "setup")
        self.stack.add_named(self._main_view(), "main")
        self.toasts.set_child(self.stack)
        self.window.set_content(self.toasts)
        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect("drop", lambda _t, files, _x, _y: self._send(files.get_files()))
        self.window.add_controller(drop)
        GLib.timeout_add_seconds(10, self._tick)

    def _with_header(self, child, header=None):
        view = Adw.ToolbarView(content=child)
        view.add_top_bar(header or Adw.HeaderBar())
        return view

    def _main_view(self):
        self.side = SidePanel(self.guard)
        self.photos = PhotosPage(self.toast)
        tabs = Adw.ViewStack()
        for name, icon, child in (
                ("Messages", "mail-unread-symbolic", None), ("Photos", "image-x-generic-symbolic", self.photos),
                ("Apps", "view-app-grid-symbolic", None), ("Calls", "call-start-symbolic", None)):
            child = child or Adw.StatusPage(title=name, description="Coming in a later version")
            tabs.add_titled_with_icon(child, name.lower(), name, icon)
        header = Adw.HeaderBar(title_widget=Adw.ViewSwitcher(stack=tabs, policy=Adw.ViewSwitcherPolicy.WIDE))
        self.send_file = button("document-send-symbolic", "Send files to phone", self._choose)
        self.send_clip = button("edit-paste-symbolic", "Send clipboard text to phone", self._clipboard)
        header.pack_end(self.send_file)
        header.pack_end(self.send_clip)
        split = Adw.NavigationSplitView(min_sidebar_width=300, max_sidebar_width=380)
        split.set_sidebar(Adw.NavigationPage(title="Phone", child=self._with_header(self.side)))
        split.set_content(Adw.NavigationPage(title="REA Link", child=self._with_header(tabs, header)))
        return split

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text)))

    def guard(self, action, *args):
        try:
            action(*args)
        except EngineError as e:
            self.toast(str(e))

    def queue_refresh(self):
        if not self.pending:
            self.pending = True
            GLib.timeout_add(150, self.refresh)

    def _tick(self):
        # covers a restarted daemon and values that have no change signal
        self.queue_refresh()
        return True

    def refresh(self):
        self.pending = False
        state, self.device = view_state(self.devices) if self.devices else ("no-engine", None)
        self.stack.set_visible_child_name("main" if state in ("ready", "offline") else state)
        if state == "setup":
            self.guard(self.setup.refresh)
        elif self.device:
            self._watch(self.device.id)
            self.side.show(self.bus, self.device)
            self.photos.set_device(self.bus, self.device.id)
            ready = state == "ready"
            for widget in (self.send_file, self.send_clip, self.photos):
                widget.set_sensitive(ready)
        return False

    def _watch(self, device_id):
        if device_id in self.watched:
            return
        self.watched.add(device_id)
        features = Features(self.bus, device_id)
        features.on_change(self.queue_refresh)
        features.on_file_received(lambda url: self.toast(f"Received {Gio.File.new_for_uri(url).get_basename()}"))
        Notifications(self.bus, device_id).on_change(self.queue_refresh)
        self.guard(features.request_players)

    def _send(self, files):
        if not self.device or not self.device.reachable:
            self.toast("Phone not reachable")
            return False
        paths = [f.get_path() for f in files if f.get_path()]
        if not paths:
            self.toast("Only local files can be sent")
            return False
        self.guard(Features(self.bus, self.device.id).send_files, paths)
        self.toast(f"Sending {len(paths)} file(s)")
        return True

    def _choose(self):
        def done(dialog, result):
            try:
                self._send(list(dialog.open_multiple_finish(result)))
            except GLib.Error:
                pass  # dialog dismissed
        Gtk.FileDialog().open_multiple(self.window, None, done)

    def _clipboard(self):
        clipboard = self.window.get_clipboard()

        def done(_c, result):
            try:
                text = clipboard.read_text_finish(result)
            except GLib.Error:
                text = None
            if not text or not self.device:
                self.toast("Clipboard has no text")
                return
            self.guard(Features(self.bus, self.device.id).send_clipboard, text)
            self.toast("Clipboard text sent")
        clipboard.read_text_async(None, done)
