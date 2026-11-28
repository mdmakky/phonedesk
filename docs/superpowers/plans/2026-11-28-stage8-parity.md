# Stage 8: Phone Link parity, first four

Features the Phone Link package has (REA: feature areas and UI strings in YourPhone.Package 1.26102.181.0) that PhoneDesk lacked.

1. **Notification banners.** A new phone notification (not an update of one already shown) raises a desktop notification with the app's icon, unless the window is in front, the app is muted, or the setting is off. It is withdrawn when the phone removes it. SMS alerts stay only while notification access is off, so a message never shows twice.
2. **Screenshots.** The phone watches MediaStore for new images under `Screenshots/` and sends `photo.new` {`id`, `name`, `date`}. The PC shows "New screenshot" with its thumbnail and Copy / Save buttons.
3. **Recent apps.** With usage access (new setup step), `apps` carries `recent` (packages, newest first, launchable only). The Apps tab shows them above favourites.
4. **Audio player.** `status.media` adds `app`, `position`, `duration` (ms) and `volume` {`level`, `max`}; album art goes separately as `media.art` {`data` base64 JPEG ≤ 160 px} when the track changes. The PC media card shows art, app, title, artist, previous / play / next, a seek bar (`media.seek` {`ms`}) and a volume slider (`volume.set` {`level`}).

Each: protocol test first on the PC side, JVM test for pure phone helpers, then UI, then a run on the S20.
