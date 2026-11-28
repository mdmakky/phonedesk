# PhoneDesk

Use an Android phone from a GNOME desktop without any account: notifications, file sharing, recent photos, clipboard text to the phone, media control, battery, ring, and calls over Bluetooth with call history and contacts, SMS, screen mirroring and phone apps in their own windows.

## Requirements

    sudo dnf install kdeconnectd fuse-sshfs bluez-obexd

Install KDE Connect on the phone and keep both on the same Wi-Fi. For calls, pair the phone over Bluetooth and allow contact and call history sharing.

## Run

    python3 -m realink
    ./install.sh      # add to the app launcher

## Screen mirroring

Needs the official [scrcpy](https://github.com/Genymobile/scrcpy/releases) Linux build (tested with 5.0.1) unpacked into `~/.local/share/realink/scrcpy`; check its SHA-256 against `SHA256SUMS.txt` first. On the phone turn on Developer options > Wireless debugging and pair from the Apps tab. A paired computer can control the phone, so use it only on a trusted network and turn it off when done.

App icons are optional: run `realink/android/build.sh` once (needs a JDK and the Android SDK). It builds a small helper that runs on the phone over `adb`, draws the icons, and is deleted again. Icons are cached in `~/.cache/realink/icons`.

Closing the window keeps PhoneDesk running so incoming calls raise a desktop notification with Answer and Hang up. Quit from the ⋮ menu. **Start at login** is in the same menu. Run `./install.sh` once, or GNOME may not show the notifications.

**⋮ > Settings** has start at login, new SMS alerts, accent colour and unpair. Picture messages show a preview; click to open. Photo thumbnails are cached in `~/.cache/realink/thumbs`.

## Install as a package

    packaging/build-rpm.sh
    sudo dnf install ./packaging/dist/realink-*.noarch.rpm

## Test

    python3 -m unittest discover -s tests -v

See `docs/superpowers/specs/`.
