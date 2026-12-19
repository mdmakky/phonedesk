import unittest

from realink.engine.phone import Companion


class FakeServer:
    def __init__(self):
        self.sent = []
        self.up = set()

    def send(self, phone_id, message):
        self.sent.append((phone_id, message))
        return phone_id in self.up

    def connected(self):
        return set(self.up)


class CompanionTest(unittest.TestCase):
    def setUp(self):
        self.server, self.changes = FakeServer(), []
        self.c = Companion(self.server)
        self.c.on_change(lambda: self.changes.append(1))

    def test_online_battery_ring_offline(self):
        self.assertIsNone(self.c.active())
        self.server.up.add("p1")
        self.c.handle("online", {"id": "p1", "name": "S20", "model": "SM"})
        self.assertEqual(self.c.active()["name"], "S20")
        self.assertIsNone(self.c.battery())
        self.c.handle("message", {"phone": "p1", "type": "battery", "level": 77, "charging": False})
        self.assertEqual(self.c.battery(), (77, False))
        self.c.ring()
        self.assertEqual(self.server.sent[-1], ("p1", {"type": "ring"}))
        self.server.up.discard("p1")
        self.c.handle("offline", {"id": "p1"})
        self.assertIsNone(self.c.active())
        self.assertGreaterEqual(len(self.changes), 3)

    def test_bad_battery_values_ignored(self):
        self.c.handle("online", {"id": "p1", "name": "S20", "model": ""})
        for bad in ({"level": 140, "charging": True}, {"level": "x", "charging": True}, {"level": 5}):
            self.c.handle("message", {"phone": "p1", "type": "battery", **bad})
        self.assertIsNone(self.c.battery())

    def test_ring_without_phone_raises(self):
        from realink.engine.bus import EngineError
        with self.assertRaises(EngineError):
            self.c.ring()


import base64
import tempfile
from pathlib import Path

from realink.engine.phone import CompanionNotifications

PNG = base64.b64encode(bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d4944415478da63f8ffff3f0005fe02fea7d6a4b20000000049454e44ae426082")).decode()


def note(i, **extra):
    return {"id": i, "app": "Chat", "title": "Ayesha", "text": "hi", "icon": "", "dismissable": True,
            "replyable": True, **extra}


class NotificationsTest(unittest.TestCase):
    def setUp(self):
        self.server = FakeServer()
        self.server.up.add("p1")
        self.c = Companion(self.server)
        self.c.handle("online", {"id": "p1", "name": "S20", "model": ""})
        self.dir = tempfile.TemporaryDirectory()
        self.n = CompanionNotifications(self.c, Path(self.dir.name))

    def tearDown(self):
        self.dir.cleanup()

    def send(self, kind, **fields):
        self.c.handle("message", {"phone": "p1", "type": kind, **fields})

    def test_snapshot_post_update_remove(self):
        self.send("notifications.all", items=[note("a"), note("b", title="<b>x & y</b>")])
        self.assertEqual([x.id for x in self.n.list()], ["b", "a"])  # newest first
        self.assertEqual(self.n.list()[0].title, "<b>x & y</b>")
        self.send("notification.posted", **note("a", text="updated"))
        self.assertEqual([(x.id, x.text) for x in self.n.list()], [("a", "updated"), ("b", "hi")])
        self.send("notification.removed", id="b")
        self.assertEqual([x.id for x in self.n.list()], ["a"])
        self.assertTrue(self.n.list()[0].reply_id)

    def test_bad_items_are_skipped_and_icons_cached(self):
        self.send("notifications.all", items=[{"id": 3}, note("ok", icon=PNG), note("bad", icon="!!notbase64"),
                                              note("big", text="x" * 9000), "junk"])
        got = {x.id: x for x in self.n.list()}
        self.assertEqual(sorted(got), ["bad", "big", "ok"])
        self.assertTrue(Path(got["ok"].icon_path).is_file())
        self.assertEqual(got["bad"].icon_path, "")
        self.assertEqual(len(got["big"].text), 4000)

    def test_actions_go_to_the_phone(self):
        self.send("notifications.all", items=[note("a"), note("b", dismissable=False)])
        self.n.reply("a", "on my way")
        self.n.reply("a", "   ")
        self.n.dismiss("a")
        self.n.clear()
        self.assertEqual(self.server.sent, [
            ("p1", {"type": "notification.reply", "id": "a", "text": "on my way"}),
            ("p1", {"type": "notification.dismiss", "id": "a"})])  # clear skips what is already gone

    def test_access_flag_and_offline_clears(self):
        self.assertIsNone(self.c.notification_access())
        self.send("notifications.access", granted=False)
        self.assertFalse(self.c.notification_access())
        self.send("notifications.all", items=[note("a")])
        self.c.handle("offline", {"id": "p1"})
        self.assertEqual(self.n.list(), [])

    def test_dismiss_hides_at_once(self):
        self.send("notifications.all", items=[note("a"), note("b")])
        self.n.dismiss("a")
        self.assertEqual([x.id for x in self.n.list()], ["b"])
        self.n.clear()
        self.assertEqual(self.n.list(), [])


import threading

from realink.engine.messages import Message
from realink.engine.phone import CompanionMessages


def sms(thread, uid, date, body="hi", incoming=True, read=True, numbers=("+8801700000001",)):
    return {"thread": thread, "uid": uid, "body": body, "numbers": list(numbers), "date": date,
            "incoming": incoming, "read": read}


class SmsTest(unittest.TestCase):
    def setUp(self):
        self.server = FakeServer()
        self.server.up.add("p1")
        self.c = Companion(self.server)
        self.c.handle("online", {"id": "p1", "name": "S20", "model": ""})
        self.m = CompanionMessages(self.c)
        self.seen = []
        self.m.on_message(self.seen.append)

    def send(self, kind, **fields):
        self.c.handle("message", {"phone": "p1", "type": kind, **fields})

    def test_requests_go_to_the_phone(self):
        self.m.request_all()
        self.m.request_thread(7, 50)
        self.m.request_thread(7, 9999)
        self.assertEqual([m for _, m in self.server.sent], [
            {"type": "sms.conversations.request"},
            {"type": "sms.thread.request", "thread": 7, "count": 50},
            {"type": "sms.thread.request", "thread": 7, "count": 200}])

    def test_conversations_thread_and_live_messages_reach_the_page(self):
        self.send("sms.conversations", items=[sms(1, 10, 100), sms(2, 20, 300), {"thread": "x"}])
        self.assertEqual([m.thread for m in self.m.conversations()], [2, 1])
        self.send("sms.thread", thread=1, items=[sms(1, 9, 50, incoming=False), sms(1, 10, 100)])
        self.send("sms.changed", items=[sms(1, 11, 400, body="new", read=False)])
        self.assertEqual([(m.uid, m.incoming) for m in self.seen], [(10, True), (20, True), (9, False),
                                                                    (10, True), (11, True)])
        self.assertIsInstance(self.seen[0], Message)
        self.assertEqual(self.m.conversations()[0].body, "new")

    def test_send_and_reply_validate(self):
        from realink.engine.bus import EngineError
        self.send("sms.conversations", items=[sms(1, 10, 100, numbers=("111", "222"))])
        self.assertTrue(self.m.reply(1, "hello"))
        self.assertTrue(self.m.send("+880 17-00", "yo"))
        self.assertFalse(self.m.reply(1, "  "))
        with self.assertRaises(EngineError):
            self.m.send("bob", "hi")
        with self.assertRaises(EngineError):
            self.m.reply(1, "pic", ["/tmp/a.png"])  # pictures are not in this stage
        self.assertEqual([m for _, m in self.server.sent], [
            {"type": "sms.send", "numbers": ["111", "222"], "text": "hello"},
            {"type": "sms.send", "numbers": ["+8801700"], "text": "yo"}])


class PhonebookTest(unittest.TestCase):
    def test_waits_for_the_phone_answer(self):
        server = FakeServer()
        server.up.add("p1")
        c = Companion(server)
        c.handle("online", {"id": "p1", "name": "S20", "model": ""})
        answer = {"phone": "p1", "type": "phonebook",
                  "contacts": [{"name": "Ma", "numbers": ["017"]}, {"name": 5}],
                  "calls": [{"name": "", "number": "017", "kind": "Missed", "date": 1795800000000},
                            {"number": 3}]}
        threading.Timer(0.1, lambda: c.handle("message", answer)).start()
        contacts, history = c.phonebook(timeout=3)
        self.assertEqual([(e.name, e.numbers) for e in contacts], [("Ma", ("017",))])
        self.assertEqual([(e.numbers, e.kind) for e in history], [(("017",), "Missed")])
        self.assertEqual(server.sent[-1], ("p1", {"type": "phonebook.request"}))

    def test_times_out(self):
        from realink.engine.bus import EngineError
        server = FakeServer()
        server.up.add("p1")
        c = Companion(server)
        c.handle("online", {"id": "p1", "name": "S20", "model": ""})
        with self.assertRaises(EngineError):
            c.phonebook(timeout=0.2)


from realink.engine.phone import CompanionPhotos


class PhotosTest(unittest.TestCase):
    def setUp(self):
        self.server = FakeServer()
        self.server.up.add("p1")
        self.c = Companion(self.server)
        self.c.handle("online", {"id": "p1", "name": "S20", "model": ""})
        self.dir = tempfile.TemporaryDirectory()
        self.p = CompanionPhotos(self.c, Path(self.dir.name))

    def tearDown(self):
        self.dir.cleanup()

    def test_list_and_thumbnail_round_trip(self):
        self.c.handle("message", {"phone": "p1", "type": "photos", "items": [
            {"id": 5, "name": "a.jpg", "date": 2, "size": 10, "mime": "image/jpeg"}, {"id": "x"}]})
        self.assertEqual([x["id"] for x in self.p.items()], [5])
        jpg = base64.b64encode(b"\xff\xd8thumb").decode()
        threading.Timer(0.1, lambda: self.c.handle("message", {"phone": "p1", "type": "photo.thumb", "id": 9, "data": "x"})).start()
        threading.Timer(0.15, lambda: self.c.handle("message", {"phone": "p1", "type": "photo.thumb", "id": 5, "data": jpg})).start()
        path = self.p.thumbnail(5, timeout=3)
        self.assertEqual(Path(path).read_bytes(), b"\xff\xd8thumb")
        self.assertEqual(self.p.thumbnail(5, timeout=0.1), path)  # cached, no second request
        self.assertEqual(sum(m["type"] == "photo.thumb.request" for _, m in self.server.sent), 1)

    def test_phone_error_and_timeout(self):
        from realink.engine.bus import EngineError
        threading.Timer(0.1, lambda: self.c.handle("message", {"phone": "p1", "type": "photo.full", "id": 5,
                                                              "error": "too large"})).start()
        with self.assertRaisesRegex(EngineError, "too large"):
            self.p.full(5, timeout=3)
        with self.assertRaises(EngineError):
            self.p.full(6, timeout=0.1)


class FilesAndClipboardTest(unittest.TestCase):
    def test_send_files_and_clipboard(self):
        from realink.engine.phone import send_clipboard, send_files
        server = FakeServer()
        server.up.add("p1")
        c = Companion(server)
        c.handle("online", {"id": "p1", "name": "S20", "model": ""})
        with tempfile.TemporaryDirectory() as d:
            f = Path(d, "a b.txt")
            f.write_bytes(b"hello")
            send_files(c, [str(f)])
            send_clipboard(c, "hi")
        kinds = [m["type"] for _, m in server.sent]
        self.assertEqual(kinds, ["file.begin", "file.chunk", "file.end", "clipboard"])
        self.assertEqual(server.sent[0][1]["name"], "a b.txt")
        self.assertEqual(server.sent[0][1]["size"], 5)

    def test_big_files_are_streamed_not_loaded_whole(self):
        from unittest import mock
        from realink.engine.phone import send_files
        from realink.link.transfer import CHUNK
        server = FakeServer()
        server.up.add("p1")
        c = Companion(server)
        c.handle("online", {"id": "p1", "name": "S20", "model": ""})
        data = b"a" * CHUNK + b"tail"
        with tempfile.TemporaryDirectory() as d:
            f = Path(d, "video.mp4")
            f.write_bytes(data)
            with mock.patch.object(Path, "read_bytes", side_effect=AssertionError("loaded whole")):
                send_files(c, [f])
        sent = [m for _, m in server.sent]
        self.assertEqual([m["type"] for m in sent], ["file.begin", "file.chunk", "file.chunk", "file.end"])
        self.assertEqual(sent[0]["size"], len(data))
        self.assertEqual(b"".join(base64.b64decode(m["data"]) for m in sent[1:3]), data)

    def test_incoming_file_and_clipboard_reach_callbacks(self):
        server = FakeServer()
        c = Companion(server)
        c.handle("online", {"id": "p1", "name": "S20", "model": ""})
        with tempfile.TemporaryDirectory() as d:
            c.downloads = Path(d)
            got = []
            c.on_file(got.append)
            c.on_clipboard(got.append)
            msg = lambda kind, **f: c.handle("message", {"phone": "p1", "type": kind, **f})
            msg("file.begin", id="t", name="pic.jpg", size=3)
            msg("file.chunk", id="t", data=base64.b64encode(b"abc").decode())
            msg("file.end", id="t")
            msg("clipboard", text="copied")
            msg("clipboard", text=5)
            self.assertEqual([getattr(x, "name", x) for x in got], ["pic.jpg", "copied"])


class StatusTest(unittest.TestCase):
    def setUp(self):
        self.server = FakeServer()
        self.server.up.add("p1")
        self.c = Companion(self.server)
        self.c.handle("online", {"id": "p1", "name": "S20", "model": ""})

    def status(self, **fields):
        self.c.handle("message", {"phone": "p1", "type": "status", **fields})

    def test_values_and_unknowns(self):
        self.assertEqual((self.c.dnd(), self.c.ringer(), self.c.signal(), self.c.media()), (None, None, None, None))
        self.status(dnd=True, ringer=1, signal={"bars": 3, "type": "LTE"},
                    media={"title": "Song", "artist": "Band", "playing": True})
        self.assertEqual((self.c.dnd(), self.c.ringer()), (True, 1))
        self.assertEqual(self.c.signal(), (3, "LTE"))
        self.assertEqual(self.c.media(), ("Song", "Band", True))
        self.status(dnd="yes", ringer=9, signal={"bars": 7, "type": 1}, media=None)
        self.assertEqual((self.c.dnd(), self.c.ringer(), self.c.signal(), self.c.media()), (None, None, None, None))

    def test_commands(self):
        self.c.set_dnd(True)
        self.c.set_ringer(0)
        self.c.media_action("Next")
        with self.assertRaises(ValueError):
            self.c.set_ringer(5)
        with self.assertRaises(ValueError):
            self.c.media_action("Quit")
        self.assertEqual([m for _, m in self.server.sent], [
            {"type": "dnd.set", "on": True}, {"type": "ringer.set", "mode": 0},
            {"type": "media.action", "action": "Next"}])


class MirrorTest(unittest.TestCase):
    def setUp(self):
        self.server = FakeServer()
        self.server.up.add("p1")
        self.c = Companion(self.server)
        self.c.handle("online", {"id": "p1", "name": "S20", "model": ""})

    def sent(self):
        return [m for _, m in self.server.sent]

    def test_start_stop_and_input(self):
        self.c.mirror_start()
        self.c.tap(0.5, 1.2)
        self.c.long_press(0.1, 0.2)
        self.c.swipe(0.5, 0.8, 0.5, 0.2, 250)
        self.c.key("back")
        self.c.type_text("hi")
        self.c.mirror_stop()
        self.assertEqual(self.sent(), [
            {"type": "mirror.start", "max": 1280, "fps": 30},
            {"type": "input.tap", "x": 0.5, "y": 1.0},
            {"type": "input.long", "x": 0.1, "y": 0.2},
            {"type": "input.swipe", "x1": 0.5, "y1": 0.8, "x2": 0.5, "y2": 0.2, "ms": 250},
            {"type": "input.key", "key": "back"},
            {"type": "input.text", "text": "hi"},
            {"type": "mirror.stop"}])
        with self.assertRaises(ValueError):
            self.c.key("power")
        self.c.key("notifications")
        self.c.key("quick_settings")
        self.assertEqual([m["key"] for _, m in self.server.sent[-2:]], ["notifications", "quick_settings"])

    def test_phone_reports_mirroring_ended(self):
        reasons = []
        self.c.on_mirror_stopped(reasons.append)
        self.c.handle("message", {"phone": "p1", "type": "mirror.stopped", "reason": "declined"})
        self.c.handle("message", {"phone": "p1", "type": "mirror.stopped"})
        self.assertEqual(reasons, ["declined", ""])

    def test_apps_list_skips_bad_items_and_opens(self):
        import base64
        import threading
        png = b"\x89PNG\r\n\x1a\n" + b"x" * 8
        reply = {"phone": "p1", "type": "apps", "items": [
            {"package": "org.a", "name": "A", "icon": base64.b64encode(png).decode()},
            {"package": "org.b", "name": "B", "icon": "not base64!"},
            {"name": "no package"}], "recent": ["org.b", 5, "gone.app", "org.a"]}
        threading.Timer(0.05, self.c.handle, ("message", reply)).start()
        apps, recent = self.c.apps(timeout=2)
        self.assertEqual(apps, [("org.a", "A", png), ("org.b", "B", None)])
        self.assertEqual(recent, ["org.b", "org.a"])  # only listed apps, in the phone's order
        self.c.open_app("org.a")
        self.assertEqual(self.sent()[-1], {"type": "app.open", "package": "org.a"})


class NoteAlertTest(unittest.TestCase):
    def test_new_notes_alert_once_and_removals_follow(self):
        server = FakeServer()
        server.up.add("p1")
        c = Companion(server)
        seen = []
        c.on_note(lambda kind, note: seen.append((kind, note["id"])))
        c.handle("online", {"id": "p1", "name": "S20", "model": ""})
        c.handle("message", {"phone": "p1", "type": "notifications.all", "items": [{"id": "old", "app": "A"}]})
        post = {"phone": "p1", "type": "notification.posted", "id": "n1", "app": "Chat", "title": "Ayesha", "text": "hi"}
        c.handle("message", post)
        c.handle("message", {**post, "text": "hi again"})  # an update of the same note
        c.handle("message", {"phone": "p1", "type": "notification.removed", "id": "n1"})
        c.handle("message", {"phone": "p1", "type": "notification.removed", "id": "never-shown"})
        self.assertEqual(seen, [("posted", "n1"), ("removed", "n1")])


class ScreenshotTest(unittest.TestCase):
    def test_new_screenshot_reaches_callback_and_junk_is_ignored(self):
        server = FakeServer()
        server.up.add("p1")
        c = Companion(server)
        shots = []
        c.on_screenshot(shots.append)
        c.handle("online", {"id": "p1", "name": "S20", "model": ""})
        c.handle("message", {"phone": "p1", "type": "photo.new", "id": 7, "name": "Screenshot_1.jpg", "date": 5})
        c.handle("message", {"phone": "p1", "type": "photo.new", "id": "7", "name": "x"})
        c.handle("message", {"phone": "p1", "type": "photo.new", "id": True, "name": "x"})
        self.assertEqual(shots, [{"id": 7, "name": "Screenshot_1.jpg"}])


class PlayerTest(unittest.TestCase):
    def setUp(self):
        self.server = FakeServer()
        self.server.up.add("p1")
        self.dir = tempfile.TemporaryDirectory()
        self.c = Companion(self.server)
        self.c.art_cache = Path(self.dir.name)
        self.c.handle("online", {"id": "p1", "name": "S20", "model": ""})

    def tearDown(self):
        self.dir.cleanup()

    def send(self, kind, **fields):
        self.c.handle("message", {"phone": "p1", "type": kind, **fields})

    def test_player_values_art_and_commands(self):
        self.assertIsNone(self.c.player())
        self.send("status", media={"title": "Song", "artist": "Band", "playing": True, "app": "Music",
                                   "position": 61000, "duration": 200000},
                  volume={"level": 7, "max": 15})
        self.assertEqual(self.c.player(), {"title": "Song", "artist": "Band", "playing": True, "app": "Music",
                                           "position": 61000, "duration": 200000})
        self.assertEqual(self.c.volume(), (7, 15))
        self.send("status", media={"title": "Song", "playing": False, "position": "x", "duration": -5},
                  volume={"level": 20, "max": 15})
        self.assertEqual(self.c.player()["position"], None)
        self.assertEqual(self.c.player()["duration"], None)
        self.assertIsNone(self.c.volume())

        import base64
        jpeg = b"\xff\xd8\xff\xe0" + b"x" * 20
        self.send("media.art", data=base64.b64encode(jpeg).decode())
        self.assertEqual(Path(self.c.art()).read_bytes(), jpeg)
        self.send("media.art", data="")
        self.assertIsNone(self.c.art())
        self.send("media.art", data=base64.b64encode(b"not an image").decode())
        self.assertIsNone(self.c.art())

        self.c.seek(90500.7)
        self.c.set_volume(4)
        with self.assertRaises(ValueError):
            self.c.set_volume(-1)
        self.assertEqual([m for _, m in self.server.sent][-2:],
                         [{"type": "media.seek", "ms": 90500}, {"type": "volume.set", "level": 4}])


class LinkAndWallpaperTest(unittest.TestCase):
    def test_web_links_only_and_wallpaper_colours(self):
        server = FakeServer()
        server.up.add("p1")
        c = Companion(server)
        links = []
        c.on_url(links.append)
        c.handle("online", {"id": "p1", "name": "S20", "model": ""})
        for url in ("https://example.org/a?b=1", "file:///etc/passwd", "javascript:alert(1)", 5,
                    "https://" + "x" * 3000):
            c.handle("message", {"phone": "p1", "type": "url.open", "url": url})
        self.assertEqual(links, ["https://example.org/a?b=1"])
        self.assertEqual(c.wallpaper(), [])
        c.handle("message", {"phone": "p1", "type": "wallpaper", "colors": ["#1a2b3c", "red", "#ABCDEF", "#000000", "#111111"]})
        self.assertEqual(c.wallpaper(), ["#1a2b3c", "#ABCDEF", "#000000"])


class TwoPhonesTest(unittest.TestCase):
    def test_preferred_phone_wins_while_connected(self):
        server = FakeServer()
        server.up.update({"p1", "p2"})
        c = Companion(server)
        c.handle("online", {"id": "p1", "name": "S20", "model": ""})
        c.handle("online", {"id": "p2", "name": "Pixel", "model": ""})
        self.assertEqual(c.active()["id"], "p1")
        c.preferred = "p2"
        self.assertEqual(c.active()["id"], "p2")
        c.ring()
        self.assertEqual(server.sent[-1][0], "p2")
        c.handle("offline", {"id": "p2"})
        self.assertEqual(c.active()["id"], "p1")


class PhoneFilesTest(unittest.TestCase):
    def setUp(self):
        self.server = FakeServer()
        self.server.up.add("p1")
        self.c = Companion(self.server)
        self.c.handle("online", {"id": "p1", "name": "S20", "model": ""})
        self.dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.dir.cleanup()

    def reply_later(self, *messages):
        import threading

        def go():
            for m in messages:
                self.c.handle("message", {"phone": "p1", **m})
        threading.Timer(0.05, go).start()

    def test_list_folder_and_errors(self):
        self.reply_later({"type": "files", "path": "DCIM", "items": [
            {"name": "Camera", "dir": True, "size": 0, "mtime": 5},
            {"name": "a.jpg", "dir": False, "size": 10, "mtime": 6},
            {"name": "../x", "dir": False, "size": 1, "mtime": 1}, {"bad": 1}]})
        items = self.c.files("DCIM", timeout=2)
        self.assertEqual([(i["name"], i["dir"]) for i in items], [("Camera", True), ("a.jpg", False)])
        self.reply_later({"type": "files", "path": "", "items": [], "error": "access"})
        from realink.engine.bus import EngineError
        with self.assertRaises(EngineError):
            self.c.files("", timeout=2)
        self.assertEqual(self.server.sent[0][1], {"type": "files.list", "path": "DCIM"})

    def test_fetch_a_file_into_a_folder(self):
        import base64
        sent = len(self.server.sent)

        def answer():
            request = self.server.sent[sent][1]
            self.c.handle("message", {"phone": "p1", "type": "file.begin", "id": "t1", "name": "a.txt", "size": 2,
                                      "for": request["id"]})
            self.c.handle("message", {"phone": "p1", "type": "file.chunk", "id": "t1",
                                      "data": base64.b64encode(b"hi").decode()})
            self.c.handle("message", {"phone": "p1", "type": "file.end", "id": "t1"})
        import threading
        threading.Timer(0.05, answer).start()
        path = self.c.fetch_file("Documents/a.txt", Path(self.dir.name), timeout=2)
        self.assertEqual(Path(path).read_bytes(), b"hi")
        self.assertEqual(self.server.sent[sent][1]["path"], "Documents/a.txt")

    def test_upload_goes_into_the_folder(self):
        from realink.engine.phone import send_files
        f = Path(self.dir.name, "n.txt")
        f.write_bytes(b"x")
        send_files(self.c, [f], folder="Download")
        self.assertEqual(self.server.sent[0][1]["dir"], "Download")


class CameraTest(unittest.TestCase):
    def test_start_stop_and_phone_ending_it(self):
        server = FakeServer()
        server.up.add("p1")
        c = Companion(server)
        ended = []
        c.on_camera_stopped(ended.append)
        c.handle("online", {"id": "p1", "name": "S20", "model": ""})
        c.camera_start("front")
        c.camera_stop()
        with self.assertRaises(ValueError):
            c.camera_start("side")
        self.assertEqual([m for _, m in server.sent], [
            {"type": "camera.start", "facing": "front", "max": 1280, "fps": 30}, {"type": "camera.stop"}])
        c.handle("message", {"phone": "p1", "type": "camera.stopped", "reason": "permission"})
        self.assertEqual(ended, ["permission"])


class TouchTest(unittest.TestCase):
    def test_live_touch_down_move_up(self):
        server = FakeServer()
        server.up.add("p1")
        c = Companion(server)
        c.handle("online", {"id": "p1", "name": "S20", "model": ""})
        c.touch("down", 0.5, 0.9)
        c.touch("move", 0.5, 1.4)
        c.touch("up", 0.5, 0.2)
        with self.assertRaises(ValueError):
            c.touch("hover", 0.1, 0.1)
        self.assertEqual([m for _, m in server.sent], [
            {"type": "input.touch", "phase": "down", "x": 0.5, "y": 0.9},
            {"type": "input.touch", "phase": "move", "x": 0.5, "y": 1.0},
            {"type": "input.touch", "phase": "up", "x": 0.5, "y": 0.2}])
