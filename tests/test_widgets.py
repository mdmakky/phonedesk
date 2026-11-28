import unittest

import realink.ui  # noqa: F401  pins the GTK versions
from gi.repository import Gtk

HAS_DISPLAY = Gtk.init_check()


def label_texts(widget):
    texts, child = [], widget.get_first_child()
    while child:
        if isinstance(child, Gtk.Label):
            texts.append(child.get_text())
        texts += label_texts(child)
        child = child.get_next_sibling()
    return texts


@unittest.skipUnless(HAS_DISPLAY, "needs a display")
class RowTest(unittest.TestCase):
    def test_phone_text_with_markup_characters_is_shown_literally(self):
        from realink.ui.widgets import row
        shown = label_texts(row("<b>a & b</b>", "<#> code 1 & 2"))
        self.assertIn("<b>a & b</b>", shown)
        self.assertIn("<#> code 1 & 2", shown)


@unittest.skipUnless(HAS_DISPLAY, "needs a display")
class FixedColumnTest(unittest.TestCase):
    def test_side_columns_do_not_grow_with_the_window(self):
        from realink.ui.calls_page import CallsPage
        from realink.ui.messages_page import MessagesPage
        from realink.ui.side_panel import SidePanel
        none = lambda *_: None
        columns = {"side panel": SidePanel(none, none, none, none),
                   "message list": MessagesPage(none).get_first_child(),
                   "dial pad": CallsPage(None, none, none).get_last_child()}
        for name, widget in columns.items():
            with self.subTest(name):
                self.assertFalse(widget.compute_expand(Gtk.Orientation.HORIZONTAL))


@unittest.skipUnless(HAS_DISPLAY, "needs a display")
class RedrawTest(unittest.TestCase):
    def test_messages_seen_again_do_not_redraw(self):
        from realink.engine.messages import Message
        from realink.ui.messages_page import MessagesPage
        page = MessagesPage(lambda *_: None)
        page.pending = False
        first = Message(1, 10, "hi", ("1",), 100, True, True)
        page._add(first)
        self.assertTrue(page.pending)
        page.pending = False
        page._add(Message(1, 10, "hi", ("1",), 100, True, True))  # the phone sent the same list again
        self.assertFalse(page.pending)
        page._add(Message(1, 10, "hi", ("1",), 100, True, False))  # read state changed
        self.assertTrue(page.pending)

    def test_other_threads_do_not_redraw_the_open_chat(self):
        from realink.engine.messages import Message
        from realink.ui.messages_page import MessagesPage
        page = MessagesPage(lambda *_: None)
        page.current = 1
        page.thread_dirty = False
        page._add(Message(2, 20, "x", ("2",), 100, True, True))
        self.assertFalse(page.thread_dirty)
        page._add(Message(1, 11, "y", ("1",), 100, True, True))
        self.assertTrue(page.thread_dirty)


@unittest.skipUnless(HAS_DISPLAY, "needs a display")
class CallViewWidgetTest(unittest.TestCase):
    def test_showing_a_call_presses_nothing(self):
        from realink.engine.calls import Call
        from realink.ui.calls_page import CallsPage

        class Calls:
            def __init__(self): self.done = []
            def available(self): return True
            def list(self): return self.now
            def hold(self): self.done.append("hold")
            def answer(self, p): self.done.append("answer")
            def hangup(self, p): self.done.append("hangup")
            def address(self): return None
        calls = Calls()
        page = CallsPage(calls, lambda f, *a: f(*a), lambda: None)
        page.fetched = True
        for state in ("active", "held", "active", "incoming"):
            calls.now = [Call("/c1", "123", state)]
            page.refresh()
        self.assertEqual(calls.done, [])
        self.assertEqual(page.right_stack.get_visible_child_name(), "call")
        page.ctl_end.button.emit("clicked")
        self.assertEqual(calls.done, ["hangup"])
        calls.now = []
        page.refresh()
        self.assertEqual(page.right_stack.get_visible_child_name(), "idle")


@unittest.skipUnless(HAS_DISPLAY, "needs a display")
class PhotosStartTest(unittest.TestCase):
    def test_no_source_yet_means_no_load(self):
        from realink.ui.photos_page import PhotosPage
        page = PhotosPage(lambda *_: None)
        page.load_once()
        self.assertFalse(page.attempted)
        self.assertTrue(page.load.get_sensitive())
