#!/bin/sh
# Adds PhoneDesk to the app launcher, running from this checkout.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
dest="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$dest"
sed "s|^Exec=.*|Exec=env \"PYTHONPATH=$here\" python3 -m realink|" \
    "$here/data/io.github.realink.desktop" > "$dest/io.github.realink.desktop"
echo "Installed $dest/io.github.realink.desktop"
