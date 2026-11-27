import gi

for name, version in (("Gtk", "4.0"), ("Gdk", "4.0"), ("Adw", "1"), ("GdkPixbuf", "2.0")):
    gi.require_version(name, version)
