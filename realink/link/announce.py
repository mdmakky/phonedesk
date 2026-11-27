"""Tell phones on the Wi-Fi where the PC listens, through the system's Avahi daemon."""
SERVER = "org.freedesktop.Avahi.Server"
GROUP = "org.freedesktop.Avahi.EntryGroup"
SERVICE_TYPE = "_realink._tcp"
ANY = -1  # every interface and both IPv4 and IPv6


def announce(bus, name, port):
    """bus: a Bus on the system bus for org.freedesktop.Avahi. Returns a function that withdraws."""
    group = bus.call("/", SERVER, "EntryGroupNew")
    bus.call(group, GROUP, "AddService", "(iiussssqaay)",
             (ANY, ANY, 0, name, SERVICE_TYPE, "", "", port, []))
    bus.call(group, GROUP, "Commit")
    return lambda: bus.call(group, GROUP, "Reset")
