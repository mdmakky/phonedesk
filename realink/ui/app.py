import logging
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from gi.repository import Gdk, Gio, GLib

from .. import settings
from ..engine.bus import Bus, EngineError
from ..engine.calls import SERVICE as TELEPHONY, Calls
from ..engine.phone import ICON_CACHE, Companion, CompanionMessages, CompanionPhotos, _icon_file, send_clipboard, send_files
from ..link.announce import announce
from ..link.identity import ensure_identity
from ..link.pairing import CODE_LIFETIME, Pairing
from ..link.server import LinkServer
from ..link.transfer import free_path, safe_name
from ..engine.phonebook import name_lookup
from ..engine.messages import is_new_sms
from .apps_page import AppsPage
from .files_page import FilesPage
from .mirror_window import MirrorWindow
from .camera import CameraWindow
from . import pair_page
from .calls_page import CallsPage
from .messages_page import MessagesPage
from .photos_page import PhotosPage
from .settings_page import SettingsPage
from .side_panel import SidePanel
from .state import view_state
from .widgets import Adw, Gtk



class App(Adw.Application):
    def __init__(self, background=False, open_app=None):
        super().__init__(application_id="io.github.realink", flags=Gio.ApplicationFlags.HANDLES_OPEN)
        self.wanted_files = []  # files "Send to phone" gave us, sent once the phone connects
        self.wanted_app = open_app  # a phone app a desktop launcher asked for, opened once the phone connects
        self.start_hidden, self.name_of = background, lambda number: number
        self.started_ms, self.alerted = int(time.time() * 1000), set()
        self.settings, self.accent_css = settings.load(), None
        self.window = self.phone = None
        self.pending = False

    def do_activate(self):
        hidden = self._ensure_built() and self.start_hidden
        if not hidden:
            self.window.present()
        self.refresh()

    def _ensure_built(self):
        """True when this call built the window."""
        if self.window is not None:
            return False
        self._build()
        self._actions()
        self.window.set_hide_on_close(True)  # keep watching for calls
        self.hold()
        return True

    def do_open(self, files, _n_files, _hint):
        """Files from "Send to phone" in the file manager; the window stays where it is."""
        self._ensure_built()
        self.wanted_files += files
        self.refresh()  # sends them when the phone is connected
        if self.wanted_files:
            if self.phone is None:
                self.window.present()  # nothing paired yet: show how to link a phone
            else:
                self._say("Sending when your phone connects")

    def _actions(self):
        for name, handler in (("answer", lambda p: self.guard(self.calls.calls.answer, p)),
                              ("hangup", lambda p: self.guard(self.calls.calls.hangup, p))):
            action = Gio.SimpleAction.new(name, GLib.VariantType("s"))
            action.connect("activate", lambda _a, target, h=handler: h(target.get_string()))
            self.add_action(action)
        # keyboard shortcuts, following the reference app where it has one
        for name, accels, handler in (
                ("tab-calls", ["<Control>1"], lambda: self.tabs["Calls"].set_active(True)),
                ("tab-messages", ["<Control>2"], lambda: self.tabs["Messages"].set_active(True)),
                ("tab-photos", ["<Control>3"], lambda: self.tabs["Photos"].set_active(True)),
                ("tab-apps", ["<Control>4"], lambda: self.tabs["Apps"].set_active(True)),
                ("tab-files", ["<Control>5"], lambda: self.tabs["Files"].set_active(True)),
                ("dnd", ["<Control><Shift>d"], lambda: self.side._toggle_dnd()),
                ("mute", ["<Control><Shift>m"], lambda: self.calls and self.calls._mute()),
                ("screen", ["<Control>p"], self._mirror),
                ("webcam", ["<Control><Shift>c"], self._webcam),
                ("settings", ["<Control>comma"], self._settings),
                ("quit", ["<Control>q"], self.quit)):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda *_a, h=handler: h())
            self.add_action(action)
            self.set_accels_for_action(f"app.{name}", accels)
        for name, handler in (("shot-copy", self._shot_copy), ("shot-save", self._shot_save)):
            action = Gio.SimpleAction.new(name, GLib.VariantType("x"))
            action.connect("activate", lambda _a, photo_id, h=handler: h(photo_id.get_int64()))
            self.add_action(action)
        open_app = Gio.SimpleAction.new("open-app", GLib.VariantType("s"))
        open_app.connect("activate", lambda _a, package: self._open_phone_app(package.get_string()))
        self.add_action(open_app)
        show = Gio.SimpleAction.new("show", None)
        show.connect("activate", lambda *_: self.window.present())
        self.add_action(show)

    def _ring(self, started, stopped):
        for path in stopped:
            self.withdraw_notification(path)
        for call in started:
            if self.window.is_active():
                continue  # the Calls tab is already in front of the user
            note = Gio.Notification.new("Incoming call")
            note.set_body(self.name_of(call.number))
            note.set_priority(Gio.NotificationPriority.URGENT)
            note.set_default_action("app.show")
            for label, action in (("Answer", "app.answer"), ("Hang up", "app.hangup")):
                note.add_button_with_target(label, action, GLib.Variant("s", call.path))
            self.send_notification(call.path, note)

    def _contacts(self, contacts):
        self.name_of = name_lookup(contacts)
        self.messages.set_names(self.name_of)

    def do_shutdown(self):
        if getattr(self, "withdraw", None):
            try:
                self.withdraw()
            except EngineError:
                pass
        if getattr(self, "link", None):
            self.link.stop()
        if self.window:
            # queued thumbnails would otherwise keep the process alive after the window closes
            self.photos.pool.shutdown(wait=False, cancel_futures=True)
        Adw.Application.do_shutdown(self)

    def _build(self):
        self.window = Adw.ApplicationWindow(application=self, title="PhoneDesk",
                                            default_width=1280, default_height=800)
        self._style()
        self._apply_settings(self.settings)
        self.toasts = Adw.ToastOverlay()
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        start = Gtk.Button(label="Show pairing code", halign=Gtk.Align.CENTER)
        start.add_css_class("suggested-action")
        start.add_css_class("pill")
        start.connect("clicked", lambda _b: self._pair())
        setup = Adw.StatusPage(icon_name="io.github.realink", title="Link your Android phone", child=start,
                               description="Install PhoneDesk on the phone, open it and scan the code. "
                                           "Keep both on the same Wi-Fi. No account needed.")
        self.stack.add_named(self._with_header(setup), "setup")
        self.stack.add_named(self._main_view(), "main")
        self._start_link()
        if self.link and self.pairing.phones():
            self.stack.set_visible_child_name("main")  # a paired PC starts on the main view, no setup flash
        self.settings_page.on_pair = self._pair
        self.settings_page.on_use = self._use_phone
        self.toasts.set_child(self.stack)
        self.window.set_content(self.toasts)
        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect("drop", lambda _t, files, _x, _y: self._send(files.get_files()))
        self.window.add_controller(drop)
        if self.calls:
            # narrow windows: the dial pad gives way so call history keeps a readable width
            narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 1150sp"))
            for prop, value in (("width-request", 260), ("margin-start", 20), ("margin-end", 20)):
                narrow.add_setter(self.calls.dial_column, prop, value)
            self.window.add_breakpoint(narrow)
            self.window.set_size_request(900, 600)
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
        self.apps = AppsPage(self.toast)
        self.files = FilesPage(self.toast)
        self.side = SidePanel(self.guard, self._choose, self._reload, self._mirror)
        self.photos = PhotosPage(self.toast)
        self.badge = Gtk.Label(halign=Gtk.Align.END, valign=Gtk.Align.START, visible=False)
        self.badge.add_css_class("badge")
        self.messages = MessagesPage(self.guard, self._unread, self._call_number)
        pages = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, vexpand=True, hexpand=True)
        tabs = Gtk.Box(spacing=8, hexpand=True, margin_start=8)
        self.tabs = {}
        try:
            calls = CallsPage(Calls(Bus(TELEPHONY)), self.guard,
                              lambda: self.tabs["Calls"].set_active(True),
                              self._contacts, self._ring)
        except EngineError:
            calls = None
        self.calls = calls
        for name, icon, child in (
                ("Calls", "call-start-symbolic", calls), ("Messages", "mail-unread-symbolic", self.messages),
                ("Photos", "image-x-generic-symbolic", self.photos), ("Apps", "view-app-grid-symbolic", self.apps),
                ("Files", "folder-symbolic", self.files)):
            child = child or Adw.StatusPage(title=name, icon_name=icon, description="Coming in a later version")
            pages.add_named(child, name)
            icon_widget = Gtk.Overlay(child=Gtk.Image(icon_name=icon, margin_end=9, margin_top=5,
                                                      margin_start=1, margin_bottom=1))
            if name == "Messages":
                icon_widget.add_overlay(self.badge)
            line = Gtk.Box(spacing=6)
            line.append(icon_widget)
            line.append(Gtk.Label(label=name))
            mark = Gtk.Box(halign=Gtk.Align.CENTER)
            mark.add_css_class("tab-mark")
            face = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            face.append(line)
            face.append(mark)
            tab = Gtk.ToggleButton(child=face)
            tab.update_property([Gtk.AccessibleProperty.LABEL], [name])  # the label inside is not read out
            tab.add_css_class("tab")
            tab.connect("toggled", lambda t, n=name: t.get_active() and pages.set_visible_child_name(n))
            tabs.append(tab)
            if self.tabs:
                tab.set_group(self.tabs["Calls"])
            self.tabs[name] = tab
        self.tabs["Calls"].set_active(True)
        if calls:
            # shortcut: polls the call list, use ObjectManager signals if the delay is noticed
            GLib.timeout_add_seconds(2, lambda: calls.refresh() or True)
            GLib.idle_add(lambda: calls.refresh() and False)  # after the phone-app link is set up

        menu = Gtk.MenuButton(icon_name="view-more-symbolic", tooltip_text="More")
        menu.add_css_class("flat")
        choices = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        popover = Gtk.Popover(child=choices)
        for text, action in (("Send clipboard to phone", self._clipboard),
                             ("Send files to phone", self._choose), ("Refresh", self._reload)):
            item = Gtk.Button(child=Gtk.Label(label=text, xalign=0))
            item.add_css_class("flat")
            item.connect("clicked", lambda _b, a=action: (popover.popdown(), a()))
            choices.append(item)
        options = Gtk.Button(child=Gtk.Label(label="Settings", xalign=0))
        options.add_css_class("flat")
        options.connect("clicked", lambda _b: (popover.popdown(), self._settings()))
        choices.append(options)
        close = Gtk.Button(child=Gtk.Label(label="Quit PhoneDesk", xalign=0))
        close.add_css_class("flat")
        close.connect("clicked", lambda _b: self.quit())
        choices.append(close)
        menu.set_popover(popover)

        gear = Gtk.Button(icon_name="emblem-system-symbolic", tooltip_text="Settings")
        gear.add_css_class("flat")
        gear.connect("clicked", lambda _b: self._settings())
        bar = Gtk.Box(spacing=2, margin_end=10, margin_bottom=4)
        bar.append(tabs)
        bar.append(menu)
        bar.append(gear)
        content = Gtk.Box(vexpand=True)
        content.add_css_class("content")
        content.set_overflow(Gtk.Overflow.HIDDEN)
        content.append(pages)
        main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        main.append(bar)
        main.append(content)

        title = Gtk.Box(spacing=8, margin_start=14, hexpand=True)
        title.append(Gtk.Image(icon_name="io.github.realink", pixel_size=18))  # installed by install.sh / the RPM
        name = Gtk.Label(label="PhoneDesk")
        name.add_css_class("app-name")
        title.append(name)
        titlebar = Gtk.Box(margin_top=4, margin_end=6, margin_bottom=2)
        titlebar.append(title)
        titlebar.append(Gtk.WindowControls(side=Gtk.PackType.END))

        self.side.set_margin_start(24)
        self.side.set_margin_end(24)
        self.side.set_margin_top(6)
        self.side.set_margin_bottom(12)
        phone = Gtk.Box(vexpand=True)
        phone.append(self.side)
        phone.append(main)
        self.settings_page = SettingsPage(lambda: self.body.set_visible_child_name("phone"),
                                          self._apply_settings, self._unpair, self.toast)
        self.body = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, vexpand=True)
        self.body.add_named(phone, "phone")
        self.body.add_named(self.settings_page, "settings")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(Gtk.WindowHandle(child=titlebar))
        box.append(self.body)
        return box

    def _settings(self):
        self.settings_page.show_for(self.pairing.phones() if self.link else [], self.phone["id"] if self.phone else None)
        self.body.set_visible_child_name("settings")

    def _apply_settings(self, values):
        self.settings = values
        Adw.StyleManager.get_default().set_color_scheme({
            "light": Adw.ColorScheme.FORCE_LIGHT, "dark": Adw.ColorScheme.FORCE_DARK,
        }.get(values["theme"], Adw.ColorScheme.DEFAULT))
        colour = settings.ACCENTS[values["accent"]]
        display = self.window.get_display()
        if self.accent_css:
            Gtk.StyleContext.remove_provider_for_display(display, self.accent_css)
            self.accent_css = None
        if colour:  # "system" leaves the desktop's own accent in place
            self.accent_css = Gtk.CssProvider()
            self.accent_css.load_from_string(
                f"@define-color accent_bg_color {colour}; @define-color accent_color {colour};"
                f"@define-color accent_fg_color #ffffff;")
            Gtk.StyleContext.add_provider_for_display(
                display, self.accent_css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)

    def _unpair(self, phone_id):
        self.pairing.forget(phone_id)
        self.link.disconnect(phone_id)  # the phone then hears it is unknown and forgets the PC too
        self.body.set_visible_child_name("phone")
        self.queue_refresh()

    def _use_phone(self, phone_id):
        """Settings › My Devices › Use: switch every page to that phone."""
        self.companion.preferred = phone_id
        self._apply_settings({**self.settings, "phone": phone_id})
        try:
            settings.save(self.settings)
        except OSError as e:
            self.toast(f"Could not save settings: {e}")
        self.body.set_visible_child_name("phone")
        self.queue_refresh()

    def _note_banner(self, kind, note):
        """A new phone notification as a desktop banner, the way the reference app shows them."""
        banner_id = f"note-{note['id']}"
        if kind == "removed":
            self.withdraw_notification(banner_id)
            return
        if not self.settings["note_alerts"] or self.window.is_active() or note["app"] in settings.load()["muted"]:
            return
        banner = Gio.Notification.new(": ".join(filter(None, (note["app"], note["title"]))) or "Phone notification")
        banner.set_body(" ".join(note["text"].split())[:200] or None)
        icon = _icon_file(note["icon"], ICON_CACHE)
        if icon:
            banner.set_icon(Gio.FileIcon.new(Gio.File.new_for_path(icon)))
        banner.set_default_action("app.show")
        self.send_notification(banner_id, banner)

    def _open_link(self, url):
        """A web link the user shared on the phone ("continue on PC")."""
        Gtk.UriLauncher(uri=url).launch(self.window, None, None)
        self.toast("Opened a link from your phone")

    def _screenshot(self, shot):
        """A screenshot just taken on the phone: a banner with its picture, Copy and Save."""
        photos = CompanionPhotos(self.companion)
        self.shot_names[shot["id"]] = shot["name"]

        def show(thumb):
            banner = Gio.Notification.new("New screenshot from your phone")
            banner.set_body(shot["name"])
            if thumb:
                banner.set_icon(Gio.FileIcon.new(Gio.File.new_for_path(thumb)))
            for label, action in (("Copy", "app.shot-copy"), ("Save", "app.shot-save")):
                banner.add_button_with_target(label, action, GLib.Variant("x", shot["id"]))
            banner.set_default_action("app.show")
            self.send_notification(f"shot-{shot['id']}", banner)
            self.photos.reload()
            return False

        def work():
            try:
                thumb = photos.thumbnail(shot["id"])
            except EngineError:
                thumb = None
            GLib.idle_add(show, thumb)
            try:
                photos.full(shot["id"])  # fetch the original now, so Copy and Save are instant
            except EngineError:
                pass  # Copy fetches it again and reports the error

        threading.Thread(target=work, daemon=True).start()

    def _with_photo(self, photo_id, done):
        """Fetch the full picture off the UI thread, then call done(path) on it."""
        photos = CompanionPhotos(self.companion)

        def work():
            try:
                path, error = photos.full(photo_id), None
            except EngineError as e:
                path, error = None, str(e)
            GLib.idle_add(lambda: (done(path) if path else self.toast(f"Could not get the screenshot: {error}"))
                          and False)

        threading.Thread(target=work, daemon=True).start()

    def _shot_copy(self, photo_id):
        def done(path):
            try:
                texture = Gdk.Texture.new_from_filename(path)
            except GLib.Error as e:
                self.toast(f"Could not copy: {e.message}")
                return
            # PNG: what most apps (browsers, editors, chat apps) take on paste; few accept JPEG
            self._copy(texture.save_to_png_bytes().get_data(), "image/png", Gdk.ContentProvider.new_for_value(texture),
                       "Screenshot copied")
        self._with_photo(photo_id, done)

    def _copy(self, data, mime, content, done_text):
        """Put phone data on the PC clipboard. Wayland only lets the focused app do that, and a banner
        button or a background phone message leaves PhoneDesk unfocused, so wl-copy does it when present."""
        if not self.window.is_active() and shutil.which("wl-copy"):
            try:
                subprocess.run(["wl-copy", "--type", mime], input=data, check=True, timeout=5)
                note = Gio.Notification.new(done_text)
                note.set_body("Ready to paste")
                self.send_notification("copied", note)
                return
            except (OSError, subprocess.SubprocessError):
                pass  # fall back to bringing the window up
        if self.window.is_active():
            self.window.get_clipboard().set_content(content)
            self.toast(done_text)
            return
        handler = None

        def focused(window, _param):
            if window.is_active():
                window.disconnect(handler)
                window.get_clipboard().set_content(content)
                self.toast(done_text)

        handler = self.window.connect("notify::is-active", focused)
        self.window.present()

    def _shot_save(self, photo_id):
        def done(path):
            folder = Path(GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES) or Path.home()) / "PhoneDesk"
            try:
                folder.mkdir(parents=True, exist_ok=True)
                target = free_path(folder, safe_name(self.shot_names.get(photo_id) or Path(path).name))
                shutil.copyfile(path, target)
            except OSError as e:
                self.toast(f"Could not save: {e}")
                return
            self.toast(f"Saved to {target}")
        self._with_photo(photo_id, done)

    def _sms(self, message):
        if not is_new_sms(message, self.started_ms, self.alerted):
            return
        if self.settings["note_alerts"] and self.companion.notification_access():
            return  # the phone's own message notification already raised a banner
        if not self.settings["sms_alerts"] or self.window.is_active():
            return
        note = Gio.Notification.new(", ".join(map(self.name_of, message.numbers)) or "New message")
        note.set_body(" ".join(message.body.split())[:200] or "Attachment")
        note.set_default_action("app.show")
        self.send_notification(f"sms-{message.thread}", note)

    def _mirror(self):
        if self.companion and self.companion.active():
            if self.mirror_window is None:
                self.mirror_window = MirrorWindow(self.window, self.companion, self.companion.active()["name"],
                                                  self._mirror_closed)
                self.mirror_window.open()
            else:
                self.mirror_window.present()
        else:
            self.toast("Your phone is not connected")

    def _open_phone_app(self, package):
        if not self._own():
            self.wanted_app = package
            self.toast("Opening it when your phone connects")
            return
        self.wanted_app = None
        self.guard(self.companion.open_app, package)
        self._mirror()

    def _mirror_closed(self):
        self.mirror_window = None

    def _video(self, _phone, item):
        """Video thread. The first item says screen or camera; packets with nowhere to go are dropped."""
        if isinstance(item, dict):
            self.video_kind = item.get("kind", "screen")
        if self.video_kind == "camera":
            window = self.camera
            if window is not None:
                window.feed(item)
            return
        window = self.mirror_window
        if window is not None:
            window.feed(item)

    def _webcam(self, _on=None):
        """Side panel button: open the phone camera window (preview, back / front, stop)."""
        if self.camera is not None:
            self.camera.ensure_running()
            return
        if not self._own():
            self.toast("Your phone is not connected")
            return
        self.camera = CameraWindow(self.companion, self.settings["camera"], self._camera_facing, self._camera_closed,
                                   self.settings["camera_preview"], self._camera_preview)
        self.camera.set_application(self)
        self.side.set_camera(True)
        self.camera.open()

    def _camera_preview(self, on):
        self._apply_settings({**self.settings, "camera_preview": on})
        try:
            settings.save(self.settings)
        except OSError:
            pass  # the choice still holds for this session

    def _camera_facing(self, facing):
        self._apply_settings({**self.settings, "camera": facing})
        try:
            settings.save(self.settings)
        except OSError:
            pass  # the choice still holds for this session

    def _camera_stopped(self, reason):
        logging.getLogger("realink.ui").info("phone camera stopped: %s", reason[:60])
        if self.camera:
            self.camera.stopped(reason)

    def _camera_closed(self):
        self.camera = None
        self.side.set_camera(False)

    def _start_link(self):
        """The connection to the PhoneDesk phone app."""
        self.companion, self.link, self.withdraw, self.pair_dialog = None, None, None, None
        self.mirror_window, self.shot_names = None, {}
        self.camera, self.video_kind = None, "screen"
        folder = Path(GLib.get_user_data_dir()) / "realink"
        try:
            self.identity = ensure_identity(folder)
            self.pairing = Pairing(folder / "phones.json")
            self.link = LinkServer(self.identity, self.pairing,
                                   lambda kind, data: GLib.idle_add(self._link_event, kind, data),
                                   on_video=self._video)
            self.link.start()
        except (OSError, subprocess.SubprocessError) as e:
            self.link = None
            GLib.idle_add(lambda: self.toast(f"Phone app link is off: {e}") and False)
            return
        self.companion = Companion(self.link)
        self.companion.preferred = self.settings["phone"]
        self.companion.on_change(self.queue_refresh)
        self.companion.sms_callbacks.append(self._sms)  # desktop alerts for new SMS
        self.companion.on_note(self._note_banner)
        self.companion.on_screenshot(self._screenshot)
        self.companion.on_url(self._open_link)
        self.companion.on_camera_stopped(self._camera_stopped)
        self.side.on_camera = self._webcam
        self.companion.on_file(lambda path: self.toast(f"Received {path.name} in Downloads"))
        self.companion.on_clipboard(self._phone_clipboard)
        self.apps.companion, self.apps.show_screen = self.companion, self._mirror
        self.files.companion = self.companion
        self.companion.on_mirror_stopped(lambda reason: self.mirror_window and self.mirror_window.ended(reason))
        if self.calls:
            self.calls.bluetooth_book = not self.pairing.phones()
        self.side.companion = self.companion
        try:
            self.withdraw = announce(Bus("org.freedesktop.Avahi", system=True),
                                     f"PhoneDesk on {GLib.get_host_name()}", self.link.port)
        except EngineError:
            pass  # phones can still use the address in the QR code

    def _link_event(self, kind, data):
        self.companion.handle(kind, data)
        if kind == "paired":
            if self.pair_dialog:
                self.pair_dialog.close()
            self.toast(f"{data['name']} paired")
        elif kind == "pair.failed" and self.pair_dialog and self.pairing.code is None:
            self._pair()  # too many wrong codes burnt this one: show a fresh code
        return False

    def _pair(self):
        if not self.link:
            self.toast("The phone app link could not start")
            return
        if self.pair_dialog:
            self.pair_dialog.close()
        dialog = self.pair_dialog = pair_page.present(self.window, self.pairing, self.identity, self.link.port,
                                                      GLib.get_host_name())

        def closed(_d):
            if self.pair_dialog is dialog:
                self.pair_dialog = None
        dialog.connect("closed", closed)
        # an expired code cannot pair: swap in a fresh one while the dialog stays open
        GLib.timeout_add_seconds(CODE_LIFETIME, lambda: (self.pair_dialog is dialog and self._pair(), False)[1])

    def _phone_clipboard(self, text):
        self._copy(text.encode(), "text/plain;charset=utf-8", Gdk.ContentProvider.new_for_value(text),
                   "Copied from your phone")

    def _call_number(self, number):
        if self.calls:
            self.calls.dial_number(number)
            self.tabs["Calls"].set_active(True)

    def _unread(self, count):
        self.badge.set_label(str(min(count, 99)))
        self.badge.set_visible(count > 0)

    def _own(self):
        return self.companion is not None and self.companion.active() is not None

    def _reload(self):
        self.side.shown = None
        self.refresh()
        if self._own():
            self.photos.reload()
            self.messages.load()
            if self.calls:
                self.calls.load()

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text)))

    def _say(self, text):
        """A toast, or a desktop notification while the window is not in front."""
        if self.window.is_active():
            self.toast(text)
            return
        note = Gio.Notification.new(text)
        note.set_default_action("app.show")
        self.send_notification("sending", note)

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
        phones = self.pairing.phones() if self.link else []
        state, self.phone = view_state(phones, self.companion.active() if self.companion else None,
                                       self.settings["phone"])
        self.stack.set_visible_child_name("setup" if state == "setup" else "main")
        if self.phone:
            own = state == "ready"
            self.side.show(self.phone, own)
            if own:
                self.photos.set_device(self.phone["id"], CompanionPhotos(self.companion))
                self.messages.set_device(self.phone["id"], CompanionMessages(self.companion))
            if self.calls:
                wanted = self.companion.phonebook if own else None
                if self.calls.fetch_phonebook != wanted:
                    self.calls.fetch_phonebook = wanted
                    self.calls.load()
            for page in (self.apps, self.messages, self.photos, self.files):
                page.set_sensitive(own)
            if own:
                self.photos.load_once()
                if self.wanted_app:
                    self._open_phone_app(self.wanted_app)
                if self.wanted_files:
                    files, self.wanted_files = self.wanted_files, []
                    self._send(files)
        return False

    def _send(self, files, then=lambda: None):
        """then: runs off the UI thread when the transfer is over, sent or not."""
        if not self._own():
            self.toast("Your phone is not connected")
            return False
        paths = [f.get_path() for f in files if f.get_path()]
        if not paths:
            self.toast("Only local files can be sent")
            return False
        def work():
            try:
                send_files(self.companion, paths)
                result = f"Sent {len(paths)} file(s)"
            except (EngineError, OSError) as e:
                result = f"Could not send: {e}"
            finally:
                then()
            GLib.idle_add(lambda: self._say(result) and False)
        threading.Thread(target=work, daemon=True).start()
        self._say(f"Sending {len(paths)} file(s)")
        return True

    def _choose(self):
        def done(dialog, result):
            try:
                self._send(list(dialog.open_multiple_finish(result)))
            except GLib.Error:
                pass  # dialog dismissed
        Gtk.FileDialog().open_multiple(self.window, None, done)

    def _clipboard(self):
        """Copied files, text or a picture. Text wins over a picture: spreadsheets offer both."""
        if not self._own():
            self.toast("Your phone is not connected")
            return
        clipboard = self.window.get_clipboard()
        formats = clipboard.get_formats().union_deserialize_gtypes()
        kind = next((k for k in (Gdk.FileList, str, Gdk.Texture) if formats.contain_gtype(k)), None)
        if kind is None:
            self.toast("The clipboard has nothing to send")
            return

        def done(_c, result):
            try:
                value = clipboard.read_value_finish(result)
            except GLib.Error as e:
                self.toast(f"Could not read the clipboard: {e.message}")
                return
            if kind is Gdk.FileList:
                self._send(value.get_files())
            elif kind is Gdk.Texture:
                self._send_picture(value)
            elif value:
                self.guard(send_clipboard, self.companion, value)
                self.toast("Clipboard text sent")
        clipboard.read_value_async(kind, GLib.PRIORITY_DEFAULT, None, done)

    def _send_picture(self, texture):
        folder = Path(tempfile.mkdtemp(prefix="phonedesk-"))
        path = folder / time.strftime("Clipboard %Y-%m-%d %H-%M-%S.png")

        def clean():
            shutil.rmtree(folder, ignore_errors=True)
        if not texture.save_to_png(str(path)) or not self._send([Gio.File.new_for_path(str(path))], clean):
            clean()
            self.toast("Could not send the picture")
