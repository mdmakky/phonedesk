# REA Link

Use an Android phone from a GNOME desktop without any account: notifications, file sharing, recent photos, clipboard text to the phone, media control, battery and ring.

## Requirements

    sudo dnf install kdeconnectd fuse-sshfs

Install KDE Connect on the phone and keep both on the same Wi-Fi.

## Run

    python3 -m realink
    ./install.sh      # add to the app launcher

## Test

    python3 -m unittest discover -s tests -v

Messages, Calls and Apps are not built yet. See `docs/superpowers/specs/`.
