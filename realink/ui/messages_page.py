from datetime import datetime

from gi.repository import Gdk, Gio, GLib

from ..engine.messages import Messages
from .widgets import Adw, Gtk, button, clear, dated, row


def stamp(milliseconds):
    when = datetime.fromtimestamp(milliseconds / 1000)
    return when.strftime("%H:%M" if when.date() == datetime.now().date() else "%d-%m-%Y")


class MessagesPage(Gtk.Box):
    def __init__(self, guard, on_unread=lambda _n: None, on_call=lambda _number: None):
        super().__init__()
        self.guard, self.on_unread, self.on_call = guard, on_unread, on_call
        self.attached = []
        self.messages, self.device_id, self.current = None, None, None
        self.latest, self.threads = {}, {}  # thread -> newest Message, thread -> {uid: Message}
        self.name_of = lambda number: number
        self.pending, self.watched = False, set()
        self.thread_dirty = True
        self.drawing = 0
        self.wanted = set()  # attachment names to open when they arrive

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, width_request=360,
                       margin_top=24, margin_bottom=12, margin_start=24, margin_end=4)
        left.set_hexpand(False)
        title = Gtk.Label(label="Messages", xalign=0, hexpand=True)
        title.add_css_class("page-title")
        header = Gtk.Box()
        header.append(title)
        header.append(button("view-refresh-symbolic", "Reload conversations", self.load))
        new = Gtk.Button(label="+ New message")
        new.add_css_class("link-action")
        new.connect("clicked", lambda _b: self.open(None))
        header.append(new)
        self.search = Gtk.SearchEntry(placeholder_text="Search messages")
        self.search.connect("search-changed", lambda _e: self._render_list())
        self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, valign=Gtk.Align.START)
        self.listbox.connect("row-activated", lambda _l, r: self.open(r.thread))
        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER, child=self.listbox)
        for w in (header, self.search, scroll):
            left.append(w)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, hexpand=True,
                        margin_top=24, margin_bottom=24, margin_start=24, margin_end=24)
        self.heading = Gtk.Label(xalign=0, ellipsize=3)
        self.heading.add_css_class("heading")
        self.number = Gtk.Entry(placeholder_text="To: phone number", input_purpose=Gtk.InputPurpose.PHONE)
        self.number.update_property([Gtk.AccessibleProperty.LABEL], ["Recipient number"])
        self.bubbles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, valign=Gtk.Align.END)
        self.scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                         child=self.bubbles)
        self.entry = Gtk.Entry(placeholder_text="Send a message", hexpand=True, show_emoji_icon=True)
        self.entry.update_property([Gtk.AccessibleProperty.LABEL], ["Message text"])
        self.entry.connect("activate", lambda _e: self._send())
        compose = Gtk.Box(spacing=8)
        compose.append(button("mail-attachment-symbolic", "Attach a picture", self._attach))
        compose.append(self.entry)
        compose.append(button("document-send-symbolic", "Send SMS", self._send))
        self.attachment_line = Gtk.Box(spacing=6, visible=False)
        self.attachment_name = Gtk.Label(xalign=0, ellipsize=3, hexpand=True)
        self.attachment_line.append(Gtk.Image(icon_name="image-x-generic-symbolic"))
        self.attachment_line.append(self.attachment_name)
        self.attachment_line.append(button("window-close-symbolic", "Remove picture", lambda: self._set_attached([])))
        header = Gtk.Box()
        self.heading.set_hexpand(True)
        header.append(self.heading)
        self.call_button = button("call-start-symbolic", "Call", self._call)
        header.append(self.call_button)
        for w in (header, self.number, self.scroll, self.attachment_line, compose):
            right.append(w)
        self.thread_view = right

        self.append(left)
        self.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        self.append(right)
        self.connect("map", lambda _w: self.load())
        self.open(None)

    def set_device(self, bus, device_id, engine=None):
        """engine: the phone app's messages; None uses KDE Connect for device_id."""
        if device_id == self.device_id:
            return
        self.device_id, self.messages = device_id, engine or Messages(bus, device_id)
        self.latest, self.threads = {}, {}
        if device_id not in self.watched:
            self.watched.add(device_id)
            self.messages.on_message(lambda m, d=device_id: d == self.device_id and self._add(m))
            self.messages.on_attachment(self._attachment_ready)
        self.open(None)
        if self.get_mapped():
            self.load()

    def set_names(self, name_of):
        self.name_of = name_of
        self._queue()

    def load(self):
        if self.messages:
            self.guard(self._load)

    def _load(self):
        for message in self.messages.conversations():
            self._add(message)
        self.messages.request_all()

    def _add(self, message):
        thread = self.threads.setdefault(message.thread, {})
        if thread.get(message.uid) == message:
            return  # the phone re-sent what is already shown: redrawing would only stutter
        thread[message.uid] = message
        if message.thread == self.current:
            self.thread_dirty = True
        newest = self.latest.get(message.thread)
        if newest is None or message.date >= newest.date:
            self.latest[message.thread] = message
        self._queue()

    def _queue(self):
        # messages arrive one signal at a time, so redraw once per burst
        if not self.pending:
            self.pending = True
            GLib.timeout_add(150, self._render)

    def _title(self, message):
        return ", ".join(map(self.name_of, message.numbers)) or "Unknown"

    def _render(self):
        self.pending = False
        self._render_list()
        if self.thread_dirty:
            self._render_thread()
        return False

    def _render_list(self):
        self.on_unread(sum(m.incoming and not m.read for m in self.latest.values()))
        query = self.search.get_text().strip().lower()
        clear(self.listbox)
        shown = [m for m in sorted(self.latest.values(), key=lambda m: m.date, reverse=True)
                 if not query or query in self._title(m).lower() or query in m.body.lower()]
        self.drawing += 1
        self._draw_rows(shown, self.drawing)

    def _draw_rows(self, messages, generation, chunk=25):
        """A screenful now, the rest while the window stays responsive."""
        if generation != self.drawing:
            return False  # a newer list replaced this one
        for message in messages[:chunk]:
            title = self._title(message)
            preview = " ".join(message.body.split()) or "Attachment"
            r = row(title, preview)
            r.set_title_lines(1)
            r.set_subtitle_lines(1)
            r.add_prefix(Adw.Avatar(size=32, text=title, show_initials=True))
            r.set_activatable(True)
            r.thread = message.thread
            if message.incoming and not message.read:
                r.add_css_class("unread")
            if message.thread == self.current:
                r.add_css_class("current")
            self.listbox.append(dated(r, stamp(message.date)))
        if messages[chunk:]:
            GLib.idle_add(self._draw_rows, messages[chunk:], generation, chunk)
        return False

    def open(self, thread):
        """Show a conversation, or the new-message form when thread is None."""
        if thread != self.current:
            self.entry.set_text("")
        self.current = thread
        self.number.set_visible(thread is None)
        if thread is not None:
            self.guard(self.messages.request_thread, thread)
        self.thread_dirty = True
        self._render()

    def _render_thread(self):
        self.thread_dirty = False
        while child := self.bubbles.get_first_child():
            self.bubbles.remove(child)
        newest = self.latest.get(self.current)
        self.heading.set_label(self._title(newest) if newest else "New message")
        self.call_button.set_visible(bool(newest and len(newest.numbers) == 1))
        for message in sorted(self.threads.get(self.current, {}).values(), key=lambda m: m.date):
            # phone text: plain labels, never markup
            body = Gtk.Label(label=message.body, wrap=True, wrap_mode=2, xalign=0, selectable=True,
                             max_width_chars=42, visible=bool(message.body or not message.attachments))
            body.add_css_class("bubble")
            body.add_css_class("theirs" if message.incoming else "mine")
            when = Gtk.Label(label=stamp(message.date))
            when.add_css_class("dim")
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2,
                          halign=Gtk.Align.START if message.incoming else Gtk.Align.END)
            body.set_halign(box.get_halign())
            when.set_halign(box.get_halign())
            for attachment in message.attachments:
                box.append(self._attachment(attachment, box.get_halign()))
            box.append(body)
            box.append(when)
            self.bubbles.append(box)
        GLib.idle_add(self._to_bottom)

    def _attachment(self, attachment, align):
        face = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        try:
            data = GLib.Bytes.new(GLib.base64_decode(attachment.thumbnail))
            picture = Gtk.Picture.new_for_paintable(Gdk.Texture.new_from_bytes(data))
            picture.set_size_request(180, 180)
            picture.set_content_fit(Gtk.ContentFit.COVER)
            face.append(picture)
        except (GLib.Error, TypeError, ValueError):
            face.append(Gtk.Image(icon_name="mail-attachment-symbolic", pixel_size=32))
        face.append(Gtk.Label(label=f"Open {attachment.mime.split('/')[0] or 'file'}"))
        b = Gtk.Button(child=face, halign=align)
        b.add_css_class("flat")
        b.connect("clicked", lambda _b: self.guard(self._fetch_attachment, attachment))
        return b

    def _fetch_attachment(self, attachment):
        self.wanted.add(attachment.uid)
        self.messages.request_attachment(attachment)

    def _attachment_ready(self, path, name):
        if name in self.wanted:  # only open what the user asked for
            self.wanted.discard(name)
            Gtk.FileLauncher(file=Gio.File.new_for_path(path)).launch(self.get_root(), None, None)

    def _to_bottom(self):
        adjustment = self.scroll.get_vadjustment()
        adjustment.set_value(adjustment.get_upper())
        return False

    def _send(self):
        if self.messages:
            self.guard(self._deliver)

    def _deliver(self):
        text, files = self.entry.get_text(), list(self.attached)
        if self.current is None:
            sent = self.messages.send(self.number.get_text(), text, files)
        else:
            sent = self.messages.reply(self.current, text, files)
        if sent:  # on failure the typed text and picture stay
            self.entry.set_text("")
            self._set_attached([])

    def _set_attached(self, paths):
        self.attached = paths
        self.attachment_line.set_visible(bool(paths))
        self.attachment_name.set_label(", ".join(Gio.File.new_for_path(p).get_basename() for p in paths))

    def _attach(self):
        images = Gtk.FileFilter(name="Pictures")
        images.add_mime_type("image/*")
        filters = Gio.ListStore(item_type=Gtk.FileFilter)
        filters.append(images)

        def done(dialog, result):
            try:
                path = dialog.open_finish(result).get_path()
            except GLib.Error:
                return  # dismissed
            if path:
                self._set_attached([path])

        Gtk.FileDialog(filters=filters).open(self.get_root(), None, done)

    def _call(self):
        newest = self.latest.get(self.current)
        if newest and len(newest.numbers) == 1:
            self.on_call(newest.numbers[0])
