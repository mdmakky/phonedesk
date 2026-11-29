# PhoneDesk

Use your Android phone from your Linux desktop, with no account and no cloud: notifications with replies, SMS, calls over Bluetooth with call history and contacts, recent photos, files both ways, clipboard, do not disturb, ringer and media controls, and the phone screen in a window you can click and type into.

Two apps talk directly over your Wi-Fi with an encrypted connection that is pinned at pairing:

- **PC app** (this repository, `realink/`): GTK 4 and libadwaita, for GNOME on Fedora.
- **Phone app** (`android/`): Kotlin and Jetpack Compose, Android 10 or newer. No Developer options or USB debugging needed.

## PC requirements

    sudo dnf install python3-gobject gtk4 libadwaita qrencode openssl avahi \
        gstreamer1-plugins-base gstreamer1-plugins-bad-free gstreamer1-plugin-gtk4 gstreamer1-plugin-openh264 \
        bluez-obexd wl-clipboard

Calls use Bluetooth: pair the phone with the PC in GNOME Settings and allow contact and call history sharing.

## Run

    python3 -m realink
    ./install.sh      # adds PhoneDesk and its icon to the app launcher

Closing the window keeps PhoneDesk running so incoming calls and messages can alert you. Quit from the ⋮ menu. **Settings** has start at login, theme, accent colour, message alerts and linked phones.

## Phone app

Build it with JDK 17 and the Android SDK:

    cd android
    ./gradlew assembleDebug    # app/build/outputs/apk/debug/app-debug.apk

Install the APK, open PhoneDesk on the phone and scan the code from **Show pairing code** on the PC. The phone app then walks through each permission with one sentence on what it enables. On Android 13 and newer, sideloaded apps need **Settings › Apps › PhoneDesk › ⋮ › Allow restricted settings** before notification and control access can be turned on.

Screen mirroring asks for Android's consent each time it starts. Control (clicks, swipes, typing) uses an accessibility service that acts only on input sent from the PC.

## Install as a package

    packaging/build-rpm.sh
    sudo dnf install ./packaging/dist/realink-*.noarch.rpm

## Test

    python3 -m unittest discover -s tests -v
    cd android && ./gradlew testDebugUnitTest

Design notes and plans are in `docs/superpowers/`.

## License

MIT, see `LICENSE`. The Inter font bundled in the phone app is under the SIL Open Font License 1.1, see `docs/licenses/Inter-OFL.txt`.
