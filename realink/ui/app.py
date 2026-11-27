from pathlib import Path

from gi.repository import Gdk, Gio, GLib

from ..engine.bus import Bus, EngineError
from ..engine.devices import Devices
from ..engine.features import Features
from ..engine.notifications import Notifications
from .onboarding import Onboarding
from .photos_page import PhotosPage
from .side_panel import SidePanel
from .state import view_state
from .widgets import Adw, Gtk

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

    def do_shutdown(self):
        if self.window:
            # queued thumbnails would otherwise keep the process alive after the window closes
            self.photos.pool.shutdown(wait=False, cancel_futures=True)
        Adw.Application.do_shutdown(self)

    def _build(self):
        self.window = Adw.ApplicationWindow(application=self, title="REA Link",
                                            default_width=1000, default_height=680)
        self._style()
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

    def _style(self):
        provider = Gtk.CssProvider()
        provider.load_from_path(str(Path(__file__).with_name("style.css")))
        Gtk.StyleContext.add_provider_for_display(
            self.window.get_display(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.window.add_css_class("rl")
        manager = Adw.StyleManager.get_default()

        def follow(*_):
            if manager.get_dark():
                self.window.add_css_class("dark")
            else:
                self.window.remove_css_class("dark")
        manager.connect("notify::dark", follow)
        follow()

    def _main_view(self):
        # shortcut: fixed two columns, add a collapsing layout if narrow screens matter
        self.side = SidePanel(self.guard, self._choose, self._clipboard)
        self.photos = PhotosPage(self.toast)
        pages = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, vexpand=True)
        tabs = Gtk.Box(spacing=30, halign=Gtk.Align.CENTER)
        first = None
        for name, icon, child in (
                ("Messages", "mail-unread-symbolic", None), ("Photos", "image-x-generic-symbolic", self.photos),
                ("Apps", "view-app-grid-symbolic", None), ("Calls", "call-start-symbolic", None)):
            child = child or Adw.StatusPage(title=name, icon_name=icon, description="Coming in a later version")
            pages.add_named(child, name)
            tab = Gtk.ToggleButton(label=name)
            tab.add_css_class("tab")
            tab.connect("toggled", lambda t, n=name: t.get_active() and pages.set_visible_child_name(n))
            tabs.append(tab)
            if first:
                tab.set_group(first)
            first = first or tab
            if name == "Photos":
                photos_tab = tab
        photos_tab.set_active(True)

        bar = Gtk.CenterBox()
        bar.set_center_widget(tabs)
        bar.set_end_widget(Gtk.WindowControls(side=Gtk.PackType.END))
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        content.add_css_class("card")
        content.set_overflow(Gtk.Overflow.HIDDEN)
        content.append(pages)
        main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, hexpand=True)
        main.append(Gtk.WindowHandle(child=bar))
        main.append(content)
        box = Gtk.Box(spacing=14, margin_top=14, margin_bottom=14, margin_start=14, margin_end=14)
        box.append(self.side)
        box.append(main)
        return box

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
            self.photos.set_sensitive(state == "ready")
            if state == "ready":
                self.photos.load_once()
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
