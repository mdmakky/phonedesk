from ..engine.bus import EngineError
from ..engine.calls import NO_PHONE
from .widgets import Gtk, button, row

KEYS = (("1", ""), ("2", "ABC"), ("3", "DEF"), ("4", "GHI"), ("5", "JKL"), ("6", "MNO"),
        ("7", "PQRS"), ("8", "TUV"), ("9", "WXYZ"), ("*", ""), ("0", "+"), ("#", ""))


class CallsPage(Gtk.Box):
    def __init__(self, calls, guard, on_incoming):
        super().__init__()
        self.calls, self.guard, self.on_incoming = calls, guard, on_incoming
        self.shown = None

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, hexpand=True,
                       margin_top=18, margin_bottom=12, margin_start=16, margin_end=16)
        title = Gtk.Label(label="Calls", xalign=0)
        title.add_css_class("page-title")
        self.status = Gtk.Label(xalign=0, wrap=True)
        self.status.add_css_class("dim")
        self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, valign=Gtk.Align.START)
        for w in (title, self.status, self.listbox):
            left.append(w)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, width_request=250,
                        valign=Gtk.Align.CENTER, margin_start=22, margin_end=22)
        self.entry = Gtk.Entry(placeholder_text="Enter a number", xalign=0.5,
                               input_purpose=Gtk.InputPurpose.PHONE)
        self.entry.update_property([Gtk.AccessibleProperty.LABEL], ["Phone number"])
        self.entry.connect("activate", lambda _e: self._dial())
        pad = Gtk.Grid(row_spacing=2, column_spacing=2, column_homogeneous=True)
        for i, (digit, letters) in enumerate(KEYS):
            face = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_top=4, margin_bottom=4)
            for css, text in (("digit", digit), ("letters", letters or " ")):
                label = Gtk.Label(label=text)
                label.add_css_class(css)
                face.append(label)
            key = Gtk.Button(child=face)
            key.add_css_class("key")
            key.update_property([Gtk.AccessibleProperty.LABEL], [digit])
            key.connect("clicked", lambda _b, d=digit: self.entry.set_text(self.entry.get_text() + d))
            pad.attach(key, i % 3, i // 3, 1, 1)
        self.call = Gtk.Button(icon_name="call-start-symbolic", halign=Gtk.Align.CENTER)
        self.call.update_property([Gtk.AccessibleProperty.LABEL], ["Call"])
        self.call.add_css_class("call")
        self.call.connect("clicked", lambda _b: self._dial())
        for w in (self.entry, pad, self.call):
            right.append(w)

        self.append(left)
        self.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        self.append(right)

    def _dial(self):
        self.guard(self.calls.dial, self.entry.get_text())

    def refresh(self):
        try:
            available = self.calls.available()
            current = self.calls.list() if available else []
        except EngineError:
            available, current = False, []
        self.call.set_sensitive(available)
        self.status.set_label(NO_PHONE if not available else
                              "" if current else "No call right now. Call history is not available yet.")
        if current == self.shown:
            return
        ringing = any(c.state == "incoming" for c in current)
        if ringing and not any(c.state == "incoming" for c in self.shown or []):
            self.on_incoming()
        self.shown = current
        self.listbox.remove_all()
        for c in current:
            r = row(c.number, c.state.capitalize())
            if c.state in ("incoming", "waiting"):
                r.add_suffix(button("call-start-symbolic", "Answer",
                                    lambda p=c.path: self.guard(self.calls.answer, p)))
            r.add_suffix(button("call-stop-symbolic", "Hang up",
                                lambda p=c.path: self.guard(self.calls.hangup, p)))
            self.listbox.append(r)
