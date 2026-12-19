"""The phone's screen video: binary packets on the second connection, and mouse-to-phone mapping."""
import struct

from .frames import ProtocolError

MAX_PACKET = 4 * 1024 * 1024
HEADER = struct.Struct(">QB")  # presentation time in µs, flags
CONFIG, KEY = 1, 2


class VideoReader:
    def __init__(self):
        self.buffer = bytearray()

    def feed(self, data):
        """Returns [(pts_us, flags, h264 bytes)] for every complete packet."""
        self.buffer += data
        out = []
        while len(self.buffer) >= 4:
            size, = struct.unpack_from(">I", self.buffer)
            if size > MAX_PACKET or size < HEADER.size + 1:
                raise ProtocolError("bad video packet size")
            if len(self.buffer) < 4 + size:
                break
            pts, flags = HEADER.unpack_from(self.buffer, 4)
            out.append((pts, flags, bytes(self.buffer[4 + HEADER.size:4 + size])))
            del self.buffer[:4 + size]
        return out


def to_phone(x, y, area_w, area_h, phone_w, phone_h, clamp=False):
    """Where a point in the (letterboxed) picture area falls on the phone, as 0..1 fractions; None off-screen,
    or with clamp the nearest point on the screen's edge (a drag that leaves the picture keeps going)."""
    if area_w <= 0 or area_h <= 0 or phone_w <= 0 or phone_h <= 0:
        return None
    scale = min(area_w / phone_w, area_h / phone_h)
    shown_w, shown_h = phone_w * scale, phone_h * scale
    left, top = (area_w - shown_w) / 2, (area_h - shown_h) / 2
    fx, fy = (x - left) / shown_w, (y - top) / shown_h
    if clamp:
        fx, fy = min(max(fx, 0.0), 1.0), min(max(fy, 0.0), 1.0)
    elif not (0 <= fx <= 1 and 0 <= fy <= 1):
        return None
    return round(fx, 4), round(fy, 4)
