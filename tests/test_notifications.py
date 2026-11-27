import unittest

from realink.engine.devices import device_path
from realink.engine.notifications import NOTE, Notifications
from tests.fakebus import FakeBus

BASE = device_path("c", "notifications")


def fake_notes(notes):
    bus = FakeBus()
    bus.returns[(BASE, "activeNotifications")] = list(notes)
    for id, (app, title, text) in notes.items():
        for prop, value in (("appName", app), ("title", title), ("text", text),
                            ("iconPath", ""), ("dismissable", True), ("replyId", "r")):
            bus.props[(f"{BASE}/{id}", NOTE, prop)] = value
    return bus


class NotificationsTest(unittest.TestCase):
    def test_list_keeps_text_verbatim(self):
        bus = fake_notes({"1": ("Chat", "<b>a & b</b>", "x" * 5000)})
        [note] = Notifications(bus, "c").list()
        self.assertEqual(note.title, "<b>a & b</b>")
        self.assertEqual(len(note.text), 5000)

    def test_vanished_notification_is_skipped(self):
        bus = fake_notes({"1": ("Chat", "t", "x")})
        bus.returns[(BASE, "activeNotifications")] = ["1", "gone"]
        self.assertEqual([n.id for n in Notifications(bus, "c").list()], ["1"])

    def test_blank_reply_is_not_sent(self):
        bus = fake_notes({"1": ("Chat", "t", "x")})
        Notifications(bus, "c").reply("1", "   ")
        self.assertEqual([c for c in bus.calls if c[1] == "sendReply"], [])

    def test_reply_and_dismiss_target_the_note(self):
        bus = FakeBus()
        notes = Notifications(bus, "c")
        notes.reply("1", "ok")
        notes.dismiss("1")
        self.assertEqual(bus.calls, [(f"{BASE}/1", "sendReply", ("ok",)), (f"{BASE}/1", "dismiss", ())])

    def test_clear_dismisses_only_dismissable(self):
        bus = fake_notes({"1": ("a", "t", "x"), "2": ("b", "t", "x")})
        bus.props[(f"{BASE}/2", NOTE, "dismissable")] = False
        Notifications(bus, "c").clear()
        self.assertEqual([c[0] for c in bus.calls if c[1] == "dismiss"], [f"{BASE}/1"])
