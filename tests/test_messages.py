import unittest

from realink.engine.bus import EngineError
from realink.engine.devices import device_path
from realink.engine.messages import IFACE, Message, Messages, parse
from realink.engine.phonebook import Entry, name_lookup
from tests.fakebus import FakeBus

PATH = device_path("c")


def raw(thread, uid, date, body="hi", kind=1, read=1, numbers=("+8801700000001",)):
    return (1, body, [(n,) for n in numbers], date, kind, read, thread, uid, -1, [])


class MessagesTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse(raw(5, 9, 100, kind=2, read=0, numbers=("1", "2"))),
                         Message(5, 9, "hi", ("1", "2"), 100, False, False))

    def test_conversations_newest_first(self):
        bus = FakeBus()
        bus.returns[(PATH, "activeConversations")] = [raw(1, 1, 10), raw(2, 2, 30), raw(3, 3, 20)]
        self.assertEqual([m.thread for m in Messages(bus, "c").conversations()], [2, 3, 1])

    def test_live_signal_delivers_a_message(self):
        bus, seen = FakeBus(), []
        Messages(bus, "c").on_message(seen.append)
        bus.emit(PATH, IFACE, "conversationUpdated", raw(1, 1, 10))
        bus.emit(PATH, IFACE, "conversationCreated", raw(2, 2, 20))
        self.assertEqual([m.thread for m in seen], [1, 2])

    def test_blank_text_is_not_sent(self):
        bus = FakeBus()
        self.assertFalse(Messages(bus, "c").reply(1, "  \n"))
        self.assertFalse(Messages(bus, "c").send("123", ""))
        self.assertEqual(bus.calls, [])

    def test_reply_and_new_message_arguments(self):
        bus = FakeBus()
        Messages(bus, "c").reply(7, "ok")
        Messages(bus, "c").send("+880 17-00", "ok")
        self.assertEqual(bus.calls[0], (PATH, "replyToConversation", (7, "ok", [])))
        path, method, (addresses, text, files) = bus.calls[1]
        self.assertEqual((method, [a.unpack() for a in addresses], text, files),
                         ("sendWithoutConversation", [("+8801700",)], "ok", []))

    def test_new_message_rejects_junk_number(self):
        bus = FakeBus()
        with self.assertRaises(EngineError):
            Messages(bus, "c").send("bob", "hi")
        self.assertEqual(bus.calls, [])


class NameLookupTest(unittest.TestCase):
    def test_matches_with_and_without_country_code(self):
        name = name_lookup([Entry("Ma", ("01700-000001",), "", None), Entry("Desk", ("123",), "", None)])
        self.assertEqual(name("+8801700000001"), "Ma")
        self.assertEqual(name("123"), "Desk")
        self.assertEqual(name("9123"), "9123")
        self.assertEqual(name("bKash"), "bKash")


class AttachmentSendTest(unittest.TestCase):
    def test_reply_with_picture_only(self):
        bus = FakeBus()
        self.assertTrue(Messages(bus, "c").reply(7, "", ["/tmp/a b.jpg"]))
        _, method, (thread, text, files) = bus.calls[0]
        self.assertEqual((method, thread, text, [f.unpack() for f in files]),
                         ("replyToConversation", 7, "", ["file:///tmp/a%20b.jpg"]))
