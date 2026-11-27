# Linux phone link: design

Date: 2026-11-28. Status: draft, waiting for approval.

## Intent
The owner used Microsoft Phone Link on Windows and misses it on Linux. They want the same everyday abilities with their Android phone, with **no Microsoft account** and a good, simple user experience.

## Goals
One app window that offers:
- Notifications: see, dismiss, reply where the phone app allows it.
- SMS: conversation list, read, send.
- Calls: incoming call alert, answer, hang up, dial, audio through the PC.
- Screen mirroring with keyboard and mouse control, and opening one phone app in its own window.
- File sharing both ways, and browsing phone photos and files.
- Clipboard sharing, media control, battery status, find my phone.

## Non-goals
- iPhone support.
- Use over the internet. Phone and PC are on the same network, calls use Bluetooth.
- Our own Android app (first version).
- Instant hotspot, RCS chat.

## Anti-goals
- Any account or cloud server.
- Copying Microsoft code, icons, assets or the Phone Link name.
- A launcher that only opens three other apps' windows with their own pairing flows exposed to the user.

## Constraints
Observed on this machine: Fedora 45 Workstation, GNOME on Wayland, Python 3.15, GTK 4.24, libadwaita 1.10, PipeWire 1.6.12, BlueZ 5.88. `org.pipewire.Telephony` is present on the user bus. `kdeconnectd` 26.08.2 and `android-tools` are in Fedora repositories. `scrcpy` was not found in the enabled repositories.

## Approaches
| | Way | Trade-off |
|---|---|---|
| A (picked) | One new Linux app on top of KDE Connect, scrcpy and PipeWire telephony | Reuses tested protocols. Phone needs the KDE Connect app. Limited to what those engines do. |
| B | Own Android app and own Linux app | Full control of both sides, several times the work. |
| C | Reimplement Microsoft's protocol for "Link to Windows" | Expected to need a Microsoft account and servers (not verified), which breaks the main requirement. |

The owner picked A.

## Design (builder's proposal)
- **App:** Python, GTK 4, libadwaita. Native look on GNOME, all libraries already installed except the engines.
- **Notifications, SMS, files, clipboard, media, battery, ring:** `kdeconnectd`, controlled over D-Bus. Chosen over the GSConnect extension because it does not depend on the GNOME Shell version. The app never speaks the network protocol itself.
- **Calls:** Bluetooth hands-free. Call control through `org.pipewire.Telephony`, audio through PipeWire.
- **Mirroring:** `scrcpy` and `adb` started by the app, using Android wireless debugging. The mirror is a separate window.
- **Phone side:** the stock KDE Connect Android app. No code of ours runs on the phone.

Each engine sits in its own module with a small interface, so the screens can be tested with fake engines and one failing engine does not disable the others.

## Window
Follows the Phone Link layout and flow, as the owner asked, drawn with our own GNOME widgets and icons.
```
+----------------+-----------------------------------------+
| Phone name     |  [Messages] [Photos] [Apps] [Calls]     |
| battery, link  +-----------------------------------------+
| [Ring] [Screen]|                                         |
|----------------|   content of the selected tab           |
| Notifications  |   Messages: conversations | thread      |
|  - app: text   |   Calls: history/contacts | dial pad    |
|  - app: text   |                                         |
+----------------+-----------------------------------------+
```
The left panel is always visible. "Apps" lists phone apps and opens one in its own window. File sharing is drag and drop onto the window plus browsing in Photos. Call history and contacts depend on what the engines expose (not verified).

## Setup experience
A first-run guide, one step at a time, each step showing a live check mark:
1. Install the KDE Connect app on the phone and accept the pairing request.
2. Grant notification, SMS and file permissions on the phone.
3. Pair Bluetooth for calls.
4. Optional: turn on wireless debugging and scan a QR code for screen mirroring.

The KDE Connect step is accept-to-pair, not QR. Each optional step can be skipped.

## Errors
A page whose engine is missing or disconnected says what is wrong and how to fix it. No silent empty lists.

## Order of work
0. **Call spike** with the real phone: the largest risk. If hands-free calls do not work well, we decide again before building the Calls page.
1. App shell, pairing, notifications, files, clipboard, battery.
2. SMS.
3. Calls.
4. Mirroring and single-app windows.

Each stage ends with something usable and is planned separately.

## Testing
Unit tests against fake D-Bus and fake process engines. A short manual checklist on the real phone at the end of each stage.

## Known limits
- Android restricts background clipboard reading, so phone-to-PC clipboard may need a manual tap.
- Mirroring needs developer options on the phone.
- Call behaviour varies by phone model.

## Left to the builder
Module layout, visual details, packaging format, how `scrcpy` is installed.

## Open item
Phone model and Android version (needed before the call spike).
