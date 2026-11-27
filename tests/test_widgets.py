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
