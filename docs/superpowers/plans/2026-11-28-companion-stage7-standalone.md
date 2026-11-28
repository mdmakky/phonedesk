# Companion stage 7: PhoneDesk without KDE Connect, scrcpy or adb

**Goal:** The PC app runs on the PhoneDesk phone app alone. A fresh install shows "Link your phone" with a pairing code; no KDE Connect, no Developer options, no adb.

**Keeps:** PipeWire telephony and BlueZ for call audio and the Bluetooth phonebook fallback (not KDE).

## Tasks
1. `view_state(pairing, companion)` → `setup` (no paired phone), `offline` (paired, not connected), `ready`. Tests first.
2. App: drop `Bus`/`Devices`/`Features`/KDE `Notifications`/`Messages`; setup page = PhoneDesk pairing; refresh, send files, clipboard, settings (linked phones, remove) use the companion.
3. Side panel: companion only (no adb paths, no KDE wording).
4. Messages and Photos pages: companion source only.
5. Apps tab: companion only; "Add to app launcher" entries run `realink --open-app <package>`, which asks the running app to open it.
6. Delete `engine/devices.py`, `features.py`, `photos.py`, `thumbs.py`, `mirror.py`, `ui/onboarding.py`, KDE classes in `messages.py`/`notifications.py`, their tests; RPM `Requires` and README.
7. Full tests, run the app, commit.
