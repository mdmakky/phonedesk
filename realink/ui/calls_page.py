from datetime import datetime
import subprocess
import threading
import time

from gi.repository import GLib

from ..engine import audio, phonebook
from ..engine.bus import Bus, EngineError
from ..engine.calls import NO_PHONE
from .state import call_ended, call_status, primary_call, ringing, call_time
from .widgets import Adw, Gtk, button, clear, row

KEYS = (("1", ""), ("2", "ABC"), ("3", "DEF"), ("4", "GHI"), ("5", "JKL"), ("6", "MNO"),
        ("7", "PQRS"), ("8", "TUV"), ("9", "WXYZ"), ("*", ""), ("0", "+"), ("#", ""))


class CallsPage(Gtk.Box):
    def __init__(self, calls, guard, on_incoming, on_contacts=lambda _c: None,
                 on_ring=lambda _started, _stopped: None):
        super().__init__()
        self.calls, self.guard, self.on_incoming = calls, guard, on_incoming
        self.shown = None
        self.syncing = False
        self.contacts, self.loading, self.stale = [], False, False
        self.on_contacts, self.fetched = on_contacts, False
        self.lookup = lambda number: number  # number -> contact name, once contacts load
        self.on_ring = on_ring
        self.fetch_phonebook = None  # the phone app's (contacts, history); None uses Bluetooth
        self.bluetooth_book = True  # off while a phone app is paired, it answers faster
        self.drawing = 0
        self.connect("map", lambda _w: self.load())  # fresh history each time the tab opens

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, hexpand=True,
                       margin_top=24, margin_bottom=12, margin_start=24, margin_end=4)
        title = Gtk.Label(label="Calls", xalign=0, hexpand=True)
        title.add_css_class("page-title")
        header = Gtk.Box()
        header.append(title)
        header.append(button("view-refresh-symbolic", "Reload history and contacts", self.load))
        self.status = Gtk.Label(xalign=0, wrap=True, visible=False)
        self.status.add_css_class("dim")
        self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, valign=Gtk.Align.START)
        self.history = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, valign=Gtk.Align.START)
        self.history.connect("row-activated", lambda _l, r: self._pick(r.number))
        self.note = Gtk.Label(xalign=0, wrap=True, visible=False)
        self.note.connect("notify::label", lambda w, _p: w.set_visible(bool(w.get_label())))
        self.listbox.set_visible(False)
        self.note.add_css_class("dim")
        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER, child=self.history)
        for w in (header, self.status, self.listbox, self.note, scroll):
            left.append(w)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, width_request=336,
                        margin_top=24, margin_bottom=16, margin_start=56, margin_end=56)
        right.set_hexpand(False)
        self.dial_column = right
        self.search = Gtk.SearchEntry(placeholder_text="Search your contacts")
        self.search.connect("search-changed", lambda _e: self._search())
        self.matches = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, valign=Gtk.Align.START)
        self.matches.connect("row-activated", lambda _l, r: self._pick(r.number))
        self.results = Gtk.ScrolledWindow(vexpand=True, visible=False, child=self.matches,
                                          hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.entry = Gtk.Entry(placeholder_text="Enter a number", xalign=0.5,
                               input_purpose=Gtk.InputPurpose.PHONE)
        self.entry.update_property([Gtk.AccessibleProperty.LABEL], ["Phone number"])
        self.entry.connect("activate", lambda _e: self._dial())
        pad = self._keypad()
        self.call = Gtk.Button(icon_name="call-start-symbolic", halign=Gtk.Align.CENTER)
        self.call.update_property([Gtk.AccessibleProperty.LABEL], ["Call"])
        self.call.add_css_class("call")
        self.call.connect("clicked", lambda _b: self._dial())
        self.pad = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, vexpand=True,
                           valign=Gtk.Align.CENTER)
        for w in (self.entry, pad, self.call):
            self.pad.append(w)
        face = Gtk.Image(icon_name="avatar-default-symbolic", pixel_size=24, halign=Gtk.Align.CENTER)
        face.add_css_class("face")
        self.pad.prepend(face)
        idle = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for w in (self.search, self.results, self.pad):
            idle.append(w)
        self.right_stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE,
                                     transition_duration=200, vexpand=True)
        self.right_stack.add_named(idle, "idle")
        self.right_stack.add_named(self._call_view(), "call")
        right.append(self.right_stack)
        self.started_at = {}  # call path -> when it became active, for the timer
        GLib.timeout_add_seconds(1, self._tick)

        self.append(left)
        self.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        self.append(right)

    def _keypad(self):
        pad = Gtk.Grid(row_spacing=8, column_spacing=8, column_homogeneous=True)
        for i, (digit, letters) in enumerate(KEYS):
            face = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_top=4, margin_bottom=4)
            for css, text in (("digit", digit), ("letters", letters or " ")):
                label = Gtk.Label(label=text)
                label.add_css_class(css)
                face.append(label)
            key = Gtk.Button(child=face)
            key.add_css_class("key")
            key.update_property([Gtk.AccessibleProperty.LABEL], [digit])
            key.connect("clicked", lambda _b, d=digit: self._key(d))
            pad.attach(key, i % 3, i // 3, 1, 1)
        return pad

    def _control(self, icon, text, on_click, toggle=False, css=None):
        """A round 44 px button with its name under it, as in the reference call view."""
        b = (Gtk.ToggleButton if toggle else Gtk.Button)(icon_name=icon, halign=Gtk.Align.CENTER)
        b.add_css_class("call-control")
        if css:
            b.add_css_class(css)
        b.update_property([Gtk.AccessibleProperty.LABEL], [text])
        b.connect("toggled" if toggle else "clicked", lambda _b: on_click())
        caption = Gtk.Label(label=text)
        caption.add_css_class("caption")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.append(b)
        box.append(caption)
        box.button, box.caption = b, caption
        return box

    def _call_view(self):
        self.call_face = Adw.Avatar(size=80, show_initials=True, halign=Gtk.Align.CENTER, margin_top=12)
        self.call_name = Gtk.Label(ellipsize=3, max_width_chars=24)
        self.call_name.add_css_class("call-name")
        self.call_state = Gtk.Label(margin_top=8, margin_bottom=12)
        self.call_state.add_css_class("dim")
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        card.add_css_class("call-card")
        for w in (self.call_face, self.call_name, self.call_state):
            card.append(w)

        self.ctl_mute = self._control("audio-input-microphone-symbolic", "Mute", self._mute_clicked, toggle=True)
        self.ctl_keys = self._control("input-dialpad-symbolic", "Keypad", self._keys_clicked, toggle=True)
        self.ctl_hold = self._control("media-playback-pause-symbolic", "Hold",
                                      lambda: self.syncing or self.guard(self.calls.hold), toggle=True)
        self.ctl_answer = self._control("call-start-symbolic", "Answer", lambda: self._act(self.calls.answer), css="answer")
        self.ctl_end = self._control("call-stop-symbolic", "End", lambda: self._act(self.calls.hangup), css="end")
        controls = Gtk.Box(spacing=8, homogeneous=True, margin_top=12, margin_bottom=4)
        for c in (self.ctl_mute, self.ctl_keys, self.ctl_hold, self.ctl_answer, self.ctl_end):
            controls.append(c)

        self.tones = Gtk.Label(xalign=0.5)
        self.tones.add_css_class("tones")
        keys = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20, margin_top=16)
        keys.append(self.tones)
        keys.append(self._keypad())
        self.keys_revealer = Gtk.Revealer(child=keys, transition_type=Gtk.RevealerTransitionType.SLIDE_DOWN,
                                          transition_duration=200)
        view = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, valign=Gtk.Align.START)
        for w in (card, controls, self.keys_revealer):
            view.append(w)
        self.primary = None
        return view

    def _act(self, method):
        if self.primary:
            self.guard(method, self.primary.path)

    def _mute_clicked(self):
        if self.syncing:
            return
        self._mute()

    def _keys_clicked(self):
        if not self.syncing:
            self.keys_revealer.set_reveal_child(self.ctl_keys.button.get_active())

    def _show_call(self, call):
        self.syncing = True  # setting toggle states must not fire their actions
        name_of = phonebook.name_lookup(self.contacts) if self.contacts else (lambda n: n)
        title = name_of(call.number) if call.number else "Unknown"
        self.call_name.set_label(title)
        self.call_face.set_text(title)
        ringing_now = call.state in ("incoming", "waiting")
        for ctl in (self.ctl_mute, self.ctl_keys, self.ctl_hold):
            ctl.set_visible(not ringing_now)
        self.ctl_answer.set_visible(ringing_now)
        self.ctl_end.caption.set_label("Decline" if ringing_now else "End")
        try:
            muted = audio.mic_muted()
        except (OSError, subprocess.SubprocessError):
            muted = False
        self.ctl_mute.button.set_active(muted)
        self.ctl_mute.button.set_icon_name("microphone-sensitivity-muted-symbolic" if muted
                                           else "audio-input-microphone-symbolic")
        held = call.state == "held"
        self.ctl_hold.button.set_active(held)
        self.ctl_hold.caption.set_label("Resume" if held else "Hold")
        self.syncing = False
        self._update_status()

    def _update_status(self):
        call = self.primary
        if call is None:
            return
        if call.state == "active":
            self.started_at.setdefault(call.path, time.monotonic())
        seconds = time.monotonic() - self.started_at.get(call.path, time.monotonic())
        self.call_state.set_label(call_status(call.state, seconds))

    def _tick(self):
        if self.primary and self.primary.state == "active":
            self._update_status()
        return True

    def _key(self, digit):
        # during a call the keypad sends tones, like a phone's in-call keypad
        if any(c.state == "active" for c in self.shown or []):
            self.guard(self.calls.send_tones, digit)
            self.tones.set_label((self.tones.get_label() + digit)[-24:])
        else:
            self.entry.set_text(self.entry.get_text() + digit)

    def dial_number(self, number):
        self.entry.set_text(number)
        self.entry.grab_focus()

    def _mute(self):
        def flip():
            try:
                audio.set_mic_muted(not audio.mic_muted())
            except (OSError, subprocess.SubprocessError) as e:
                raise EngineError(f"Could not change the microphone: {e}") from e
        self.guard(flip)
        self.shown = None  # redraw so the button shows the new state
        self.refresh()

    def _pick(self, number):
        self.search.set_text("")
        self._search()
        self.entry.set_text(number)

    def _row(self, title, subtitle, number):
        r = row(title, subtitle)
        r.add_prefix(Adw.Avatar(size=48, text=title, show_initials=True))
        r.number = number
        r.set_activatable(bool(number))
        return r

    def _history_row(self, entry, number, when):
        # the phone's cached name is often empty (Samsung): fall back to the contact list
        found = self.lookup(number) if number else ""
        name = entry.name or (found if found != number else "") or number or "Private number"  # plain labels only
        kind = Gtk.Box(spacing=6)
        kind.add_css_class("kind")
        kind.add_css_class("missed" if entry.kind == "Missed" else "dim")
        icon = {"Outgoing": "call-outgoing-symbolic", "Incoming": "call-incoming-symbolic",
                "Missed": "call-missed-symbolic"}.get(entry.kind, "call-start-symbolic")
        kind.append(Gtk.Image(icon_name=icon, pixel_size=13))
        kind.append(Gtk.Label(label=entry.kind or "Call"))
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, hexpand=True,
                       valign=Gtk.Align.CENTER)
        text.append(Gtk.Label(label=name, xalign=0, ellipsize=3, use_markup=False))
        text.append(kind)
        date = Gtk.Label(label=when, valign=Gtk.Align.START)
        date.add_css_class("dim")
        line = Gtk.Box(spacing=16, margin_top=12, margin_bottom=12, margin_start=0, margin_end=20)
        # a bare number gets a person icon, not a "+" in a coloured circle
        known = any(ch.isalpha() for ch in name)
        line.append(Adw.Avatar(size=32, text=name if known else "", show_initials=known))
        line.append(text)
        line.append(date)
        r = Gtk.ListBoxRow(child=line, activatable=bool(number))
        r.number = number
        return r

    def _search(self):
        query = self.search.get_text().strip().lower()
        self.results.set_visible(bool(query))
        self.pad.set_visible(not query)
        clear(self.matches)
        if not query:
            return
        found = [(c, n) for c in self.contacts for n in c.numbers
                 if query in c.name.lower() or query in n.replace(" ", "")]
        for contact, number in found[:50]:
            self.matches.append(self._row(contact.name or number, number, number))
        if not found:
            self.matches.append(self._row("No match", "", ""))

    def load(self):
        fetch = self.fetch_phonebook
        if fetch is None:
            if not self.bluetooth_book:
                return
            try:
                address = self.calls.address()
            except EngineError:
                address = None
            if not address:
                return
            fetch = lambda: phonebook.fetch(Bus(phonebook.SERVICE), address)  # noqa: E731
        if self.loading:
            self.stale = True  # fetch again when the running one finishes
            return
        self.loading = self.fetched = True
        self.note.set_label("Loading history and contacts…")

        def work():
            try:
                result = *fetch(), None
            except EngineError as e:
                result = [], [], str(e)
            GLib.idle_add(self._loaded, *result)

        threading.Thread(target=work, daemon=True).start()

    def _loaded(self, contacts, history, error):
        self.loading = False
        if self.stale:
            self.stale = False
            self.load()
        if error:
            self.note.set_label(f"{error}. On the phone, allow contact and call history "
                                "sharing for this computer in Bluetooth settings.")
            return
        self.contacts = sorted(contacts, key=lambda c: c.name.lower())
        self.lookup = phonebook.name_lookup(self.contacts)
        self.on_contacts(self.contacts)
        self.note.set_label("" if history else "The phone shared no call history.")
        clear(self.history)
        ordered = sorted(history, key=lambda e: e.when.timestamp() if e.when else 0, reverse=True)
        self.drawing += 1
        self._draw_rows(ordered, self.drawing)
        self._search()

    def _draw_rows(self, entries, generation, chunk=30):
        """Build history rows a screenful at a time so the window never freezes on a long log."""
        if generation != self.drawing:
            return False  # a newer history replaced this one
        for e in entries[:chunk]:
            number = e.numbers[0] if e.numbers else ""
            when = call_time(e.when, datetime.now()) if e.when else ""
            self.history.append(self._history_row(e, number, when))
        if entries[chunk:]:
            GLib.idle_add(self._draw_rows, entries[chunk:], generation, chunk)
        return False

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
                              "")
        self.status.set_visible(bool(self.status.get_label()))
        if current == self.shown:
            return
        if available and not self.fetched:
            self.load()  # once at start, so other pages can show names
        if call_ended(self.shown, current):
            # the phone needs a moment to write the call into its log
            GLib.timeout_add_seconds(3, lambda: self.load() and False)
        started, stopped = ringing(self.shown, current)
        if started:
            self.on_incoming()
        self.on_ring(started, stopped)
        self.shown = current
        self.primary = primary_call(current)
        if self.primary is None:
            self.right_stack.set_visible_child_name("idle")
            self.keys_revealer.set_reveal_child(False)
            self.tones.set_label("")
            self.started_at = {}
        else:
            self._show_call(self.primary)
            self.right_stack.set_visible_child_name("call")
        # a second call (waiting or held) stays in a small row above the history
        others = [c for c in current if c is not self.primary]
        self.listbox.remove_all()
        self.listbox.set_visible(bool(others))
        for c in others:
            r = row(c.number, call_status(c.state, 0))
            if c.state in ("incoming", "waiting"):
                r.add_suffix(button("call-start-symbolic", "Answer and hold the current call",
                                    lambda: self.guard(self.calls.hold)))
            elif c.state == "held":
                r.add_suffix(button("media-playlist-repeat-symbolic", "Swap calls", lambda: self.guard(self.calls.swap)))
            r.add_suffix(button("call-stop-symbolic", "Hang up",
                                lambda p=c.path: self.guard(self.calls.hangup, p)))
            self.listbox.append(r)
