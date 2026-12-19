Name:           realink
Version:        0.1.1
Release:        1%{?dist}
Summary:        Use an Android phone from the GNOME desktop without an account
License:        MIT
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

Requires:       python3 python3-gobject gtk4 libadwaita qrencode openssl avahi
Requires:       gstreamer1-plugins-base gstreamer1-plugins-bad-free gstreamer1-plugin-gtk4
Requires:       gstreamer1-plugin-openh264 bluez-obexd wl-clipboard
Recommends:     nautilus-python

%description
Notifications, SMS, calls, photos, files and screen mirroring for an Android
phone, through the PhoneDesk phone app over the local Wi-Fi. Calls use
PipeWire telephony over Bluetooth.

%prep
%autosetup

%install
mkdir -p %{buildroot}%{_datadir}/%{name} %{buildroot}%{_bindir} %{buildroot}%{_datadir}/applications
cp -a realink %{buildroot}%{_datadir}/%{name}/
find %{buildroot}%{_datadir}/%{name} -name __pycache__ -prune -exec rm -rf {} +
cat > %{buildroot}%{_bindir}/%{name} <<'EOF'
#!/bin/sh
PYTHONPATH=%{_datadir}/%{name}${PYTHONPATH:+:$PYTHONPATH} exec python3 -m realink "$@"
EOF
chmod 755 %{buildroot}%{_bindir}/%{name}
sed 's|^Exec=.*|Exec=%{name} %%F|' data/io.github.realink.desktop > %{buildroot}%{_datadir}/applications/io.github.realink.desktop
install -Dm644 data/icons/phonedesk.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/io.github.realink.svg
install -Dm644 data/icons/phonedesk-symbolic.svg %{buildroot}%{_datadir}/icons/hicolor/symbolic/apps/io.github.realink-symbolic.svg
install -Dm644 data/nautilus/phonedesk-share.py %{buildroot}%{_datadir}/nautilus-python/extensions/phonedesk-share.py

%files
%license LICENSE
%{_bindir}/%{name}
%{_datadir}/%{name}
%{_datadir}/nautilus-python/extensions/phonedesk-share.py
%{_datadir}/applications/io.github.realink.desktop
%{_datadir}/icons/hicolor/scalable/apps/io.github.realink.svg
%{_datadir}/icons/hicolor/symbolic/apps/io.github.realink-symbolic.svg
