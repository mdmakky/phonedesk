# REA Link Android companion: design

Date: 2026-11-28. Status: draft, waiting for approval. Replaces the KDE Connect and adb parts of `2026-11-28-linux-phone-link-design.md`.

## Intent
The owner wants the Linux app to work like Microsoft Phone Link without depending on KDE Connect and without Developer options or wireless debugging. We build our own Android app and our own connection between phone and PC. The Linux window, its layout and its features stay; only what sits underneath changes.

## Evidence (REA, owner's phone)
The phone's Link to Windows app (`com.microsoft.appmanager` 1.26102.152.0) is installed as a **privileged** system app. It holds permissions no normal app can get, for example `CAPTURE_MEDIA_OUTPUT`, `READ_PRIVILEGED_PHONE_STATE`, `MODIFY_AUDIO_ROUTING` and Samsung `mdx`/`knox` permissions.
For mirroring it uses ordinary APIs: `MediaProjectionForegroundService` (screen capture) and `ScreenMirroringAccessibilityService` (input). Notifications use a `NotificationListenerService`.

## Goals
- Notifications: list, reply, dismiss, pin, mute app.
- SMS: conversations, read, send, pictures.
- Call history and contacts. Calls themselves keep using Bluetooth through PipeWire, as today.
- Photos, files both ways, clipboard PC to phone.
- Battery, signal, ring my phone, do not disturb, ringer mode, media control.
- Screen mirroring with mouse and keyboard control, and opening a chosen app on the phone.
- One-time setup only; after that the phone connects by itself whenever both are on the same Wi-Fi.

## Non-goals
- Play Store release.
- iPhone.
- Use over the internet.

## Anti-goals
- Any account or cloud server.
- Developer options, USB or wireless debugging for any feature.
- Copying Microsoft code or assets.

## Hard limits (Android, not choices)
- **Mirroring consent:** Android shows a "start casting" confirmation on the phone each time mirroring starts. A normal app cannot skip it.
- **No separate window per app:** Phone Link does this through Samsung's privileged access. We mirror the whole screen; "open app" launches the app on the phone and shows it in the mirror window.
- **Clipboard phone to PC:** Android blocks background apps from reading the clipboard. Phone to PC needs a share action on the phone.
- **Sideloading:** the APK is installed outside the Play Store. Samsung then needs "Allow restricted settings" before notification access and accessibility can be turned on.
- **Background limits:** the phone app runs as a foreground service with a permanent notification and asks to be exempt from battery optimisation.

## Approaches
| | Way | Trade-off |
|---|---|---|
| 1 (picked) | Own Android app + own protocol | No KDE code, full control of features and setup. Most work. |
| 2 | Fork KDE Connect Android and rebrand | Less work, proven protocol. Still KDE code inside, mirroring must be added anyway. |
| 3 | Talk to Microsoft's Link to Windows | Needs a Microsoft account. Rejected. |

The owner picked 1.

## Design (builder's proposal)

### Phone app
- Kotlin, Jetpack Compose, package `io.github.realink`, min SDK 29 (Android 10), target SDK 35. Built locally with Gradle and the installed Android SDK.
- A foreground service (`connectedDevice` type) keeps the connection; a boot receiver restarts it.
- Feature sources: `NotificationListenerService`; SMS and MMS content providers plus `SmsManager`; `CallLog` and `ContactsContract`; `MediaStore` for photos; `NotificationManager` policy access for do not disturb; `AudioManager` for ringer; `BatteryManager`; `MediaSessionManager` for media.
- Mirroring: `MediaProjection` into a `VirtualDisplay`, encoded to H.264 with `MediaCodec`, at the phone's resolution capped at 1080p, 30 fps.
- Control: an `AccessibilityService` turns PC clicks, drags and scrolls into `dispatchGesture`, plus back, home and recents; typed text goes to the focused field.
- Its own screens: pairing (scan QR), a permissions checklist with live ticks, connection status. Motion follows the apple-design skill.

### Connection
- Discovery: the PC announces `_realink._tcp` through Avahi; the phone finds it with `NsdManager`. Manual IP entry as fallback.
- Pairing: the PC shows a QR code with its address, its certificate fingerprint and a one-time code. The phone scans it, both sides keep each other's certificate.
- Transport: TLS over TCP with both certificates pinned. Messages are length-prefixed JSON; files, photos and video frames go as binary frames on the same connection, video on a second connection so it never blocks messages.
- Every message has a type and version so either side can reject what it does not understand.

### Linux app
- A new `realink/link/` package: TLS server, Avahi announcement, pairing, message routing.
- New engine classes with the same methods the UI already calls (devices, notifications, messages, photos, features, phone controls), so pages change little.
- Mirror window: GStreamer (`appsrc` → `h264parse` → hardware or software decoder → GTK sink), with pointer and keyboard events sent back.
- Pairing screen in the first-run guide shows the QR code.
- Tools already on this PC (checked): `openssl` makes the PC certificate, `qrencode` draws the QR code, GStreamer 1.28 has `gtk4paintablesink` and H.264 decoders including VA-API hardware. No new Python packages.
- On the phone the certificate comes from the Android Keystore; the QR scanner is a small library fetched by Gradle at build time.
- KDE Connect, scrcpy and adb code stays until each feature has moved, then is deleted.

### Order of work
Each stage ends with something usable on the real phone.
1. Phone app skeleton, permissions checklist, foreground service; PC server, Avahi, QR pairing, TLS. First feature: battery and ring my phone.
2. Notifications: list, reply, dismiss.
3. SMS, call history, contacts.
4. Photos, files, clipboard.
5. Do not disturb, ringer, media control, signal.
6. Mirroring and control, open app.
7. Remove KDE Connect, scrcpy and adb code; update the RPM.

## Errors
Any feature whose phone permission is missing shows what to allow and opens the right phone setting through the phone app. A dropped connection greys out controls and retries quietly.

## Security
- Only paired, pinned certificates are accepted. Pairing needs the QR code on screen and an accept on the phone.
- The phone app never exposes an open port; the PC listens, the phone connects.
- Nothing is stored on any server.

## Testing
- Linux: unit tests for protocol framing, pairing, and each engine class against a fake connection.
- Phone: unit tests for message handling; a manual checklist on the S20 per stage.
- A small protocol test that runs the Linux side against recorded phone messages.

## Left to the builder
Module layout inside both apps, exact message names, Compose screen details, video bitrate.

## Open items
- The owner confirms the hard limits above are acceptable, especially the mirroring confirmation each time and no per-app windows.
