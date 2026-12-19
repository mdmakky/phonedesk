"""Files (Nautilus): "Send to phone" in the right-click menu. Needs nautilus-python."""
from gi.repository import Gio, GLib, GObject, Nautilus

APP = "io.github.realink.desktop"


class PhoneDeskShare(GObject.GObject, Nautilus.MenuProvider):
    def get_file_items(self, *args):
        files = args[-1]  # older Nautilus passes the window first
        if not files or any(f.is_directory() or f.get_uri_scheme() != "file" for f in files):
            return []
        item = Nautilus.MenuItem(name="PhoneDeskShare::send", label="Send to phone",
                                 tip="Send to your phone with PhoneDesk")
        item.connect("activate", self._send, [f.get_location() for f in files])
        return [item]

    def _send(self, _item, files):
        try:
            # hands the files to the running PhoneDesk, or starts it
            Gio.DesktopAppInfo.new(APP).launch(files, None)
        except (GLib.Error, TypeError) as e:  # TypeError: PhoneDesk is no longer installed
            print(f"PhoneDesk: could not send to phone: {e}")
