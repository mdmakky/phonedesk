from ..engine.features import Features
from ..engine.notifications import Notifications
from .widgets import Adw, Gtk, button, clear, row


class SidePanel(Gtk.Box):
    def __init__(self, guard):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                         margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
        self.guard = guard  # runs an action, turning EngineError into a toast
        self.features = self.notes = None
        self.name = Gtk.Label(xalign=0, wrap=True)
        self.name.add_css_class("title-2")
        self.status = Gtk.Label(xalign=0, wrap=True)
        self.actions = Gtk.Box(spacing=6)
        self.ring = Gtk.Button(label="Ring")
        self.ring.connect("clicked", lambda _b: self.guard(self.features.ring))
        screen = Gtk.Button(label="Screen", sensitive=False,
                            tooltip_text="Coming in a later version")
        self.actions.append(self.ring)
        self.actions.append(screen)
        self.media = Gtk.Box(spacing=6)
        self.track = Gtk.Label(xalign=0, hexpand=True, ellipsize=3)
        self.media.append(self.track)
        for icon, tip, action in (("media-skip-backward-symbolic", "Previous", "Previous"),
                                  ("media-playback-start-symbolic", "Play or pause", "PlayPause"),
                                  ("media-skip-forward-symbolic", "Next", "Next")):
            self.media.append(button(icon, tip, lambda a=action: self.guard(self.features.media_action, a)))
        heading = Gtk.Label(label="Notifications", xalign=0)
        heading.add_css_class("heading")
        self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, valign=Gtk.Align.START)
        self.listbox.add_css_class("boxed-list")
        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER, child=self.listbox)
        for w in (self.name, self.status, self.actions, self.media, heading, scroll):
            self.append(w)

    def show(self, bus, device):
        self.features = Features(bus, device.id)
        self.notes = Notifications(bus, device.id)
        self.name.set_label(device.name)
        online = device.reachable
        self.actions.set_sensitive(online)
        self.media.set_sensitive(online)
        clear(self.listbox)
        if not online:
            self.status.set_label("Phone not reachable. Check both are on the same Wi-Fi.")
            self.media.set_visible(False)
            return
        battery = self.features.battery()
        self.status.set_label("Connected" if battery is None else
                              f"Connected · {battery[0]}%{' charging' if battery[1] else ''}")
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
        if not notes:
            self.listbox.append(row("No notifications"))
        for note in notes:
            r = row(" · ".join(filter(None, (note.app, note.title))), note.text)
            if note.reply_id:
                r.add_suffix(button("mail-reply-sender-symbolic", "Reply", lambda n=note: self._reply(n)))
            if note.dismissable:
                r.add_suffix(button("window-close-symbolic", "Dismiss",
                                    lambda n=note: self.guard(self.notes.dismiss, n.id)))
            self.listbox.append(r)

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
