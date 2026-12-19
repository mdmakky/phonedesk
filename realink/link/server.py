"""TLS server the phone connects to. One thread per connection; events go to on_event."""
import logging
import struct
import socket
import ssl
import threading

from .frames import FrameReader, ProtocolError, encode
from .video import VideoReader

IDLE_TIMEOUT = 90
log = logging.getLogger("realink.link")


def _hang_up(conn):
    """close() from another thread does not wake a blocked recv; shutdown does."""
    try:
        conn.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


class LinkServer:
    def __init__(self, identity, pairing, on_event, port=47820, host="0.0.0.0", on_video=None):
        """on_video(phone_id, x) runs on the video thread: x is {width, height, kind} first (kind: screen or camera),
        then lists of (pts_us, flags, h264) packets, then None when the video link ends."""
        self.identity, self.pairing, self.on_event = identity, pairing, on_event
        self.on_video = on_video or (lambda _phone, _x: None)
        self.host, self.port = host, port
        self.links, self.lock, self.listener = {}, threading.Lock(), None
        self.send_lock = threading.Lock()  # file chunks and messages from several threads must not interleave

    def start(self):
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.minimum_version = ssl.TLSVersion.TLSv1_2
        self.context.load_cert_chain(self.identity.cert, self.identity.key)
        self.listener = socket.create_server((self.host, self.port), reuse_port=False)
        self.port = self.listener.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def stop(self):
        if self.listener:
            self.listener.close()
        with self.lock:
            for conn in list(self.links.values()):
                _hang_up(conn)

    def disconnect(self, phone_id):
        """Hang up a phone's link, for example after it was removed."""
        with self.lock:
            conn = self.links.get(phone_id)
        if conn is not None:
            _hang_up(conn)

    def connected(self):
        with self.lock:
            return set(self.links)

    def send(self, phone_id, message):
        with self.lock:
            conn = self.links.get(phone_id)
        if conn is None:
            return False
        try:
            frame = encode(message)
            with self.send_lock:
                conn.sendall(frame)
            return True
        except OSError:
            return False

    def _accept(self):
        while True:
            try:
                raw, _ = self.listener.accept()
            except OSError:
                return  # listener closed
            threading.Thread(target=self._serve, args=(raw,), daemon=True).start()

    def _serve(self, raw):
        raw.settimeout(IDLE_TIMEOUT)
        raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)  # taps and keys go at once
        phone = None
        try:
            conn = self.context.wrap_socket(raw, server_side=True)
        except (OSError, ssl.SSLError):
            raw.close()
            return
        reader = FrameReader()
        try:
            while True:
                data = conn.recv(65536)
                if not data:
                    break
                for message in reader.feed(data):
                    if phone is None:
                        phone = self._first(conn, message)
                        if phone is None:
                            return
                        if phone.get("video"):
                            self._video(conn, phone, bytes(reader.buffer))
                            return
                    elif message["type"] == "ping":
                        conn.sendall(encode({"type": "pong"}))
                    elif message["type"] != "pong":
                        # types only: notification text and tokens never reach the log
                        log.info("%s from %s (%d bytes)", message["type"], phone["name"], len(data))
                        self.on_event("message", {**message, "phone": phone["id"]})
        except (OSError, ssl.SSLError, ProtocolError):
            pass
        finally:
            if phone is not None and not phone.get("video"):
                with self.lock:
                    current = self.links.get(phone["id"]) is conn
                    if current:
                        del self.links[phone["id"]]
                if current:  # a replaced link closing is not the phone going away
                    self.on_event("offline", {k: v for k, v in phone.items() if k != "online"})
            conn.close()

    def _first(self, conn, message):
        """Pairing or hello. Returns the phone for a live link, None to close."""
        kind = message["type"]
        if kind == "pair.request":
            info = {k: message.get(k) for k in ("id", "name", "model")}
            token = self.pairing.accept(message.get("code"), info)
            if token:
                conn.sendall(encode({"type": "pair.accepted", "token": token}))
                self.on_event("paired", {k: info[k] for k in ("id", "name", "model")})
            else:
                conn.sendall(encode({"type": "pair.denied", "reason": "wrong or expired code"}))
                self.on_event("pair.failed", {})
            return None
        if kind == "hello":
            phone = self.pairing.verify(message.get("token"))
            if phone is None or phone["id"] != message.get("id"):
                conn.sendall(encode({"type": "hello.denied", "reason": "unknown phone"}))
                return None
            conn.sendall(encode({"type": "hello.ok"}))
            with self.lock:
                old = self.links.get(phone["id"])
                self.links[phone["id"]] = conn
            if old is not None:
                _hang_up(old)  # a reconnect replaces the stale link
            log.info("%s online", phone["name"])
            self.on_event("online", phone)
            return {**phone, "online": True}
        if kind == "video.hello":
            phone = self.pairing.verify(message.get("token"))
            size = message.get("width"), message.get("height")
            if phone is None or phone["id"] != message.get("id") or not all(isinstance(n, int) for n in size):
                conn.sendall(encode({"type": "video.denied", "reason": "unknown phone"}))
                return None
            conn.sendall(encode({"type": "video.ok"}))
            kind = "camera" if message.get("kind") == "camera" else "screen"
            self.on_video(phone["id"], {"width": size[0], "height": size[1], "kind": kind})
            return {**phone, "video": True}
        return None

    def _video(self, conn, phone, leftover):
        """After video.ok the connection carries only binary packets, until it closes.
        The phone repeats the last frame on a still screen, so the idle timeout still holds."""
        reader, received = VideoReader(), 0
        log.info("screen video from %s", phone["name"])
        try:
            data = leftover
            while True:
                if data:
                    packets = reader.feed(data)
                    if packets:
                        self.on_video(phone["id"], packets)
                        # frames received so far: the phone keeps at most two unacknowledged, so a
                        # stalled Wi-Fi costs frames, not seconds of delay
                        received += len(packets)
                        conn.sendall(struct.pack(">I", received & 0xFFFFFFFF))
                data = conn.recv(262144)
                if not data:
                    break
        except (OSError, ssl.SSLError, ProtocolError):
            pass
        finally:
            log.info("screen video from %s ended", phone["name"])
            self.on_video(phone["id"], None)
