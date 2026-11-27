# REA Link

Use an Android phone from a GNOME desktop without any account: notifications, file sharing, recent photos, clipboard text to the phone, media control, battery, ring, and calls over Bluetooth with call history and contacts, and SMS.

## Requirements

    sudo dnf install kdeconnectd fuse-sshfs bluez-obexd

Install KDE Connect on the phone and keep both on the same Wi-Fi. For calls, pair the phone over Bluetooth and allow contact and call history sharing.

## Run

    python3 -m realink
    ./install.sh      # add to the app launcher

## Test

    python3 -m unittest discover -s tests -v

Apps (screen mirroring) is not built yet. See `docs/superpowers/specs/`.
