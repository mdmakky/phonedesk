import socket
import subprocess

from gi.repository import Gdk, GLib

from .widgets import Adw, Gtk, label


def local_address():
    """The address phones on the same Wi-Fi can reach. No packet is sent."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 9))  # TEST-NET address, only picks the outgoing interface
        return probe.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        probe.close()


def qr_texture(text):
    png = subprocess.run(["qrencode", "-t", "PNG", "-s", "8", "-m", "2", "-o", "-", text],
                         capture_output=True, check=True, timeout=10).stdout
    return Gdk.Texture.new_from_bytes(GLib.Bytes.new(png))


def present(parent, pairing, identity, port, pc_name):
    code = pairing.offer()
    text = pairing.qr_text(local_address(), port, identity.fingerprint, code, pc_name)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=12, margin_bottom=24,
                  margin_start=24, margin_end=24)
    box.append(label("body", "Open PhoneDesk on your phone and scan this code. "
                             "Keep both on the same Wi-Fi."))
    try:
        picture = Gtk.Picture.new_for_paintable(qr_texture(text))
        picture.set_size_request(260, 260)
        picture.set_can_shrink(False)
        picture.update_property([Gtk.AccessibleProperty.LABEL], ["Pairing QR code"])
        box.append(picture)
    except (OSError, subprocess.SubprocessError, GLib.Error):
        box.append(label("body", "Could not draw the QR code. Install qrencode."))
    code_label = label("page-title", " ".join((code[:3], code[3:])))
    code_label.set_xalign(0.5)
    box.append(label("dim", "Pairing code"))
    box.append(code_label)
    box.append(label("dim", "The code works once and expires in 5 minutes."))
    view = Adw.ToolbarView(content=box)
    view.add_top_bar(Adw.HeaderBar())
    dialog = Adw.Dialog(title="Pair your phone", child=view, content_width=380)
    dialog.present(parent)
    return dialog
