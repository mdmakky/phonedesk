"""Messages between phone and PC: 4-byte big-endian length, then a UTF-8 JSON object."""
import json
import struct

MAX_FRAME = 16 * 1024 * 1024
VERSION = 1


class ProtocolError(Exception):
    pass


def _check(message):
    if not isinstance(message, dict) or not isinstance(message.get("type"), str):
        raise ProtocolError("a message is a JSON object with a string type")
    return message


def encode(message):
    payload = json.dumps({"v": VERSION, **_check(message)}, ensure_ascii=False).encode()
    if len(payload) > MAX_FRAME:
        raise ProtocolError("message too large")
    return struct.pack(">I", len(payload)) + payload


class FrameReader:
    def __init__(self):
        self.buffer = bytearray()

    def feed(self, data):
        self.buffer += data
        out = []
        while len(self.buffer) >= 4:
            size, = struct.unpack_from(">I", self.buffer)
            if size > MAX_FRAME:
                raise ProtocolError("frame too large")
            if len(self.buffer) < 4 + size:
                break
            payload = bytes(self.buffer[4:4 + size])
            del self.buffer[:4 + size]
            try:
                message = json.loads(payload.decode())
            except (UnicodeDecodeError, ValueError) as e:
                raise ProtocolError("frame is not JSON") from e
            out.append(_check(message))
        return out
