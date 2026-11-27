import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402


def row(title, subtitle=""):
    # phone-supplied text must never be parsed as markup
    # use_markup must be off before any text is set, constructor arguments do not keep that order
    r = Adw.ActionRow(use_markup=False)
    r.set_title(title)
    r.set_subtitle(subtitle)
    r.set_title_lines(4)
    r.set_subtitle_lines(4)
    return r


def label(css, text=""):
    w = Gtk.Label(label=text, xalign=0, wrap=True)
    w.add_css_class(css)
    return w


def dated(r, text):
    """Put a right-aligned date at the top of a list row."""
    w = label("dim", text)
    w.set_valign(Gtk.Align.START)
    w.set_margin_top(10)
    r.add_suffix(w)
    return r


def button(icon, tooltip, on_click):
    b = Gtk.Button(icon_name=icon, tooltip_text=tooltip, valign=Gtk.Align.CENTER)
    b.update_property([Gtk.AccessibleProperty.LABEL], [tooltip])
    b.add_css_class("flat")
    b.connect("clicked", lambda _b: on_click())
    return b


def clear(listbox):
    listbox.remove_all()
