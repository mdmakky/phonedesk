# REA Link stage 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A GNOME app that pairs an Android phone and gives notifications, file sharing, recent photos, clipboard, media control, battery and ring.

**Architecture:** GTK window over a thin engine layer. The engine talks only to `kdeconnectd` over D-Bus through a small `Bus` object that tests replace with a fake.

**Tech Stack:** Python 3.15, PyGObject, GTK 4.24, libadwaita 1.10, `kdeconnectd` 26.08.2, stdlib `unittest`. No pip packages.

**Spec:** `docs/superpowers/specs/2026-11-28-linux-phone-link-design.md`

Later plans: stage 2 SMS, stage 3 Calls (only after the Task 0 call check), stage 4 Mirroring and Apps.

## Global Constraints
- No account, no cloud server, no internet use. Phone side is the stock KDE Connect Android app only.
- No Microsoft code, icons, assets or the "Phone Link" name. App name: `REA Link`, app id `io.github.realink`.
- The app never speaks the network protocol itself.
- A page whose engine is missing or disconnected says what is wrong and how to fix it. No silent empty lists.
- One failing engine feature does not disable the others.
- Tests run with `python3 -m unittest discover -s tests -v` and need no phone, no daemon, no display.

## D-Bus facts (from kdeconnect-kde tag v26.08.2)
Service `org.kde.kdeconnect`. Root path `/modules/kdeconnect`. `D` = `/modules/kdeconnect/devices/<id>`.

| Path | Interface | Used members |
|---|---|---|
| root | `org.kde.kdeconnect.daemon` | `devices(bool onlyReachable, bool onlyPaired) -> as`; signal `deviceListChanged` |
| `D` | `org.kde.kdeconnect.device` | props `name`, `isReachable`, `isPaired`, `pairState` (0 NotPaired, 1 Requested, 2 RequestedByPeer, 3 Paired), `verificationKey`; `requestPairing`, `acceptPairing`, `cancelPairing`, `unpair`, `hasPlugin(s) -> b`; signals `pairStateChanged`, `reachableChanged`, `pluginsChanged` |
| `D/notifications` | `…device.notifications` | `activeNotifications() -> as`; signals `notificationPosted(s)`, `notificationUpdated(s)`, `notificationRemoved(s)`, `allNotificationsRemoved` |
| `D/notifications/<nid>` | `…device.notifications.notification` | props `appName`, `title`, `text`, `iconPath`, `dismissable`, `replyId`; `dismiss()`, `sendReply(s)` |
| `D/battery` | `…device.battery` | props `charge`, `isCharging`; signal `refreshed` |
| `D/findmyphone` | `…device.findmyphone` | `ring()` |
| `D/share` | `…device.share` | `shareUrls(as)`; signal `shareReceived(s)` |
| `D/clipboard` | `…device.clipboard` | `sendClipboard(v)` |
| `D/mprisremote` | `…device.mprisremote` | props `title`, `artist`, `isPlaying`; `requestPlayerList()`, `sendAction(s)` with `PlayPause`, `Next`, `Previous`; signal `propertiesChanged` |
| `D/sftp` | `…device.sftp` | `mountAndWait() -> b`, `getMountError() -> s`, `getDirectories() -> a{sv}` (path to label) |

Plugin ids for `hasPlugin`: `kdeconnect_<notifications|battery|findmyphone|share|clipboard|mprisremote|sftp>`.

## Review Focus
1. `kdeconnectd` not installed or not running: the window opens and shows the install command, no traceback.
2. Phone drops off Wi-Fi mid-use: controls disable, the header says disconnected, they return on reconnect.
3. Notification text containing `<b>`, `&` or very long text: shown literally and wrapped, never parsed as markup.
4. File names with spaces, `#` or Bangla characters: sent correctly.
5. Several devices visible, or a notification removed while it is being read: the paired reachable phone is chosen; the vanished notification is skipped, no crash.

## Files
- `realink/engine/bus.py`: D-Bus access (`Bus`, `EngineError`)
- `realink/engine/devices.py`: device list and pairing
- `realink/engine/notifications.py`: notifications
- `realink/engine/features.py`: battery, ring, share, clipboard, media
- `realink/engine/photos.py`: mount and recent photos
- `realink/ui/{app,side_panel,photos_page,onboarding}.py`
- `tests/fakebus.py`, `tests/test_*.py`
- `data/io.github.realink.desktop`, `docs/manual-checks.md`

---

### Task 0: Engine check on the real phone (manual, no code)

**Files:** Create: `docs/manual-checks.md`

- [ ] **Step 1:** Record phone model and Android version in `docs/manual-checks.md`.
- [ ] **Step 2:** Ask the owner before installing, then: `sudo dnf install kdeconnectd android-tools`.
- [ ] **Step 3:** Install KDE Connect on the phone, grant notification and file permissions, pair with `kdeconnect-cli --pair --device <id>` (id from `kdeconnect-cli -l`).
- [ ] **Step 4:** Check and record pass/fail for: `--ping`, a phone notification appearing, `--share <file>`, ring, clipboard PC to phone, clipboard phone to PC. Clipboard under GNOME Wayland is the doubtful one: if phone to PC fails, record it and tell the owner; do not work around it in this plan.
- [ ] **Step 5 (call check, spec stage 0):** Pair the phone over Bluetooth in GNOME Settings. Place a test call. Record whether `busctl --user tree org.pipewire.Telephony` lists the call, and whether PC speaker and microphone carry the audio.
- [ ] **Step 6:** `git init`, commit `docs/`: `docs: add design, plan and engine check results`.

A failed pairing or notification check stops the plan. A failed call check changes only the stage 3 plan.

### Task 1: Bus, devices, pairing

**Files:** Create: `realink/__init__.py`, `realink/engine/__init__.py`, `realink/engine/bus.py`, `realink/engine/devices.py`, `tests/__init__.py`, `tests/fakebus.py`, `tests/test_devices.py`

**Interfaces — Produces:**
- `class EngineError(Exception)`
- `class Bus`: `call(path: str, iface: str, method: str, signature: str = "()", args: tuple = ()) -> Any` (first return value or `None`); `get(path: str, iface: str, prop: str) -> Any`; `subscribe(path: str | None, iface: str, signal: str, callback: Callable[[str, tuple], None]) -> None` (callback gets object path and signal args). Every `GLib.Error` becomes `EngineError`.
- `FakeBus` with the same three methods, plus `props: dict[(path, iface, prop)]`, `returns: dict[(path, method)]` (an exception instance is raised), `calls: list[(path, method, args)]`, `emit(path, iface, signal, *args)`.
- `@dataclass(frozen=True) class Device: id: str; name: str; reachable: bool; pair_state: int; key: str`
- `class Devices(bus)`: `list() -> list[Device]`; `active() -> Device | None` (paired and reachable first, then paired); `request_pair(id)`, `accept(id)`, `cancel(id)`, `unpair(id)`; `on_change(callback: Callable[[], None])`.

- [ ] **Step 1: Write the failing tests** in `tests/test_devices.py`

```python
def test_active_prefers_paired_reachable(self):
    bus = fake_with(("a", "Tab", True, 0), ("b", "Old", False, 3), ("c", "Pixel", True, 3))
    self.assertEqual(Devices(bus).active().id, "c")

def test_active_none_when_nothing_paired(self):
    self.assertIsNone(Devices(fake_with(("a", "Tab", True, 0))).active())

def test_daemon_missing_raises_engine_error(self):
    bus = FakeBus(); bus.returns[(ROOT, "devices")] = EngineError("no service")
    with self.assertRaises(EngineError): Devices(bus).list()

def test_accept_calls_device_path(self):
    bus = FakeBus(); Devices(bus).accept("c")
    self.assertIn((ROOT + "/devices/c", "acceptPairing", ()), bus.calls)
```
- [ ] **Step 2:** Run tests. Expected: FAIL, `ModuleNotFoundError: realink`.
- [ ] **Step 3:** Implement. `Bus` uses `Gio.bus_get_sync(Gio.BusType.SESSION)`, `call_sync` (properties through `org.freedesktop.DBus.Properties.Get`) and `signal_subscribe`. `on_change` subscribes to `deviceListChanged`, `pairStateChanged`, `reachableChanged`.
- [ ] **Step 4:** Run tests. Expected: PASS.
- [ ] **Step 5:** Commit `feat: kdeconnect device list and pairing`.

### Task 2: Notifications

**Files:** Create: `realink/engine/notifications.py`, `tests/test_notifications.py`

**Interfaces — Consumes:** `Bus`, `EngineError`, `FakeBus`.
**Produces:** `@dataclass(frozen=True) class Note: id, app, title, text, icon_path: str; dismissable: bool; reply_id: str`; `class Notifications(bus, device_id)`: `list() -> list[Note]`, `dismiss(note_id)`, `reply(note_id, message: str)`, `on_change(callback)`.

- [ ] **Step 1: Failing tests**

```python
def test_list_keeps_text_verbatim(self):
    bus = fake_notes({"1": ("Chat", "<b>a & b</b>", "x" * 5000)})
    [note] = Notifications(bus, "c").list()
    self.assertEqual(note.title, "<b>a & b</b>"); self.assertEqual(len(note.text), 5000)

def test_vanished_notification_is_skipped(self):
    bus = fake_notes({"1": ("Chat", "t", "x")})
    bus.returns[(BASE, "activeNotifications")] = ["1", "gone"]   # "gone" props raise EngineError
    self.assertEqual([n.id for n in Notifications(bus, "c").list()], ["1"])

def test_blank_reply_is_not_sent(self):
    bus = fake_notes({"1": ("Chat", "t", "x")})
    Notifications(bus, "c").reply("1", "   ")
    self.assertEqual([c for c in bus.calls if c[1] == "sendReply"], [])
```
- [ ] **Step 2:** Run. Expected: FAIL on import.
- [ ] **Step 3:** Implement from the D-Bus table.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit `feat: phone notifications`.

### Task 3: Battery, ring, share, clipboard, media

**Files:** Create: `realink/engine/features.py`, `tests/test_features.py`

**Produces:** `class Features(bus, device_id)`: `has(name: str) -> bool` (short name, for example `"share"`); `battery() -> tuple[int, bool] | None` (`None` if unavailable or charge < 0); `ring()`; `send_files(paths: list[str])`; `send_clipboard(text: str)`; `media() -> tuple[str, str, bool] | None` (title, artist, playing); `media_action(action: str)` (`ValueError` if not one of the three); `on_file_received(callback: Callable[[str], None])`, `on_change(callback)`.

- [ ] **Step 1: Failing tests**

```python
def test_send_files_encodes_uris(self):
    bus = FakeBus(); Features(bus, "c").send_files(["/tmp/a b#ছবি.png"])
    [(_, _, args)] = bus.calls
    self.assertEqual(args[0], ["file:///tmp/a%20b%23%E0%A6%9B%E0%A6%AC%E0%A6%BF.png"])

def test_battery_none_when_plugin_missing(self):
    bus = FakeBus()   # property reads raise EngineError
    self.assertIsNone(Features(bus, "c").battery())

def test_unknown_media_action_rejected(self):
    with self.assertRaises(ValueError): Features(FakeBus(), "c").media_action("Quit")

def test_empty_clipboard_not_sent(self):
    bus = FakeBus(); Features(bus, "c").send_clipboard("")
    self.assertEqual(bus.calls, [])
```
- [ ] **Step 2:** Run. Expected: FAIL on import.
- [ ] **Step 3:** Implement. URIs via `pathlib.Path(p).as_uri()`; `send_clipboard` passes `GLib.Variant("s", text)` as the `v` argument.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit `feat: battery, ring, share, clipboard, media`.

### Task 4: Recent photos

**Files:** Create: `realink/engine/photos.py`, `tests/test_photos.py`

**Produces:** `mount(bus, device_id) -> list[str]` (mounted directory paths; raises `EngineError` with `getMountError()` text on failure); `recent(roots: list[str], limit: int = 100) -> list[pathlib.Path]` newest first, suffixes `.jpg .jpeg .png .webp .gif .heic` case-insensitive, looks in `DCIM` and `Pictures` under each root (or the root itself if it is one), skips hidden directories and unreadable entries.

- [ ] **Step 1: Failing tests** (use `tempfile.TemporaryDirectory` and `os.utime`)

```python
def test_newest_first_limited_images_only(self):
    make("DCIM/old.JPG", 1); make("DCIM/new.png", 3); make("Pictures/mid.webp", 2)
    make("DCIM/note.txt", 9); make("DCIM/.thumbnails/t.jpg", 9)
    self.assertEqual([p.name for p in recent([root], limit=2)], ["new.png", "mid.webp"])

def test_mount_failure_carries_reason(self):
    bus = FakeBus(); bus.returns[(SFTP, "mountAndWait")] = False
    bus.returns[(SFTP, "getMountError")] = "sshfs not found"
    with self.assertRaisesRegex(EngineError, "sshfs not found"): mount(bus, "c")
```
- [ ] **Step 2:** Run. Expected: FAIL on import.
- [ ] **Step 3:** Implement with `os.walk`. `mount` needs a long D-Bus timeout; callers run `mount` and `recent` off the UI thread.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Add `fuse-sshfs` to the install command in `docs/manual-checks.md` (confirm the package name with `dnf info fuse-sshfs`). Commit `feat: recent photos`.

### Task 5: Window

**Files:** Create: `realink/__main__.py`, `realink/ui/__init__.py`, `realink/ui/app.py`, `realink/ui/side_panel.py`, `realink/ui/photos_page.py`, `realink/ui/state.py`, `tests/test_state.py`

**Interfaces — Consumes:** everything above.
**Produces:** `view_state(devices) -> tuple[str, Device | None]` in `ui/state.py`, first value one of `"no-engine"`, `"setup"`, `"offline"`, `"ready"`; `App(Adw.Application)` in `ui/app.py`.

Layout from the spec: `Adw.NavigationSplitView`; left panel always visible with phone name, battery, link state, Ring and Screen buttons, media controls, notification list; right side `Adw.ViewStack` with tabs `Messages`, `Photos`, `Apps`, `Calls`. In this stage Messages, Apps, Calls and the Screen button show "Coming in a later version" (Screen button insensitive with that tooltip).

- [ ] **Step 1: Failing tests** with a stub `devices` object: `EngineError` from `list()` gives `("no-engine", None)`; nothing paired gives `("setup", None)`; paired and unreachable gives `("offline", dev)`; paired and reachable gives `("ready", dev)`.
- [ ] **Step 2:** Run. Expected: FAIL on import.
- [ ] **Step 3:** Implement `view_state`, then the widgets.
  - `no-engine` page text: `KDE Connect service is not available. Install it with: sudo dnf install kdeconnectd`
  - `offline`: controls insensitive, `Phone not reachable. Check both are on the same Wi-Fi.`
  - All phone-supplied text goes into labels with `use_markup=False`; `Adw.ActionRow` rows set `use_markup=False`. Wrap, 4 lines max.
  - A feature with `has()` false hides its control and shows a one-line reason.
  - `Gtk.DropTarget` for `Gdk.FileList` on the window calls `send_files`; a header button opens `Gtk.FileDialog`. Received files raise an `Adw.Toast`.
  - Header button "Send clipboard" reads the GDK clipboard and calls `send_clipboard`.
  - Photos tab: `Gtk.GridView`, thumbnails loaded off the UI thread, click opens with `Gtk.FileLauncher`; "Browse phone files" button opens the mount directory.
  - Each `EngineError` from a user action becomes a toast.
- [ ] **Step 4:** Run tests. Expected: PASS. Then `python3 -m realink` with the daemon stopped and with the phone connected; record Review Focus items 1, 2, 3 and 5 in `docs/manual-checks.md`.
- [ ] **Step 5:** Commit `feat: main window`.

### Task 6: First-run guide and launcher

**Files:** Create: `realink/ui/onboarding.py`, `data/io.github.realink.desktop`, `install.sh`, `README.md`; Modify: `realink/ui/app.py`

**Interfaces — Consumes:** `Devices`, `view_state`.
**Produces:** `Onboarding(devices) -> Adw.NavigationPage`, shown while state is `"setup"`.

- [ ] **Step 1:** Step 1 of the guide: install KDE Connect on the phone, list of discovered devices, Pair button, shows `verificationKey` to compare, Accept/Reject for `pair_state == 2`. Step 2: permissions to grant, each with a live check from `has()`. Later steps (Bluetooth, mirroring) are not shown in this stage.
- [ ] **Step 2:** `install.sh` copies the desktop file to `~/.local/share/applications` with `Exec` pointing at this checkout. `README.md`: install command, run command, test command.
- [ ] **Step 3:** Run `desktop-file-validate data/io.github.realink.desktop` (no output) and `python3 -m unittest discover -s tests -v` (all pass).
- [ ] **Step 4:** Walk the whole checklist on the phone: unpair, pair through the guide, notification, reply, drop a file with spaces and Bangla in its name, receive a file, photos, ring, media, clipboard. Record results.
- [ ] **Step 5:** Commit `feat: first-run guide and launcher`.
