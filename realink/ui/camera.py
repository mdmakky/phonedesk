"""The phone's camera as a PC webcam: H.264 from the video connection into a PipeWire camera node,
which apps using the camera portal (GNOME Snapshot, Firefox, OBS, ...) list as "PhoneDesk camera"."""
import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gst  # noqa: E402

PIPELINE = ("appsrc name=src is-live=true do-timestamp=true format=time "
            "caps=video/x-h264,stream-format=byte-stream,alignment=au ! h264parse ! decodebin ! videoconvert ! "
            "video/x-raw,format=I420 ! pipewiresink name=sink mode=provide client-name=PhoneDesk")
PROPS = 'props, media.class=(string)Video/Source, media.role=(string)Camera, node.description=(string)"PhoneDesk camera"'


class PhoneCamera:
    def __init__(self):
        Gst.init(None)
        self.pipeline = Gst.parse_launch(PIPELINE)
        self.src = self.pipeline.get_by_name("src")
        self.pipeline.get_by_name("sink").set_property("stream-properties", Gst.Structure.from_string(PROPS)[0])
        self.pipeline.set_state(Gst.State.PLAYING)

    def feed(self, packets):
        """Video thread: H.264 access units from the phone."""
        for _pts, _flags, data in packets:
            self.src.emit("push-buffer", Gst.Buffer.new_wrapped(data))

    def stop(self):
        self.pipeline.set_state(Gst.State.NULL)
