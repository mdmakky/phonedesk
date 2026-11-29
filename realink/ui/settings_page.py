"""Full-window settings page. Structure and spacing follow the reference app's
Settings page (values read from its compiled XAML with REA); wording is our own."""
from .. import autostart, settings
from .widgets import Adw, Gtk, label

SECTIONS = (("General", "preferences-system-symbolic"),
            ("Personalization", "applications-graphics-symbolic"),
            ("Features", "view-grid-symbolic"),
            ("My Devices", "phone-symbolic"),
            ("About", "help-about-symbolic"))
VERSION = "0.1.0"


def card(title, description="", suffix=None):
    """One settings entry: title and description left, control right."""
    row = Gtk.Box(spacing=12)
    row.add_css_class("settings-card")
    text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True, valign=Gtk.Align.CENTER)
    text.append(label("body", title))
    if description:
        text.append(label("dim", description))
    row.append(text)
    if suffix:
        suffix.set_valign(Gtk.Align.CENTER)
        row.append(suffix)
    return row


def group(title):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    heading = label("heading", title)
    heading.add_css_class("settings-group-title")
    box.append(heading)
    return box


class SettingsPage(Gtk.Box):
    def __init__(self, on_back, on_change, on_unpair, toast):
        super().__init__()
        self.on_change, self.on_unpair, self.toast = on_change, on_unpair, toast
        self.values = settings.load()
        self.phones, self.current = [], None
        self.on_use = lambda _phone_id: None
        self.on_pair = lambda: None

        back = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text="Back", halign=Gtk.Align.START)
        back.add_css_class("flat")
        back.connect("clicked", lambda _b: on_back())
        title = label("settings-title", "Settings")
        nav = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        nav.add_css_class("settings-nav")
        for name, icon in SECTIONS:
            line = Gtk.Box(spacing=12)
            line.append(Gtk.Image(icon_name=icon))
            line.append(Gtk.Label(label=name, xalign=0))
            item = Gtk.ListBoxRow(child=line)
            item.section = name
            nav.append(item)
        pane = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, width_request=320, hexpand=False)
        pane.add_css_class("settings-pane")
        for w in (back, title, nav):
            pane.append(w)

        self.pages = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, hexpand=True)
        scroll = Gtk.ScrolledWindow(child=self.pages, hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.set_hexpand(True)
        content = Gtk.Box(hexpand=True)
        content.add_css_class("content")
        content.append(scroll)
        nav.connect("row-selected", lambda _l, r: r and self.pages.set_visible_child_name(r.section))
        self.append(pane)
        self.append(content)
        self.nav = nav

    def show_for(self, phones, current):
        """phones: every paired phone; current: the id of the one in use."""
        self.values, self.phones, self.current = settings.load(), phones, current
        while child := self.pages.get_first_child():
            self.pages.remove(child)
        for name, build in (("General", self._general), ("Personalization", self._personal),
                            ("Features", self._features), ("My Devices", self._devices),
                            ("About", self._about)):
            page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            page.add_css_class("settings-section")
            page.append(label("page-title", name))
            build(page)
            self.pages.add_named(page, name)
        self.nav.select_row(self.nav.get_row_at_index(0))

    def _save(self, key, value):
        self.values[key] = value
        try:
            settings.save(self.values)
        except OSError as e:
            self.toast(f"Could not save settings: {e}")
        self.on_change(self.values)

    def _switch(self, active, changed):
        switch = Gtk.Switch(active=active)
        switch.connect("notify::active", lambda s, _p: changed(s.get_active()))
        return switch

    def _general(self, page):
        startup = group("Startup")

        def login(on):
            try:
                autostart.set_enabled(on)
            except OSError as e:
                self.toast(f"Could not change start at login: {e}")

        startup.append(card("Start PhoneDesk when I sign in",
                            "Runs in the background so calls and messages can alert you",
                            self._switch(autostart.enabled(), login)))
        page.append(startup)

    def _personal(self, page):
        theme = group("Theme")
        choices = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        first = None
        for key, text in (("light", "Light"), ("dark", "Dark"), ("system", "Use system setting")):
            option = Gtk.CheckButton(label=text, active=self.values["theme"] == key, group=first)
            option.connect("toggled", lambda b, k=key: b.get_active() and self._save("theme", k))
            first = first or option
            choices.append(option)
        theme.append(card("Theme", "Choose a theme for PhoneDesk. This won’t affect your system theme."))
        holder = Gtk.Box()
        holder.add_css_class("settings-card")
        holder.append(choices)
        theme.append(holder)
        names = list(settings.ACCENTS)
        accent = Gtk.DropDown(model=Gtk.StringList.new([n.capitalize() for n in names]),
                              selected=names.index(self.values["accent"]))
        accent.connect("notify::selected", lambda d, _p: self._save("accent", names[d.get_selected()]))
        theme.append(card("Accent colour", "Used for tabs, buttons and your messages", accent))
        page.append(theme)

    def _features(self, page):
        notes = group("Notifications")
        notes.append(card("Show phone notifications as banners",
                          "Only while the PhoneDesk window is not in front. Muted apps stay quiet.",
                          self._switch(self.values["note_alerts"], lambda on: self._save("note_alerts", on))))
        page.append(notes)
        webcam = group("Webcam")
        faces = ["back", "front"]
        lens = Gtk.DropDown(model=Gtk.StringList.new(["Back camera", "Front camera"]),
                            selected=faces.index(self.values["camera"]))
        lens.connect("notify::selected", lambda d, _p: self._save("camera", faces[d.get_selected()]))
        webcam.append(card("Phone camera to use", "Start it with the camera button beside the phone. "
                           "Video apps list it as “PhoneDesk camera”.", lens))
        page.append(webcam)
        messages = group("Messages")
        messages.append(card("Show notification banners for new messages",
                             "Only while the PhoneDesk window is not in front",
                             self._switch(self.values["sms_alerts"], lambda on: self._save("sms_alerts", on))))
        page.append(messages)
        calls = group("Calls")
        calls.append(card("Incoming call banners", "Answer or hang up from the desktop notification. "
                          "Needs the phone connected over Bluetooth."))
        page.append(calls)

    def _devices(self, page):
        devices = group("Linked phones")
        for phone in self.phones:
            actions = Gtk.Box(spacing=8)
            if phone["id"] != self.current:
                use = Gtk.Button(label="Use")
                use.connect("clicked", lambda _b, i=phone["id"]: self.on_use(i))
                actions.append(use)
            remove = Gtk.Button(label="Remove")
            remove.connect("clicked", lambda _b, p=phone: self._confirm_remove(p))
            actions.append(remove)
            detail = "In use" if phone["id"] == self.current else "Linked through the PhoneDesk phone app"
            devices.append(card(phone["name"] or "Phone", detail, actions))
        if not self.phones:
            devices.append(card("No phone linked", "Install PhoneDesk on the phone, then pair it"))
        pair = Gtk.Button(label="Pair")
        pair.connect("clicked", lambda _b: self.on_pair())
        devices.append(card("Pair a phone", "Shows a code to scan with the PhoneDesk phone app", pair))
        page.append(devices)

    def _confirm_remove(self, phone):
        ask = Adw.AlertDialog(heading=f"Remove {phone['name'] or 'this phone'}?",
                              body="You will have to pair it again to use PhoneDesk with it.")
        ask.add_response("cancel", "Cancel")
        ask.add_response("remove", "Remove")
        ask.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)
        ask.connect("response", lambda _d, answer: answer == "remove" and self.on_unpair(phone["id"]))
        ask.present(self)

    def _about(self, page):
        about = group("About PhoneDesk")
        about.append(card("PhoneDesk", f"Version {VERSION}"))
        about.append(card("Built on", "GTK, libadwaita, GStreamer, PipeWire telephony and BlueZ"))
        page.append(about)
