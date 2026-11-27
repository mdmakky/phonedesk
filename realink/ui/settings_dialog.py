from .. import autostart, settings
from .widgets import Adw, Gtk


def present(parent, device_name, on_change, on_unpair, toast):
    values = settings.load()
    page = Adw.PreferencesPage()

    def save(key, value):
        values[key] = value
        try:
            settings.save(values)
        except OSError as e:
            toast(f"Could not save settings: {e}")
        on_change(values)

    general = Adw.PreferencesGroup(title="General")
    login = Adw.SwitchRow(title="Start at login", active=autostart.enabled())

    def set_login(row, _param):
        try:
            autostart.set_enabled(row.get_active())
        except OSError as e:
            toast(f"Could not change start at login: {e}")

    login.connect("notify::active", set_login)
    alerts = Adw.SwitchRow(title="New SMS alerts", active=values["sms_alerts"])
    alerts.connect("notify::active", lambda r, _p: save("sms_alerts", r.get_active()))
    names = list(settings.ACCENTS)
    accent = Adw.ComboRow(title="Accent colour",
                          model=Gtk.StringList.new([n.capitalize() for n in names]),
                          selected=names.index(values["accent"]))
    accent.connect("notify::selected", lambda r, _p: save("accent", names[r.get_selected()]))
    for row in (login, alerts, accent):
        general.add(row)
    page.add(general)

    if device_name:
        phone = Adw.PreferencesGroup(title="Phone")
        row = Adw.ActionRow(use_markup=False)
        row.set_title(device_name)
        unpair = Gtk.Button(label="Unpair", valign=Gtk.Align.CENTER)
        unpair.add_css_class("destructive-action")
        row.add_suffix(unpair)
        phone.add(row)
        page.add(phone)

    view = Adw.ToolbarView(content=page)
    view.add_top_bar(Adw.HeaderBar())
    dialog = Adw.Dialog(title="Settings", child=view, content_width=460, content_height=460)

    if device_name:
        def confirm(_button):
            ask = Adw.AlertDialog(heading="Unpair this phone?",
                                  body="You will have to pair it again to use REA Link with it.")
            ask.add_response("cancel", "Cancel")
            ask.add_response("unpair", "Unpair")
            ask.set_response_appearance("unpair", Adw.ResponseAppearance.DESTRUCTIVE)

            def answered(_d, answer):
                if answer == "unpair":
                    dialog.close()
                    on_unpair()

            ask.connect("response", answered)
            ask.present(dialog)

        unpair.connect("clicked", confirm)
    dialog.present(parent)
