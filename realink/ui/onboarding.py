from ..engine.devices import NOT_PAIRED, REQUESTED, REQUESTED_BY_PEER
from .widgets import Adw, Gtk, button, row


class Onboarding(Adw.PreferencesPage):
    def __init__(self, devices, guard):
        super().__init__()
        self.devices, self.guard, self.rows = devices, guard, []
        self.found = Adw.PreferencesGroup(
            title="1. Connect your phone",
            description="Install KDE Connect on the phone and keep both on the same Wi-Fi. "
                        "Compare the code on both screens before accepting.")
        self.add(self.found)
        allow = Adw.PreferencesGroup(title="2. Allow access on the phone")
        for title, text in (("Notifications", "Notification access for KDE Connect"),
                            ("Files and photos", "Filesystem expose, then allow all files")):
            allow.add(row(title, text))
        self.add(allow)

    def refresh(self):
        for r in self.rows:
            self.found.remove(r)
        self.rows = []
        for d in self.devices.list():
            if not d.reachable:
                continue
            code = f"Code: {d.key}" if d.pair_state != NOT_PAIRED else "Available"
            r = row(d.name, code)
            if d.pair_state == NOT_PAIRED:
                r.add_suffix(button("list-add-symbolic", "Pair",
                                    lambda i=d.id: self.guard(self.devices.request_pair, i)))
            elif d.pair_state == REQUESTED_BY_PEER:
                r.add_suffix(button("object-select-symbolic", "Accept",
                                    lambda i=d.id: self.guard(self.devices.accept, i)))
            if d.pair_state in (REQUESTED, REQUESTED_BY_PEER):
                r.add_suffix(button("window-close-symbolic", "Cancel",
                                    lambda i=d.id: self.guard(self.devices.cancel, i)))
            self.rows.append(r)
        if not self.rows:
            self.rows = [row("Searching for phones…", "Open KDE Connect on the phone and refresh.")]
        for r in self.rows:
            self.found.add(r)
