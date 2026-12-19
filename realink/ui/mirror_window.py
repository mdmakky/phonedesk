"""The phone's screen in a window shaped like the phone: H.264 from the phone app's video connection,
mouse and keys back to it. No title bar; a small bar of phone buttons appears while the pointer is over it."""
import math
import time

import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gdk, GLib, Gst  # noqa: E402

from ..engine.bus import EngineError  # noqa: E402
from ..link.video import to_phone  # noqa: E402
from .widgets import Adw, Gtk, label  # noqa: E402

# do-timestamp + sync=false: show each frame as it arrives, the phone's clock is not ours
PIPELINE = ("appsrc name=src is-live=true do-timestamp=true format=time "
            "caps=video/x-h264,stream-format=byte-stream,alignment=au ! h264parse ! decodebin ! "
            "queue leaky=downstream max-size-buffers=1 ! videoconvert ! gtk4paintablesink name=sink sync=false")
MOVE = 10  # px a press may wander and still be a tap
LONG_MS = 500
BEZEL = 8  # px of frame around the screen; the window corner is the screen corner plus this
KEYS = {Gdk.KEY_BackSpace: "backspace", Gdk.KEY_Return: "enter", Gdk.KEY_KP_Enter: "enter", Gdk.KEY_Escape: "back"}


def gesture(dx, dy, ms):
    """What a press-and-release on the picture means on the phone."""
    if math.hypot(dx, dy) < MOVE:
        return "long" if ms >= LONG_MS else "tap"
    return "swipe"


def top_pull(y_from, y_to):
    """A drag from the very top edge downwards (0..1 screen fractions): pull down the notification panel."""
    return y_from <= 0.04 and y_to - y_from >= 0.1


def window_size(width, height, screen_height):
    """Phone-shaped window: 82 % of the monitor height at most, never taller than 900 px."""
    tall = min(900, int(screen_height * 0.82)) - 2 * BEZEL
    return round(tall * width / height) + 2 * BEZEL, tall + 2 * BEZEL


class MirrorWindow(Adw.Window):
    def __init__(self, parent, companion, phone_name, on_closed):
        super().__init__(title=f"{phone_name} screen", default_width=420, default_height=880)
        self.add_css_class("mirror")
        self.companion, self.on_closed = companion, on_closed
        self.size, self.start = None, None
        Gst.init(None)
        self.pipeline = Gst.parse_launch(PIPELINE)
        self.src = self.pipeline.get_by_name("src")
        paintable = self.pipeline.get_by_name("sink").get_property("paintable")

        self.picture = Gtk.Picture(paintable=paintable, content_fit=Gtk.ContentFit.CONTAIN,
                                   can_shrink=True, hexpand=True, vexpand=True, focusable=True)
        self.picture.update_property([Gtk.AccessibleProperty.LABEL], [f"{phone_name} screen"])

        # waiting and stopped states live inside the phone frame, where the screen will be
        self.spinner = Adw.Spinner(width_request=32, height_request=32)
        self.title, self.detail = label("mirror-title"), label("mirror-detail")
        for w in (self.title, self.detail):
            w.set_xalign(0.5)
            w.set_justify(Gtk.Justification.CENTER)
        self.again = Gtk.Button(label="Share again", halign=Gtk.Align.CENTER, visible=False)
        self.again.add_css_class("pill")
        self.again.connect("clicked", lambda _b: self._share())
        notice = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, valign=Gtk.Align.CENTER,
                         margin_start=28, margin_end=28)
        notice.add_css_class("mirror-notice")
        for w in (self.spinner, self.title, self.detail, self.again):
            notice.append(w)
        self.again.set_margin_top(8)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=220)
        self.stack.add_named(notice, "notice")
        self.stack.add_named(self.picture, "screen")
        screen = Gtk.Box(margin_top=BEZEL, margin_bottom=BEZEL, margin_start=BEZEL, margin_end=BEZEL)
        screen.add_css_class("mirror-screen")
        screen.set_overflow(Gtk.Overflow.HIDDEN)  # rounds the video's corners like the phone's glass
        screen.append(self.stack)

        bar = Gtk.Box(spacing=2, halign=Gtk.Align.CENTER, valign=Gtk.Align.START, margin_top=BEZEL + 10)
        bar.add_css_class("mirror-bar")
        for icon, tip, action in (("go-previous-symbolic", "Back", lambda: self._send(self.companion.key, "back")),
                                  ("go-home-symbolic", "Home", lambda: self._send(self.companion.key, "home")),
                                  ("view-app-grid-symbolic", "Recent apps",
                                   lambda: self._send(self.companion.key, "recents")),
                                  ("preferences-system-notifications-symbolic", "Notifications",
                                   lambda: self._send(self.companion.key, "notifications")),
                                  (None, None, None),
                                  ("window-close-symbolic", "Close", self.close)):
            if icon is None:
                bar.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL, margin_top=8, margin_bottom=8))
                continue
            button = Gtk.Button(icon_name=icon, tooltip_text=tip)
            button.update_property([Gtk.AccessibleProperty.LABEL], [tip])
            button.connect("clicked", lambda _b, a=action: a())
            bar.append(button)
        self.bar = Gtk.Revealer(child=bar, transition_type=Gtk.RevealerTransitionType.CROSSFADE,
                                transition_duration=180, halign=Gtk.Align.CENTER, valign=Gtk.Align.START,
                                reveal_child=True)

        overlay = Gtk.Overlay(child=screen)
        overlay.add_overlay(self.bar)
        self.set_content(Gtk.WindowHandle(child=overlay))  # drag the bezel to move the window

        hover = Gtk.EventControllerMotion()
        hover.connect("enter", lambda *_: self.bar.set_reveal_child(True))
        hover.connect("leave", lambda *_: self.bar.set_reveal_child(not self.size))
        self.add_controller(hover)
        drag = Gtk.GestureDrag(button=Gdk.BUTTON_PRIMARY)
        drag.connect("drag-begin", self._begin)
        drag.connect("drag-end", self._end)
        self.picture.add_controller(drag)
        back = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
        back.connect("released", lambda *_: self._send(self.companion.key, "back"))
        self.picture.add_controller(back)
        scroll = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL)
        scroll.connect("scroll", self._scroll)
        self.picture.add_controller(scroll)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        self.add_controller(keys)
        close = Gtk.ShortcutController()
        close.add_shortcut(Gtk.Shortcut(trigger=Gtk.ShortcutTrigger.parse_string("<Control>w"),
                                        action=Gtk.CallbackAction.new(lambda *_: self.close() or True)))
        self.add_controller(close)
        self.connect("close-request", self._close)
        self._notice("Waiting for your phone", "Tap Start now on the phone to share its screen.", busy=True)

    def open(self):
        self.pipeline.set_state(Gst.State.PLAYING)
        self.present()
        self._share()

    def _share(self):
        self._notice("Waiting for your phone", "Tap Start now on the phone to share its screen.", busy=True)
        self._send(self.companion.mirror_start)

    def _notice(self, title, detail, busy=False, again=False):
        self.size = None
        self.title.set_label(title)
        self.detail.set_label(detail)
        self.spinner.set_visible(busy)
        self.again.set_visible(again)
        self.stack.set_visible_child_name("notice")
        self.bar.set_reveal_child(True)

    # video thread
    def feed(self, item):
        if item is None:
            GLib.idle_add(self.ended, "")
        elif isinstance(item, dict):
            GLib.idle_add(self._sized, item["width"], item["height"])
        else:
            for _pts, _flags, data in item:
                self.src.emit("push-buffer", Gst.Buffer.new_wrapped(data))

    def _sized(self, width, height):
        self.size = (width, height)
        monitor = self.get_display().get_monitor_at_surface(self.get_surface()) if self.get_surface() else None
        self.set_default_size(*window_size(width, height, monitor.get_geometry().height if monitor else 1080))
        self.stack.set_visible_child_name("screen")
        self.bar.set_reveal_child(False)
        self.picture.grab_focus()
        return False

    def ended(self, reason):
        if self.pipeline is None:
            return False
        if reason == "declined":
            self._notice("Sharing was not allowed", "Your phone said no. Share again to ask once more.", again=True)
        else:
            self._notice("Screen sharing stopped", "The phone stopped sharing its screen.", again=True)
        return False

    def _send(self, action, *args):
        try:
            action(*args)
        except EngineError as e:
            self._notice("Phone not connected", str(e), again=True)

    def _point(self, x, y):
        if not self.size:
            return None
        return to_phone(x, y, self.picture.get_width(), self.picture.get_height(), *self.size)

    def _begin(self, _gesture, x, y):
        self.start = (x, y, time.monotonic())
        self.picture.grab_focus()

    def _end(self, _gesture, dx, dy):
        if not self.start:
            return
        x, y, began = self.start
        self.start = None
        ms = int((time.monotonic() - began) * 1000)
        a, b = self._point(x, y), self._point(x + dx, y + dy)
        kind = gesture(dx, dy, ms)
        if a is None:
            return
        if kind == "swipe" and b is not None and top_pull(a[1], b[1]):
            # the phone's own pull-down from the status bar: a dispatched swipe there does not open it
            self._send(self.companion.key, "notifications")
            return
        if kind == "tap":
            self._send(self.companion.tap, *a)
        elif kind == "long":
            self._send(self.companion.long_press, *a)
        elif b is not None:
            self._send(self.companion.swipe, *a, *b, max(ms, 80))

    def _scroll(self, _controller, _dx, dy):
        if self.size:
            to = min(max(0.5 - dy * 0.12, 0.05), 0.95)
            self._send(self.companion.swipe, 0.5, 0.5, 0.5, to, 150)
        return True

    def _key(self, _controller, keyval, _code, state):
        if state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK):
            return False
        if keyval in KEYS:
            self._send(self.companion.key, KEYS[keyval])
            return True
        char = chr(Gdk.keyval_to_unicode(keyval) or 0)
        if char.isprintable() and char != "\0":
            self._send(self.companion.type_text, char)
            return True
        return False

    def _close(self, _window):
        try:
            self.companion.mirror_stop()
        except EngineError:
            pass
        self.pipeline.set_state(Gst.State.NULL)
        self.pipeline = None
        self.on_closed()
        return False
