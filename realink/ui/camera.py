"""The phone's camera as a PC webcam, in a small window with a live preview and a back / front choice.
The same picture goes to a PipeWire camera node that video apps (Meet in Firefox, Zoom, OBS, GNOME Snapshot)
list as "PhoneDesk camera". Closing the window stops the camera."""
from pathlib import Path

import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

from ..engine.bus import EngineError  # noqa: E402
from .widgets import Adw, Gtk, label  # noqa: E402

LABEL = "PhoneDesk camera"
DECODE = ("appsrc name=src is-live=true do-timestamp=true format=time "
          "caps=video/x-h264,stream-format=byte-stream,alignment=au ! h264parse ! decodebin ! videoconvert ! tee name=t "
          "t. ! queue leaky=downstream max-size-buffers=2 ! valve name=gate ! videoconvert ! gtk4paintablesink name=preview sync=false ")
# video apps (Firefox, Meet) refuse a camera whose format has no fixed frame rate; the decoder says 0/1
PIPEWIRE = "t. ! queue leaky=downstream max-size-buffers=2 ! videorate ! video/x-raw,format=I420,framerate=30/1 ! pipewiresink sync=false name=camera mode=provide client-name=PhoneDesk"
# a v4l2loopback device every app sees as a plain webcam, made with card_label="PhoneDesk camera"
LOOPBACK = "t. ! queue leaky=downstream max-size-buffers=2 ! videorate ! videoconvert ! video/x-raw,format=YUY2,framerate=30/1 ! v4l2sink device={device} sync=false"


def loopback_device(sysfs=Path("/sys/class/video4linux")):
    """/dev/videoN of a v4l2loopback device labelled PhoneDesk camera, or None."""
    for entry in sorted(sysfs.glob("video*")):
        try:
            if (entry / "name").read_text().strip() == LABEL:
                return f"/dev/{entry.name}"
        except OSError:
            continue
    return None
PROPS = 'props, media.class=(string)Video/Source, media.role=(string)Camera, node.description=(string)"PhoneDesk camera"'
FACES = ("back", "front")


class CameraWindow(Adw.Window):
    def __init__(self, companion, facing, on_facing, on_closed, preview=True, on_preview=lambda _on: None):
        super().__init__(title="Phone camera", default_width=560, default_height=440)
        self.companion, self.on_facing, self.on_closed = companion, on_facing, on_closed
        self.facing, self.switching = facing, None
        self.live = False  # the phone is sending camera video
        Gst.init(None)
        device = loopback_device()
        # one camera only: with the loopback device present, PipeWire already lists it, so no second node
        self.pipeline = Gst.parse_launch(DECODE + (LOOPBACK.format(device=device) if device else PIPEWIRE))
        self.src = self.pipeline.get_by_name("src")
        if not device:
            self.pipeline.get_by_name("camera").set_property("stream-properties", Gst.Structure.from_string(PROPS)[0])
        self.pipeline.get_by_name("gate").set_property("drop", not preview)

        self.picture = Gtk.Picture(paintable=self.pipeline.get_by_name("preview").get_property("paintable"),
                                   content_fit=Gtk.ContentFit.CONTAIN, can_shrink=True, hexpand=True, vexpand=True)
        self.picture.update_property([Gtk.AccessibleProperty.LABEL], ["Phone camera preview"])
        self.waiting = Adw.StatusPage(icon_name="camera-web-symbolic", title="Starting the phone camera",
                                      description="Allow the camera on the phone if it asks.")
        self.waiting.add_css_class("compact")
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=200)
        self.stack.add_named(self.waiting, "waiting")
        self.stack.add_named(self.picture, "preview")
        frame = Gtk.Box(margin_start=12, margin_end=12, margin_top=6)
        frame.add_css_class("camera-preview")
        frame.set_overflow(Gtk.Overflow.HIDDEN)
        frame.append(self.stack)

        self.lens = Adw.ToggleGroup()
        for name, text in zip(FACES, ("Back", "Front")):
            self.lens.add(Adw.Toggle(name=name, label=text))
        self.lens.set_active_name(facing)
        self.lens.connect("notify::active-name", lambda g, _p: self._switch(g.get_active_name()))
        # preview off: the webcam keeps running for video apps, the window stops decoding its copy
        self.hidden = Adw.StatusPage(icon_name="camera-hidden-symbolic", title="Preview off",
                                     description="Video apps still get the phone camera.")
        self.hidden.add_css_class("compact")
        self.stack.add_named(self.hidden, "hidden")
        self.show_preview = Gtk.Switch(active=preview, valign=Gtk.Align.CENTER, tooltip_text="Show the preview")
        self.show_preview.update_property([Gtk.AccessibleProperty.LABEL], ["Show the preview"])
        self.show_preview.connect("notify::active", lambda sw, _p: (on_preview(sw.get_active()), self._shown()))
        preview_label = label("dim", "Preview")
        preview_label.set_hexpand(False)
        hint = label("dim", "In your video app, pick “PhoneDesk camera”.")
        hint.set_hexpand(True)
        stop = Gtk.Button(label="Stop")
        stop.add_css_class("destructive-action")
        stop.connect("clicked", lambda _b: self.close())
        bottom = Gtk.Box(spacing=12, margin_start=12, margin_end=12, margin_top=10, margin_bottom=12)
        for w in (self.lens, hint, preview_label, self.show_preview, stop):
            bottom.append(w)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(frame)
        box.append(bottom)
        view = Adw.ToolbarView(content=box)
        view.add_top_bar(Adw.HeaderBar())
        self.set_content(view)
        self.connect("close-request", self._close)

    def open(self):
        self.pipeline.set_state(Gst.State.PLAYING)
        self.present()
        self._start()

    def ensure_running(self):
        """The camera button again: restart the camera if the phone stopped it."""
        self.present()
        if not self.live and not self.switching:
            self._start()

    def _shown(self):
        """Preview or its placeholder, while the camera runs."""
        on = self.show_preview.get_active()
        self.pipeline and self.pipeline.get_by_name("gate").set_property("drop", not on)
        if self.live:
            self.stack.set_visible_child_name("preview" if on else "hidden")
        return False

    def _start(self):
        self.stack.set_visible_child_name("waiting")
        try:
            self.companion.camera_start(self.facing)
        except EngineError as e:
            self.waiting.set_title("Phone not connected")
            self.waiting.set_description(str(e))

    def _switch(self, facing):
        if facing == self.facing or facing not in FACES:
            return
        self.facing = facing
        self.on_facing(facing)
        self.switching = facing  # restart once the phone has closed the other camera
        self.stack.set_visible_child_name("waiting")
        try:
            self.companion.camera_stop()
        except EngineError:
            self.switching = None

    # video thread
    def feed(self, item):
        if item is None:
            GLib.idle_add(self._ended)
        elif isinstance(item, dict):
            self.live = True
            GLib.idle_add(self._shown)
        else:
            for _pts, _flags, data in item:
                self.src.emit("push-buffer", Gst.Buffer.new_wrapped(data))

    def _ended(self):
        self.live = False
        if self.pipeline is None:
            return False
        if self.switching:
            self.switching = None
            self._start()
            return False
        self.waiting.set_title("The phone camera stopped")
        self.waiting.set_description("Close this window, or pick a camera to start it again.")
        self.stack.set_visible_child_name("waiting")
        return False

    def stopped(self, reason):
        """The phone said it stopped (or could not start) the camera."""
        if reason == "permission":
            self.waiting.set_title("Camera not allowed")
            self.waiting.set_description("Allow the camera for PhoneDesk on the phone, then pick a camera again.")
            self.stack.set_visible_child_name("waiting")

    def _close(self, _window):
        try:
            self.companion.camera_stop()
        except EngineError:
            pass
        self.pipeline.set_state(Gst.State.NULL)
        self.pipeline = None
        self.on_closed()
        return False
