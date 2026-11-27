from pathlib import Path

from gi.repository import Gdk, Gio, GLib

from ..engine.bus import Bus, EngineError
from ..engine.calls import SERVICE as TELEPHONY, Calls
from ..engine.devices import Devices
from ..engine.phonebook import name_lookup
from ..engine.features import Features
from ..engine.notifications import Notifications
from .calls_page import CallsPage
from .messages_page import MessagesPage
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
        self.side = SidePanel(self.guard, self._choose)
        self.photos = PhotosPage(self.toast)
        self.messages = MessagesPage(self.guard)
        pages = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, vexpand=True, hexpand=True)
        tabs = Gtk.Box(spacing=26, hexpand=True, margin_start=14)
        self.tabs = {}
        try:
            calls = CallsPage(Calls(Bus(TELEPHONY)), self.guard,
                              lambda: self.tabs["Calls"].set_active(True),
                              lambda contacts: self.messages.set_names(name_lookup(contacts)))
        except EngineError:
            calls = None
        self.calls = calls
        for name, icon, child in (
                ("Calls", "call-start-symbolic", calls), ("Messages", "mail-unread-symbolic", self.messages),
                ("Photos", "image-x-generic-symbolic", self.photos), ("Apps", "view-app-grid-symbolic", None)):
            child = child or Adw.StatusPage(title=name, icon_name=icon, description="Coming in a later version")
            pages.add_named(child, name)
            tab = Gtk.ToggleButton(child=Adw.ButtonContent(icon_name=icon, label=name))
            tab.add_css_class("tab")
            tab.connect("toggled", lambda t, n=name: t.get_active() and pages.set_visible_child_name(n))
            tabs.append(tab)
            if self.tabs:
                tab.set_group(self.tabs["Calls"])
            self.tabs[name] = tab
        self.tabs["Photos"].set_active(True)
        if calls:
            # shortcut: polls the call list, use ObjectManager signals if the delay is noticed
            GLib.timeout_add_seconds(2, lambda: calls.refresh() or True)
            calls.refresh()

        bar = Gtk.Box(spacing=6, margin_top=6, margin_end=8)
        bar.append(tabs)
        bar.append(button("edit-paste-symbolic", "Send clipboard text to phone", self._clipboard))
        bar.append(Gtk.WindowControls(side=Gtk.PackType.END))
        content = Gtk.Box(vexpand=True)
        content.add_css_class("content")
        content.append(pages)
        main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, hexpand=True)
        main.append(Gtk.WindowHandle(child=bar))
        main.append(content)

        name = Gtk.Label(label="REA Link", xalign=0, margin_start=4)
        name.add_css_class("dim")
        sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10,
                          margin_top=10, margin_bottom=12, margin_start=12, margin_end=12)
        sidebar.append(Gtk.WindowHandle(child=name))
        self.side.set_vexpand(True)
        sidebar.append(self.side)
        box = Gtk.Box()
        box.append(sidebar)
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
            self.messages.set_device(self.bus, self.device.id)
            self.messages.set_sensitive(state == "ready")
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
