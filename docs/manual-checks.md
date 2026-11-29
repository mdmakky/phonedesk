# Manual checks

## Task 0: engine check on the real phone

- Phone model: Samsung Galaxy S20 5G
- Android version: not recorded yet

Install on the PC:

    sudo dnf install kdeconnectd android-tools fuse-sshfs

Installed 2026-11-28: kdeconnectd 26.08.3, android-tools 37.0.0p1, fuse-sshfs 3.7.6.

| Check | How | Result |
|---|---|---|
| Pairing | `kdeconnect-cli -l`, then `kdeconnect-cli --pair --device <id>` | pass, paired and reachable over LAN |
| Ping | `kdeconnect-cli --ping --device <id>` | pass, seen on phone |
| Notification appears | `busctl --user call org.kde.kdeconnect /modules/kdeconnect/devices/<id>/notifications org.kde.kdeconnect.device.notifications activeNotifications` | pass after granting Notification access and reopening KDE Connect on the phone |
| Share a file to the phone | `kdeconnect-cli --share <file> --device <id>` | pass, file arrived |
| Ring | `kdeconnect-cli --ring --device <id>` | pass, phone rang |
| Clipboard PC to phone | `kdeconnect-cli --send-clipboard --device <id>` | sent without error; not yet confirmed on phone |
| Clipboard phone to PC | KDE Connect app, "Send clipboard", then paste on PC | not run |
| Call listed | Pair over Bluetooth, place a call, `busctl --user tree org.pipewire.Telephony` | pass, incoming call object with caller number and state `incoming` |
| Call audio | PC speaker and microphone carry the call | audio linked both ways (phone to PC speaker, PC mic to phone); not yet confirmed by ear |
| Battery | D-Bus `charge` | pass, 86 |
| Phone storage mount | D-Bus `mountAndWait` | pass, internal storage and SD card |

## Findings

- In kdeconnectd 26.08.3 the D-Bus `sendClipboard` takes no argument. Plan task 3 `send_clipboard(text)` cannot work as written.
- Calls appear under `/org/pipewire/Telephony/ag1` through ObjectManager, interface `org.pipewire.Telephony.Call1` (`LineIdentification`, `Name`, `State`). `busctl tree` does not show them.

## Later checks (2026-11-28)

| Check | Result |
|---|---|
| Notification dismiss from PC | pass |
| Notification reply from PC | pass, tested by the owner |
| Wireless debugging pairing, app list, app icons | pass, 75 apps with icons |

Not recorded yet: SMS send, answer and hang up from the PC, call audio by ear, screen mirroring, single-app window, file drop, clipboard to phone.

## Companion stage 1 (2026-11-28, Galaxy S20 5G, REA Link 0.1.0 debug)

| Check | Result |
|---|---|
| Install APK without adb | pass |
| QR pairing from Settings > My Devices | pass |
| Encrypted link, token stored as hash on the PC | pass |
| Battery shown on the PC | pass, confirmed by the owner |
| Ring my phone | pass, confirmed by the owner |
| Wi-Fi off and on, reconnects by itself | pass, confirmed by the owner |

## Companion stage 2 (2026-11-28)

| Check | Result |
|---|---|
| Notification list on the PC | pass |
| New notification arrives live | pass after moving sends off the main thread |
| Dismiss and Clear all | pass |
| Reply from the PC | not confirmed yet |

## Release check, 2026-11-29 (S20, Android 13, PhoneDesk phone app over Wi-Fi)

Driven from the PC: D-Bus app actions, AT-SPI clicks on the real window, `adb` for the phone side, PipeWire for the webcam.

| Check | How | Result |
|---|---|---|
| Link comes up after restart | PC app restart, phone app open | pass, online in seconds |
| Notification reaches PC | `adb shell cmd notification post` | pass, `notification.posted` |
| Messages tab loads | AT-SPI click on the Messages tab | pass, `sms.conversations` |
| Photos tab loads | app start, Photos tab | pass, list and cached thumbnails |
| Apps tab loads | AT-SPI click, Refresh | pass, `apps` with icons |
| Files tab | AT-SPI click | pass, `files` reply (All files access on) |
| Screenshot banner Copy | `shot-copy` action, then `wl-paste --list-types` | pass, `image/png`, 0.18 s after the original is prefetched |
| Webcam stays on | camera window, PipeWire frame every 20 s for 2 min | pass after fix: 1280x720 frames throughout |
| Webcam is live | phone encoder stats | pass after fix: about 30 fps (was about 1 fps) |
| Webcam in Firefox / Meet | owner, Firefox | pass after fix (fixed 30 fps format) |

Found and fixed during this check: webcam died after seconds on Qualcomm (repeated frames), webcam about 1 fps on slow Wi-Fi (encoder blocked on network), webcam unusable in Firefox (0/1 frame rate), camera button did not restart a stopped camera, Copy from a banner too slow to paste, tab buttons had no accessible names.

Not run here (need the owner): incoming and outgoing calls, sending an SMS, mirroring with clicks and typing, pairing a new phone.
