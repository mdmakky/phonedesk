from ..engine.features import Features
from ..engine.notifications import Notifications
from .widgets import Adw, Gtk, button, clear, row


def card(*children, spacing=6):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
    box.add_css_class("card")
    inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing,
                    margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
    for child in children:
        inner.append(child)
    box.append(inner)
    return box


def label(css, text=""):
    w = Gtk.Label(label=text, xalign=0, wrap=True)
    w.add_css_class(css)
    return w


class SidePanel(Gtk.Box):
    def __init__(self, guard, send_files):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12, width_request=290)
        self.guard = guard  # runs an action, turning EngineError into a toast
        self.features = self.notes = None
        self.name = label("device")
        self.status = label("dim")
        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER)
        info.append(self.name)
        info.append(self.status)
        art = Gtk.Box(valign=Gtk.Align.CENTER)
        art.add_css_class("phone-art")
        phone = Gtk.Box(spacing=14)
        phone.append(art)
        phone.append(info)

        self.actions = Gtk.Box(spacing=8, homogeneous=True)
        self.ring = self._quick("Ring phone", "audio-volume-high-symbolic",
                                lambda: self.guard(self.features.ring))
        self._quick("Play or pause phone media", "audio-x-generic-symbolic",
                    lambda: self.guard(self.features.media_action, "PlayPause"))
        self._quick("Send files to phone", "document-send-symbolic", send_files)
        screen = self._quick("Screen mirroring comes in a later version", "phone-symbolic", lambda: None)
        screen.set_sensitive(False)

        self.track = Gtk.Label(xalign=0, hexpand=True, ellipsize=3)
        controls = Gtk.Box(spacing=2)
        controls.append(self.track)
        for icon, tip, action in (("media-skip-backward-symbolic", "Previous", "Previous"),
                                  ("media-playback-start-symbolic", "Play or pause", "PlayPause"),
                                  ("media-skip-forward-symbolic", "Next", "Next")):
            controls.append(button(icon, tip, lambda a=action: self.guard(self.features.media_action, a)))
        self.media = card(controls)

        header = Gtk.Box()
        title = label("heading", "Notifications")
        title.set_hexpand(True)
        self.clear_all = Gtk.Button(label="Clear all")
        self.clear_all.add_css_class("link-action")
        self.clear_all.connect("clicked", lambda _b: self.guard(self.notes.clear))
        header.append(title)
        header.append(self.clear_all)
        self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, valign=Gtk.Align.START)
        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER, child=self.listbox)
        notifications = card(header, scroll)
        notifications.set_vexpand(True)

        for w in (card(phone), self.actions, self.media, notifications):
            self.append(w)

    def _quick(self, tooltip, icon, on_click):
        b = button(icon, tooltip, on_click)
        b.remove_css_class("flat")
        b.add_css_class("quick")
        self.actions.append(b)
        return b

    def _note(self, note):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2,
                      margin_top=10, margin_bottom=8, margin_start=12, margin_end=12)
        for css, text in (("dim", note.app), ("heading", note.title), ("body", note.text)):
            if text:
                # phone text: plain labels, never markup
                w = Gtk.Label(label=text, xalign=0, wrap=True, wrap_mode=2, lines=4, ellipsize=3)
                w.add_css_class(css)
                box.append(w)
        links = Gtk.Box(spacing=4)
        for text, show, action in (
                ("Reply", note.reply_id, lambda: self._reply(note)),
                ("Dismiss", note.dismissable, lambda: self.guard(self.notes.dismiss, note.id))):
            if show:
                link = Gtk.Button(label=text)
                link.add_css_class("link-action")
                link.connect("clicked", lambda _b, a=action: a())
                links.append(link)
        box.append(links)
        return Gtk.ListBoxRow(child=box, activatable=False)

    def show(self, bus, device):
        self.features = Features(bus, device.id)
        self.notes = Notifications(bus, device.id)
        self.name.set_label(device.name)
        online = device.reachable
        self.actions.set_sensitive(online)
        self.media.set_sensitive(online)
        clear(self.listbox)
        self.clear_all.set_visible(False)
        self.status.remove_css_class("online")
        if not online:
            self.status.set_label("Phone not reachable. Check both are on the same Wi-Fi.")
            self.media.set_visible(False)
            return
        battery = self.features.battery()
        self.status.set_label("Connected" if battery is None else
                              f"Connected · {battery[0]}%{' charging' if battery[1] else ''}")
        self.status.add_css_class("online")
        self.ring.set_visible(self.features.has("findmyphone"))
        media = self.features.media()
        self.media.set_visible(bool(media and media[0]))
        if media:
            self.track.set_label(" · ".join(filter(None, media[:2])))
        if not self.features.has("notifications"):
            self.listbox.append(row("Notifications are off",
                                    "Allow notification access for KDE Connect on the phone."))
            return
        self.guard(self._fill)

    def _fill(self):
        notes = self.notes.list()
        self.clear_all.set_visible(any(n.dismissable for n in notes))
        if not notes:
            self.listbox.append(row("No notifications"))
        for note in notes:
            self.listbox.append(self._note(note))

    def _reply(self, note):
        # a dialog keeps the typed text safe while the list refreshes behind it
        notes = self.notes
        entry = Gtk.Entry(activates_default=True)
        dialog = Adw.AlertDialog(heading="Reply", extra_child=entry)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("send", "Send")
        dialog.set_default_response("send")
        dialog.connect("response", lambda _d, answer: answer == "send"
                       and self.guard(notes.reply, note.id, entry.get_text()))
        dialog.present(self)
