import logging
import threading

from gi.repository import GLib

import time

from .. import settings
from ..engine.bus import EngineError
from ..engine.features import Features
from ..engine.mirror import Mirror
from ..engine.notifications import Notifications
from ..engine.phone import CompanionNotifications
from .widgets import Gtk, button, clear, label, row


KDE_ACCESS_OFF = ("Notification access is off for KDE Connect on the phone, "
                  "so nothing can show up here. After allowing it, close KDE Connect on the "
                  "phone and open it again.")


class SidePanel(Gtk.Box):
    def __init__(self, guard, send_files, reload_all, mirror_screen):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=14, width_request=332)
        self.set_hexpand(False)  # children expand inside the column, the column itself stays fixed
        self.guard = guard  # runs an action, turning EngineError into a toast
        self.features = self.notes = None
        self.drafts, self.shown = {}, None
        self.pinned = set()  # notification ids pinned to the top for this session
        self.mirror, self.addresses = Mirror(), []
        self.access, self.checking = None, False  # notification access: None until adb can tell

        self.name = label("device")
        self.link_icon = Gtk.Image(icon_name="network-wireless-symbolic")
        self.signal_icon = Gtk.Image(visible=False)
        self.signal_kind = Gtk.Label(visible=False)
        self.signal_kind.add_css_class("dim")
        self.battery_icon = Gtk.Image()
        self.battery = Gtk.Label()
        stats = Gtk.Box(spacing=5)
        for w in (self.link_icon, self.signal_icon, self.signal_kind, self.battery_icon, self.battery):
            stats.append(w)
        self.dot = Gtk.Box(valign=Gtk.Align.CENTER)
        self.dot.add_css_class("dot")
        self.state = Gtk.Label()
        self.status = Gtk.Box(spacing=6, halign=Gtk.Align.START)
        self.status.add_css_class("status")
        for w in (self.dot, self.state, button("view-refresh-symbolic", "Refresh", reload_all)):
            self.status.append(w)
        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5, valign=Gtk.Align.CENTER)
        for w in (self.name, stats, self.status):
            info.append(w)
        art = Gtk.Box(valign=Gtk.Align.CENTER)
        art.add_css_class("phone-art")
        phone = Gtk.Box(spacing=16, margin_start=4)
        phone.append(art)
        phone.append(info)
        self.stats = stats

        self.actions = Gtk.Box(spacing=12, homogeneous=True, margin_top=10)
        # same four indicators as the reference app: do not disturb, ringer, audio, ring my phone
        self.dnd_button = self._quick("Do not disturb", "notifications-disabled-symbolic",
                                      lambda: self._toggle_dnd())
        self.ringer_button = self._quick("Ringer mode", "audio-volume-high-symbolic",
                                         lambda: self._next_ringer())
        self.play = self._quick("Play or pause phone media", "audio-x-generic-symbolic",
                                lambda: self.guard(self._media, "PlayPause"))
        self.companion = None  # our own phone app, preferred when it is connected
        self.waiting = False  # True while the paired phone app is still connecting
        self.ring = self._quick("Ring my phone", "find-location-symbolic", lambda: self.guard(self._ring))
        self.send_files, self.mirror_screen = send_files, mirror_screen
        self.phone_state = {"dnd": None, "ringer": None}

        self.track = Gtk.Label(xalign=0, hexpand=True, ellipsize=3)
        self.media = Gtk.Box(spacing=2)
        self.media.add_css_class("note-card")
        self.media.append(self.track)
        for icon, tip, action in (("media-skip-backward-symbolic", "Previous", "Previous"),
                                  ("media-skip-forward-symbolic", "Next", "Next")):
            self.media.append(button(icon, tip, lambda a=action: self.guard(self._media, a)))

        header = Gtk.Box()
        title = label("section-title", "Notifications")
        title.set_hexpand(True)
        self.clear_all = Gtk.Button(label="Clear all")
        self.clear_all.add_css_class("link-action")
        self.clear_all.connect("clicked", lambda _b: self.guard(self.notes.clear))
        header.append(title)
        header.append(self.clear_all)
        self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, valign=Gtk.Align.START)
        self.listbox.add_css_class("notes")
        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER, child=self.listbox)

        self.warning = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, visible=False)
        self.warning.add_css_class("note-card")
        self.warning.add_css_class("warning-card")
        text = self.warning_text = label("body", KDE_ACCESS_OFF)
        self.open_setting = Gtk.Button(label="Open that setting on the phone", halign=Gtk.Align.START)
        self.open_setting.add_css_class("link-action")
        self.open_setting.connect("clicked", lambda _b: self._open_setting())
        self.warning.append(text)
        self.warning.append(self.open_setting)

        for w in (phone, self.actions, self.media, Gtk.Separator(), header, self.warning, scroll):
            self.append(w)

    def _quick(self, tooltip, icon, on_click):
        b = button(icon, tooltip, on_click)
        b.remove_css_class("flat")
        b.add_css_class("quick")
        self.actions.append(b)
        return b

    def show(self, bus, device):
        self.features = Features(bus, device.id)
        own = self.companion is not None and self.companion.active() is not None
        # our own phone app wins; KDE Connect only fills in while it is not connected
        self.notes = CompanionNotifications(self.companion) if own else Notifications(bus, device.id)
        self.name.set_label(device.name)
        online = device.reachable
        self.actions.set_sensitive(online)
        self.media.set_sensitive(online)
        self.stats.set_visible(online)
        self.state.set_label("Connected" if online else "Disconnected")
        (self.dot.add_css_class if online else self.dot.remove_css_class)("online")
        if not online:
            self.media.set_visible(False)
            self.warning.set_visible(False)
            self._message("Phone not reachable", "Check both are on the same Wi-Fi.")
            return
        signal = self.companion.signal() if own else self.features.signal()
        self.signal_icon.set_visible(signal is not None)
        self.signal_kind.set_visible(signal is not None)
        if signal:
            level = ("none", "weak", "ok", "good", "excellent")[signal[0]]
            self.signal_icon.set_from_icon_name(f"network-cellular-signal-{level}-symbolic")
            self.signal_kind.set_label(signal[1])
        battery = (self.companion.battery() if self.companion and self.companion.active()
                   else self.features.battery())
        self.battery_icon.set_visible(battery is not None)
        self.battery.set_label("")
        if battery:
            level = max(0, min(100, round(battery[0] / 10) * 10))
            suffix = "-charging" if battery[1] and level < 100 else ""
            self.battery_icon.set_from_icon_name(f"battery-level-{level}{suffix}-symbolic")
            self.battery.set_label(f"{battery[0]}%")
        self.ring.set_visible(self.features.has("findmyphone"))
        media = self.companion.media() if own else self.features.media()
        self.media.set_visible(bool(media and media[0]))
        playing = bool(media and media[2])
        (self.play.add_css_class if playing else self.play.remove_css_class)("on")
        if media:
            self.track.set_label(" · ".join(filter(None, media[:2])))
        if self.waiting:
            self.warning.set_visible(False)
            self._message("Connecting to your phone\u2026", "Notifications appear in a moment.")
            return
        if own:
            off = self.companion.notification_access() is False
            self.warning_text.set_label("Notification access is off for PhoneDesk on the phone. "
                                        "Open PhoneDesk on the phone and allow it.")
            self.open_setting.set_visible(False)
            self.warning.set_visible(off)
        elif not self.features.has("notifications"):
            self._message("Notifications are off", "Allow notification access for KDE Connect on the phone.")
            return
        self.guard(self._fill)
        if not own:
            self.warning_text.set_label(KDE_ACCESS_OFF)
            self.open_setting.set_visible(True)
            self._check_access()
        self._read_phone_state()

    def _adb(self, work, done=lambda _result: None):
        """Run adb off the UI thread. Without adb the answer stays unknown."""
        addresses = list(self.addresses)

        def run():
            result = None
            try:
                serial = self.mirror.serial(addresses) if self.mirror.installed() else None
                if serial:
                    result = work(serial)
            except EngineError:
                pass
            GLib.idle_add(lambda: done(result) and False)

        threading.Thread(target=run, daemon=True).start()

    RINGER = {2: ("audio-volume-high-symbolic", "Ringer: sound"),
              1: ("phone-vibrate-symbolic", "Ringer: vibrate"),
              0: ("audio-volume-muted-symbolic", "Ringer: silent")}

    def _ring(self):
        if self.companion and self.companion.active():
            self.companion.ring()
        else:
            self.features.ring()

    def _own(self):
        return self.companion is not None and self.companion.active() is not None

    def _media(self, action):
        (self.companion if self._own() else self.features).media_action(action)

    def _read_phone_state(self):
        if self._own():  # the phone app reports these itself, no adb needed
            self._show_phone_state({"dnd": self.companion.dnd(), "ringer": self.companion.ringer()})
            return
        def work(serial):
            return {"dnd": self.mirror.dnd(serial), "ringer": self.mirror.ringer(serial)}
        self._adb(work, self._show_phone_state)

    def _show_phone_state(self, state):
        if not state:
            # without wireless debugging these two cannot be read or changed
            for b in (self.dnd_button, self.ringer_button):
                b.set_tooltip_text("Needs Wireless debugging, see the Apps tab")
            return
        self.phone_state = state
        (self.dnd_button.add_css_class if state["dnd"] else self.dnd_button.remove_css_class)("on")
        self.dnd_button.set_tooltip_text("Do not disturb " + ("on" if state["dnd"] else "off"))
        icon, text = self.RINGER.get(state["ringer"], ("audio-volume-high-symbolic", "Ringer mode"))
        self.ringer_button.set_icon_name(icon)
        self.ringer_button.set_tooltip_text(text)
        (self.ringer_button.add_css_class if state["ringer"] in (0, 1) else
         self.ringer_button.remove_css_class)("on")

    def _toggle_dnd(self):
        on = not self.phone_state["dnd"]
        if self._own():
            self.guard(self.companion.set_dnd, on)
            return
        self._adb(lambda serial: (self.mirror.set_dnd(serial, on), True)[1],
                  lambda ok: ok and self._read_phone_state())

    def _next_ringer(self):
        current = self.phone_state["ringer"]
        if current is None:
            self._read_phone_state()
            return
        target = {2: 1, 1: 0, 0: 2}[current]  # sound, vibrate, silent, back to sound
        if self._own():
            self.guard(self.companion.set_ringer, target)
            return
        self._adb(lambda serial: (self.mirror.set_ringer(serial, target), True)[1],
                  lambda ok: ok and self._read_phone_state())

    def _check_access(self):
        if self.checking or self.access or not self.addresses:
            return
        self.checking = True

        def done(access):
            self.checking, self.access = False, access
            self.warning.set_visible(access is False)

        self._adb(self.mirror.has_notification_access, done)

    def _open_setting(self):
        self._adb(self.mirror.open_notification_settings)

    def _message(self, title, text):
        self.shown = None
        self.clear_all.set_visible(False)
        clear(self.listbox)
        self.listbox.append(row(title, text))

    def _fill(self):
        muted = settings.load()["muted"]
        listed = self.notes.list()
        notes = [n for n in listed if n.app not in muted]
        logging.getLogger("realink.ui").info("notifications: %d from %s, %d after mutes",
                                             len(listed), type(self.notes).__name__, len(notes))
        notes.sort(key=lambda n: n.id not in self.pinned)
        if notes == self.shown:
            return  # rebuilding would drop focus from a reply being typed
        if not notes:
            self._message("No notifications", "New phone notifications show up here. If the phone has some, "
                          "allow Notification access for KDE Connect.")
            self.shown = notes
            return
        self.shown = notes
        self.drafts = {n.id: self.drafts[n.id] for n in notes if n.id in self.drafts}
        self.clear_all.set_visible(any(n.dismissable for n in notes))
        clear(self.listbox)
        for note in notes:
            self.listbox.append(self._card(note))

    def _card(self, note):
        # phone text goes into plain labels, never markup
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        box.add_css_class("note-card")
        top = Gtk.Box(spacing=8)
        icon = Gtk.Image(pixel_size=16)
        if note.icon_path:
            icon.set_from_file(note.icon_path)
        else:
            icon.set_from_icon_name("preferences-system-notifications-symbolic")
        app = label("dim", note.app)
        app.set_hexpand(True)
        top.append(icon)
        top.append(app)
        pin = button("view-pin-symbolic", "Unpin" if note.id in self.pinned else "Pin",
                     lambda: self._pin(note.id))
        if note.id in self.pinned:
            pin.add_css_class("on")
        top.append(pin)
        top.append(self._mute_menu(note.app))
        if note.dismissable:
            top.append(button("window-close-symbolic", "Dismiss",
                              lambda: self.guard(self.notes.dismiss, note.id)))
        box.append(top)
        for css, text in (("heading", note.title), ("body", note.text)):
            if text:
                w = label(css, text)
                w.set_wrap_mode(2)
                w.set_lines(3)
                w.set_ellipsize(3)
                box.append(w)
        if note.reply_id:
            box.append(self._reply_line(note))
        return Gtk.ListBoxRow(child=box, activatable=False)

    def _pin(self, note_id):
        self.pinned ^= {note_id}
        self.shown = None
        self.guard(self._fill)

    def _mute_menu(self, app):
        menu = Gtk.MenuButton(icon_name="view-more-symbolic", tooltip_text="More options")
        menu.add_css_class("flat")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        popover = Gtk.Popover(child=box)
        for text, seconds in (("Mute for 1 hour", 3600), ("Mute for 8 hours", 8 * 3600),
                              ("Mute for 1 day", 24 * 3600)):
            item = Gtk.Button(child=Gtk.Label(label=f"{text}: {app}", xalign=0, ellipsize=3,
                                              max_width_chars=30))
            item.add_css_class("flat")
            item.connect("clicked", lambda _b, s=seconds: (popover.popdown(), self._mute(app, s)))
            box.append(item)
        menu.set_popover(popover)
        return menu

    def _mute(self, app, seconds):
        values = settings.load()
        values["muted"][app] = time.time() + seconds
        try:
            settings.save(values)
        except OSError:
            pass
        self.shown = None
        self.guard(self._fill)

    def _reply_line(self, note):
        notes = self.notes
        entry = Gtk.Entry(placeholder_text="Enter a message", hexpand=True,
                          text=self.drafts.get(note.id, ""))
        entry.update_property([Gtk.AccessibleProperty.LABEL], [f"Reply to {note.title}"])
        entry.connect("changed", lambda e: self.drafts.__setitem__(note.id, e.get_text()))

        def send():
            text = entry.get_text()
            if text.strip():
                self.guard(self._deliver, notes, note.id, text, entry)

        entry.connect("activate", lambda _e: send())
        line = Gtk.Box(spacing=4, margin_top=6)
        line.append(entry)
        line.append(button("document-send-symbolic", "Send reply", send))
        return line

    def _deliver(self, notes, note_id, text, entry):
        notes.reply(note_id, text)
        entry.set_text("")  # only reached when the send did not raise
