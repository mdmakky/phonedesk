"""The phone's screen in a window: H.264 from the phone app's video connection, mouse and keys back to it."""
import math
import time

import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gdk, GLib, Gst  # noqa: E402

from ..engine.bus import EngineError  # noqa: E402
from ..link.video import to_phone  # noqa: E402
from .widgets import Adw, Gtk  # noqa: E402

# do-timestamp + sync=false: show each frame as it arrives, the phone's clock is not ours
PIPELINE = ("appsrc name=src is-live=true do-timestamp=true format=time "
            "caps=video/x-h264,stream-format=byte-stream,alignment=au ! h264parse ! decodebin ! videoconvert ! "
            "gtk4paintablesink name=sink sync=false")
MOVE = 10  # px a press may wander and still be a tap
LONG_MS = 500
KEYS = {Gdk.KEY_BackSpace: "backspace", Gdk.KEY_Return: "enter", Gdk.KEY_KP_Enter: "enter", Gdk.KEY_Escape: "back"}


def gesture(dx, dy, ms):
    """What a press-and-release on the picture means on the phone."""
    if math.hypot(dx, dy) < MOVE:
        return "long" if ms >= LONG_MS else "tap"
    return "swipe"


class MirrorWindow(Adw.Window):
    def __init__(self, parent, companion, phone_name, on_closed):
        super().__init__(transient_for=None, title=f"{phone_name} screen", default_width=420, default_height=860)
        self.companion, self.on_closed = companion, on_closed
        self.size, self.frames, self.start = None, False, None
        Gst.init(None)
        self.pipeline = Gst.parse_launch(PIPELINE)
        self.src = self.pipeline.get_by_name("src")
        paintable = self.pipeline.get_by_name("sink").get_property("paintable")

        self.picture = Gtk.Picture(paintable=paintable, content_fit=Gtk.ContentFit.CONTAIN,
                                   can_shrink=True, hexpand=True, vexpand=True, focusable=True)
        self.picture.update_property([Gtk.AccessibleProperty.LABEL], ["Phone screen"])
        self.waiting = Adw.StatusPage(icon_name="phone-symbolic", title="Waiting for the phone",
                                      description="Tap Start now on the phone to share its screen.")
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.stack.add_named(self.waiting, "waiting")
        self.stack.add_named(self.picture, "screen")

        bar = Adw.HeaderBar()
        for icon, tip, key in (("go-previous-symbolic", "Back", "back"), ("go-home-symbolic", "Home", "home"),
                               ("view-app-grid-symbolic", "Recent apps", "recents")):
            button = Gtk.Button(icon_name=icon, tooltip_text=tip)
            button.connect("clicked", lambda _b, k=key: self._send(self.companion.key, k))
            bar.pack_start(button)
        view = Adw.ToolbarView(content=self.stack)
        view.add_top_bar(bar)
        self.set_content(view)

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
        self.connect("close-request", self._close)

    def open(self):
        self.pipeline.set_state(Gst.State.PLAYING)
        self.present()
        self._send(self.companion.mirror_start)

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
        self.stack.set_visible_child_name("screen")
        self.picture.grab_focus()
        return False

    def ended(self, reason):
        if self.pipeline is None:
            return False
        self.size = None
        self.waiting.set_title("Screen sharing stopped")
        self.waiting.set_description("Sharing was not allowed on the phone." if reason == "declined"
                                     else "Close this window and open it again to share once more.")
        self.stack.set_visible_child_name("waiting")
        return False

    def _send(self, action, *args):
        try:
            action(*args)
        except EngineError as e:
            self.waiting.set_title("Phone not connected")
            self.waiting.set_description(str(e))
            self.stack.set_visible_child_name("waiting")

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
