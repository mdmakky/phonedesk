# Manual checks

## Task 0: engine check on the real phone

- Phone model: not recorded yet
- Android version: not recorded yet

Install on the PC:

    sudo dnf install kdeconnectd android-tools fuse-sshfs

Installed 2026-11-28: kdeconnectd 26.08.3, android-tools 37.0.0p1, fuse-sshfs 3.7.6.

| Check | How | Result |
|---|---|---|
| Pairing | `kdeconnect-cli -l`, then `kdeconnect-cli --pair --device <id>` | not run |
| Ping | `kdeconnect-cli --ping --device <id>` | not run |
| Notification appears | `busctl --user call org.kde.kdeconnect /modules/kdeconnect/devices/<id>/notifications org.kde.kdeconnect.device.notifications activeNotifications` | not run |
| Share a file to the phone | `kdeconnect-cli --share <file> --device <id>` | not run |
| Ring | `kdeconnect-cli --ring --device <id>` | not run |
| Clipboard PC to phone | `kdeconnect-cli --send-clipboard --device <id>` | not run |
| Clipboard phone to PC | KDE Connect app, "Send clipboard", then paste on PC | not run |
| Call listed | Pair over Bluetooth, place a call, `busctl --user tree org.pipewire.Telephony` | not run |
| Call audio | PC speaker and microphone carry the call | not run |
