#!/bin/sh
# Adds PhoneDesk to the app launcher, running from this checkout.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
dest="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$dest"
sed "s|^Exec=.*|Exec=env \"PYTHONPATH=$here\" python3 -m realink %F|" \
    "$here/data/io.github.realink.desktop" > "$dest/io.github.realink.desktop"
icons="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor"
mkdir -p "$icons/scalable/apps" "$icons/symbolic/apps"
cp "$here/data/icons/phonedesk.svg" "$icons/scalable/apps/io.github.realink.svg"
cp "$here/data/icons/phonedesk-symbolic.svg" "$icons/symbolic/apps/io.github.realink-symbolic.svg"
menus="${XDG_DATA_HOME:-$HOME/.local/share}/nautilus-python/extensions"
mkdir -p "$menus"
cp "$here/data/nautilus/phonedesk-share.py" "$menus/"  # "Send to phone" in Files, needs nautilus-python
echo "Installed $dest/io.github.realink.desktop"
