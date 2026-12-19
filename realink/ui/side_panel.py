import logging
import time

from gi.repository import GLib

from .. import settings
from ..engine.phone import CompanionNotifications
from .widgets import Gtk, button, clear, label, row


ACCESS_OFF = ("Notification access is off for PhoneDesk on the phone. "
              "Open PhoneDesk on the phone and allow it.")


class SidePanel(Gtk.Box):
    def __init__(self, guard, send_files, reload_all, mirror_screen):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=14, width_request=332)
        self.set_hexpand(False)  # children expand inside the column, the column itself stays fixed
        self.guard = guard  # runs an action, turning EngineError into a toast
        self.notes = None
        self.drafts, self.shown = {}, None
        self.pinned = set()  # notification ids pinned to the top for this session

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
        # as in the reference app: the phone picture opens the phone's screen
        open_screen = Gtk.Button(child=art, valign=Gtk.Align.CENTER, tooltip_text="Open phone screen")
        open_screen.add_css_class("phone-art-button")
        open_screen.update_property([Gtk.AccessibleProperty.LABEL], ["Open phone screen"])
        open_screen.connect("clicked", lambda _b: self.mirror_screen())
        open_screen.set_cursor_from_name("pointer")
        phone = Gtk.Box(spacing=16, margin_start=4)
        phone.append(open_screen)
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
        self.companion = None  # set by the app once the phone link is up
        self.ring = self._quick("Ring my phone", "find-location-symbolic", lambda: self.guard(self._ring))
        self.on_camera, self.camera_on = lambda _on: None, False  # set by the app
        self.webcam = self._quick("Use the phone as this PC's webcam", "camera-web-symbolic",
                                  lambda: self.on_camera(True))
        self.send_files, self.mirror_screen = send_files, mirror_screen
        self.phone_state = {"dnd": None, "ringer": None}

        self.media = self._player()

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
        self.warning.append(label("body", ACCESS_OFF))

        for w in (phone, self.actions, self.media, Gtk.Separator(), header, self.warning, scroll):
            self.append(w)

    def _quick(self, tooltip, icon, on_click):
        b = button(icon, tooltip, on_click)
        b.remove_css_class("flat")
        b.add_css_class("quick")
        self.actions.append(b)
        return b

    def show(self, phone, online):
        self.notes = CompanionNotifications(self.companion)
        self._wallpaper(self.companion.wallpaper())
        self.name.set_label(phone["name"])
        self.actions.set_sensitive(online)
        self.media.set_sensitive(online)
        self.stats.set_visible(online)
        self.state.set_label("Connected" if online else "Not connected")
        (self.dot.add_css_class if online else self.dot.remove_css_class)("online")
        if not online:
            self.media.set_visible(False)
            self.warning.set_visible(False)
            self._message("Waiting for your phone", "Open PhoneDesk on the phone. Both need the same Wi-Fi.")
            return
        signal = self.companion.signal()
        self.signal_icon.set_visible(signal is not None)
        self.signal_kind.set_visible(signal is not None)
        if signal:
            level = ("none", "weak", "ok", "good", "excellent")[signal[0]]
            self.signal_icon.set_from_icon_name(f"network-cellular-signal-{level}-symbolic")
            self.signal_kind.set_label(signal[1])
        battery = self.companion.battery()
        self.battery_icon.set_visible(battery is not None)
        self.battery.set_label("")
        if battery:
            level = max(0, min(100, round(battery[0] / 10) * 10))
            suffix = "-charging" if battery[1] and level < 100 else ""
            self.battery_icon.set_from_icon_name(f"battery-level-{level}{suffix}-symbolic")
            self.battery.set_label(f"{battery[0]}%")
        player = self.companion.player()
        self.media.set_visible(bool(player and player["title"]))
        playing = bool(player and player["playing"])
        (self.play.add_css_class if playing else self.play.remove_css_class)("on")
        if player:
            self._show_player(player)
        self.warning.set_visible(self.companion.notification_access() is False)
        self.guard(self._fill)
        self._show_phone_state({"dnd": self.companion.dnd(), "ringer": self.companion.ringer()})

    def set_camera(self, on):
        self.camera_on = on
        (self.webcam.add_css_class if on else self.webcam.remove_css_class)("on")
        self.webcam.set_tooltip_text("Phone camera is on" if on else "Use the phone as this PC's webcam")

    def _wallpaper(self, colours):
        """Paint the phone picture in the phone's own wallpaper colours (Android shares those freely)."""
        if colours == getattr(self, "colours", None):
            return
        self.colours = colours
        display = self.get_display()
        if getattr(self, "wall_css", None):
            Gtk.StyleContext.remove_provider_for_display(display, self.wall_css)
            self.wall_css = None
        if colours:
            stops = ", ".join(colours if len(colours) > 1 else colours * 2)
            self.wall_css = Gtk.CssProvider()
            self.wall_css.load_from_string(f".rl .phone-art {{ background: linear-gradient(160deg, {stops}); }}")
            Gtk.StyleContext.add_provider_for_display(display, self.wall_css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)

    def _player(self):
        """The phone's media: art, app, title, artist, a seek bar, controls and volume."""
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        card.add_css_class("note-card")
        card.add_css_class("player")
        # Gtk.Image draws any picture at pixel_size; a Gtk.Picture would grow to the art's own size
        self.art = Gtk.Image(pixel_size=48)
        art_frame = Gtk.Box(valign=Gtk.Align.CENTER)
        art_frame.add_css_class("player-art")
        art_frame.set_overflow(Gtk.Overflow.HIDDEN)
        art_frame.append(self.art)
        self.player_app, self.track, self.artist = label("dim"), label("player-title"), label("dim")
        for w in (self.player_app, self.track, self.artist):
            w.set_ellipsize(3)
            w.set_wrap(False)
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, hexpand=True, valign=Gtk.Align.CENTER)
        for w in (self.player_app, self.track, self.artist):
            words.append(w)
        top = Gtk.Box(spacing=12)
        top.append(art_frame)
        top.append(words)

        self.seek = Gtk.Scale(adjustment=Gtk.Adjustment(upper=1, step_increment=1000), draw_value=False, hexpand=True)
        self.seek.update_property([Gtk.AccessibleProperty.LABEL], ["Position in the track"])
        self.seek.connect("change-value", self._seek_to)
        self.elapsed, self.length = label("player-time"), label("player-time")
        bar = Gtk.Box(spacing=6)
        for w in (self.elapsed, self.seek, self.length):
            bar.append(w)

        controls = Gtk.Box(spacing=4)
        controls.append(button("media-skip-backward-symbolic", "Previous", lambda: self.guard(self._media, "Previous")))
        self.play_pause = button("media-playback-start-symbolic", "Play or pause",
                                 lambda: self.guard(self._media, "PlayPause"))
        self.play_pause.add_css_class("play")
        controls.append(self.play_pause)
        controls.append(button("media-skip-forward-symbolic", "Next", lambda: self.guard(self._media, "Next")))
        self.volume_icon = Gtk.Image(icon_name="audio-volume-medium-symbolic", margin_start=8)
        self.volume = Gtk.Scale(adjustment=Gtk.Adjustment(upper=15, step_increment=1), draw_value=False,
                                hexpand=True, round_digits=0)
        self.volume.update_property([Gtk.AccessibleProperty.LABEL], ["Phone media volume"])
        self.volume.connect("change-value", self._volume_to)
        controls.append(self.volume_icon)
        controls.append(self.volume)

        for w in (top, bar, controls):
            card.append(w)
        self.position = None  # (ms at last status, monotonic time then, playing)
        self.hold_until = 0.0  # after the user drags a slider, phone values wait a moment
        GLib.timeout_add_seconds(1, self._tick_player)
        return card

    @staticmethod
    def _clock(ms):
        seconds = int(ms // 1000)
        return f"{seconds // 60}:{seconds % 60:02d}"

    def _show_player(self, player):
        self.player_app.set_label(player["app"])
        self.player_app.set_visible(bool(player["app"]))
        self.track.set_label(player["title"])
        self.artist.set_label(player["artist"])
        self.artist.set_visible(bool(player["artist"]))
        art = self.companion.art()
        if art != getattr(self, "art_path", None):
            self.art_path = art
            if art:
                self.art.set_from_file(art)
            else:
                self.art.set_from_icon_name("audio-x-generic-symbolic")
        self.play_pause.set_icon_name("media-playback-pause-symbolic" if player["playing"]
                                      else "media-playback-start-symbolic")
        known = player["duration"] is not None and player["position"] is not None and player["duration"] > 0
        self.seek.get_parent().set_visible(known)
        if known and time.monotonic() > self.hold_until:
            self.seek.get_adjustment().set_upper(player["duration"])
            self.position = (player["position"], time.monotonic(), player["playing"])
            self._place(player["position"], player["duration"])
        volume = self.companion.volume()
        self.volume.set_visible(volume is not None)
        self.volume_icon.set_visible(volume is not None)
        if volume and time.monotonic() > self.hold_until:
            self.volume.get_adjustment().set_upper(volume[1])
            self.volume.set_value(volume[0])

    def _place(self, ms, length):
        self.seek.set_value(min(ms, length))
        self.elapsed.set_label(self._clock(min(ms, length)))
        self.length.set_label(self._clock(length))

    def _tick_player(self):
        # the phone reports every few seconds; between reports the bar keeps moving on its own
        if self.position and self.position[2] and self.media.get_visible() and time.monotonic() > self.hold_until:
            ms, at, _ = self.position
            self._place(ms + (time.monotonic() - at) * 1000, self.seek.get_adjustment().get_upper())
        return True

    def _seek_to(self, _scale, _scroll, value):
        self.hold_until = time.monotonic() + 2
        self.position = (value, time.monotonic(), self.position[2] if self.position else False)
        self.elapsed.set_label(self._clock(max(value, 0)))
        self.guard(self.companion.seek, value)
        return False

    def _volume_to(self, _scale, _scroll, value):
        self.hold_until = time.monotonic() + 2
        self.guard(self.companion.set_volume, int(round(max(value, 0))))
        return False

    RINGER = {2: ("audio-volume-high-symbolic", "Ringer: sound"),
              1: ("phone-vibrate-symbolic", "Ringer: vibrate"),
              0: ("audio-volume-muted-symbolic", "Ringer: silent")}

    def _ring(self):
        self.companion.ring()

    def _media(self, action):
        self.companion.media_action(action)

    def _show_phone_state(self, state):
        self.phone_state = state
        (self.dnd_button.add_css_class if state["dnd"] else self.dnd_button.remove_css_class)("on")
        self.dnd_button.set_tooltip_text("Do not disturb " + ("on" if state["dnd"] else "off"))
        icon, text = self.RINGER.get(state["ringer"], ("audio-volume-high-symbolic", "Ringer mode"))
        self.ringer_button.set_icon_name(icon)
        self.ringer_button.set_tooltip_text(text)
        (self.ringer_button.add_css_class if state["ringer"] in (0, 1) else
         self.ringer_button.remove_css_class)("on")

    def _toggle_dnd(self):
        self.guard(self.companion.set_dnd, not self.phone_state["dnd"])

    def _next_ringer(self):
        current = self.phone_state["ringer"]
        if current in (0, 1, 2):
            self.guard(self.companion.set_ringer, {2: 1, 1: 0, 0: 2}[current])  # sound, vibrate, silent, sound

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
                          "allow notification access for PhoneDesk.")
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
                # a preview: Pango limits lines per paragraph, so line breaks would let long texts run on
                w = label(css, " ".join(text.split()))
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
        # the reply box opens on demand, as in the reference app; a draft keeps it open
        revealer = Gtk.Revealer(child=line, reveal_child=bool(self.drafts.get(note.id)),
                                transition_type=Gtk.RevealerTransitionType.SLIDE_DOWN, transition_duration=180)
        reply = Gtk.Button(label="Reply", halign=Gtk.Align.START, visible=not revealer.get_reveal_child())
        reply.add_css_class("link-action")
        reply.add_css_class("reply")

        def open_reply(_b):
            reply.set_visible(False)
            revealer.set_reveal_child(True)
            entry.grab_focus()
        reply.connect("clicked", open_reply)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(reply)
        box.append(revealer)
        return box

    def _deliver(self, notes, note_id, text, entry):
        notes.reply(note_id, text)
        entry.set_text("")  # only reached when the send did not raise
