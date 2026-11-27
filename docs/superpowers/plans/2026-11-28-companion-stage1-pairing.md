# Companion stage 1: pairing and first link Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Our own Android app pairs with the Linux app by QR code over Wi-Fi, keeps an encrypted connection, reports battery and rings on request. No KDE Connect, no adb.

**Architecture:** The PC runs a TLS server and announces it with Avahi. The phone pins the PC certificate from the QR code, then proves itself with a token issued at pairing. Messages are length-prefixed JSON. On the PC a new `realink/link/` package owns the connection and hands events to the GTK main loop.

**Tech Stack:** Linux: Python 3.15 stdlib (`ssl`, `socket`, `threading`, `secrets`, `hashlib`), PyGObject, `openssl` and `qrencode` CLIs, Avahi over D-Bus. Phone: Kotlin 2.3.20, AGP 8.9.1, Gradle 8.14.3, JDK 17 (`~/Android/jdk`), Jetpack Compose, ZXing Android Embedded 4.3.0, JUnit 4.

**Spec:** `docs/superpowers/specs/2026-11-28-android-companion-design.md`

## Global Constraints
- No account, no server, no adb or Developer options for any feature.
- Only the PC listens; the phone connects out.
- The PC accepts a connection only after `hello` with a known token, except `pair.request` while a pairing offer is open.
- Frame: 4-byte big-endian length, then UTF-8 JSON object with `"type"` (string) and `"v": 1`. Frames over 16 MiB are a protocol error and close the connection.
- Port `47820`, Avahi service type `_realink._tcp`.
- PC files live in `~/.local/share/realink/` with mode `0600`: `pc.crt`, `pc.key`, `phones.json`.
- Linux tests: `python3 -m unittest discover -s tests -v`. Phone tests: `cd android && ./gradlew testDebugUnitTest`.

## Protocol for this stage
| Direction | type | fields |
|---|---|---|
| phone→PC | `pair.request` | `code` (6 digits), `id`, `name`, `model` |
| PC→phone | `pair.accepted` | `token` (64 hex) |
| PC→phone | `pair.denied` | `reason` |
| phone→PC | `hello` | `token`, `id`, `name`, `model` |
| PC→phone | `hello.ok` / `hello.denied` | `reason` on denied |
| phone→PC | `battery` | `level` 0–100, `charging` bool |
| PC→phone | `ring` | — |
| either | `ping` / `pong` | — every 30 s; no message for 90 s closes the link |

QR text: `realink://pair?h=<ip>&p=47820&f=<sha256 hex of PC cert DER, lowercase>&c=<code>&n=<url-encoded PC name>`. Pairing codes are 6 digits, one use, valid 5 minutes. Only `sha256(token)` is stored on the PC.

## Review Focus
1. A stranger on the same Wi-Fi connects without a token or with a wrong code: refused, nothing stored, no crash.
2. The phone sees a different PC certificate than the QR pinned (man in the middle): the phone refuses and says so.
3. Wi-Fi drops or the PC sleeps: the phone retries with backoff and reconnects without user action; the PC shows the phone offline then online.
4. A frame split across reads, two frames in one read, or a truncated/oversized/non-JSON frame: handled by the reader, never by luck.
5. Pairing the same phone again replaces its old token instead of adding a second entry.

## Files
Linux: `realink/link/{__init__,frames,identity,pairing,server,announce}.py`, `realink/engine/phone.py`, `realink/ui/pair_page.py`, tests `tests/test_link_*.py`.
Phone: `android/` Gradle project, `app/src/main/java/io/github/realink/{Frames,Pairing,Pinning,LinkService,BootReceiver,MainActivity}.kt`, tests `app/src/test/java/io/github/realink/{FramesTest,PairingTest}.kt`.

---

### Task 1: Frames (Linux)
**Files:** Create `realink/link/__init__.py`, `realink/link/frames.py`, `tests/test_link_frames.py`
**Produces:** `encode(message: dict) -> bytes`; `class FrameReader: feed(data: bytes) -> list[dict]`; `class ProtocolError(Exception)`; `MAX_FRAME = 16 * 1024 * 1024`.
- [ ] Tests: round trip; one frame fed byte by byte; two frames in one feed; length over `MAX_FRAME` raises `ProtocolError`; non-JSON, JSON that is not an object, and object without string `type` raise `ProtocolError`; `encode` adds `"v": 1` when missing.
- [ ] Run, see failure; implement; run, pass; commit `feat(link): message framing`.

### Task 2: PC identity (Linux)
**Files:** `realink/link/identity.py`, `tests/test_link_identity.py`
**Produces:** `ensure_identity(folder: Path, run=subprocess.run) -> Identity(cert: Path, key: Path, fingerprint: str)`.
- [ ] Tests (real `openssl`, temp folder): creates both files with mode `0600`; second call reuses them (same fingerprint); fingerprint equals `sha256` of the DER certificate (`ssl.PEM_cert_to_DER_cert`), lowercase hex.
- [ ] Implement with `openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 3650 -subj /CN=realink-pc`; key written with umask `077`. Commit `feat(link): PC certificate`.

### Task 3: Pairing store (Linux)
**Files:** `realink/link/pairing.py`, `tests/test_link_pairing.py`
**Produces:** `class Pairing(path: Path, clock=time.time)`: `offer() -> str` (new 6-digit code, replaces any open one); `qr_text(host, port, fingerprint, code, name) -> str`; `accept(code, phone: dict) -> str | None` (token, or None if code wrong/expired/used); `verify(token) -> dict | None` (stored phone); `phones() -> list[dict]`; `forget(phone_id)`.
- [ ] Tests: correct code returns 64-hex token and stores only its sha256; code works once; expired after 300 s with a fake clock; wrong code None; re-pairing same `id` replaces entry; `verify` with wrong token None; damaged `phones.json` treated as empty; `qr_text` url-encodes the name (`My PC #1`).
- [ ] Implement (`secrets.randbelow`, `secrets.token_hex(32)`, `hmac.compare_digest`). Commit `feat(link): pairing codes and tokens`.

### Task 4: Server (Linux)
**Files:** `realink/link/server.py`, `tests/test_link_server.py`
**Produces:** `class LinkServer(identity, pairing, on_event: Callable[[str, dict], None], port=47820, host="0.0.0.0")`: `start()`, `stop()`, `send(phone_id, message) -> bool`, `connected() -> set[str]`. Events: `("paired", phone)`, `("online", phone)`, `("offline", phone)`, `("message", {"phone": id, **msg})`. Each connection on its own thread; `on_event` is called from that thread (the UI wraps it with `GLib.idle_add`).
- [ ] Tests with a real TLS client in the test (port 0, `ssl` client context with the test cert pinned by fingerprint): pairing with right code gets `pair.accepted` and a `paired` event; wrong code gets `pair.denied` and closes; `hello` with good token gets `hello.ok` and `online`; unknown token `hello.denied`; any other first message closes; `battery` after hello arrives as `message`; `send` delivers `ring`; client disconnect gives `offline`; garbage bytes close only that connection.
- [ ] Implement; idle timeout 90 s via socket timeout. Commit `feat(link): TLS server`.

### Task 5: Avahi announcement (Linux)
**Files:** `realink/link/announce.py`, `tests/test_link_announce.py`
**Produces:** `announce(bus, name: str, port: int) -> Callable[[], None]` (returns withdraw). Uses `org.freedesktop.Avahi` `EntryGroupNew`, `AddService(-1, -1, 0, name, "_realink._tcp", "", "", port, [])`, `Commit`.
- [ ] Test with a fake system bus records the three calls in order and withdraw calls `Reset`. Real check: `avahi-browse -rt _realink._tcp` lists it. Commit `feat(link): announce on the network`.

### Task 6: Phone engine and pairing page (Linux)
**Files:** `realink/engine/phone.py`, `realink/ui/pair_page.py`, modify `realink/ui/app.py`, `tests/test_link_phone.py`
**Produces:** `class Phone(server, phone_id)`: `battery() -> tuple[int, bool] | None`, `ring()`, `online() -> bool`, `on_change(callback)`. `PairPage(pairing, identity, host_name)` shows the QR (`qrencode -t PNG -s 8 -o -` into a `Gdk.Texture`) plus the code in text.
- [ ] Tests for `Phone` against a fake server. Wire: `App` starts `LinkServer` and Avahi at startup; Settings > My Devices gets "Pair a new phone" opening `PairPage`; side panel battery and Ring use `Phone` when a companion phone is online, KDE Connect otherwise.
- [ ] Commit `feat: pair the companion phone from the PC`.

### Task 7: Android project and protocol (phone)
**Files:** `android/settings.gradle.kts`, `android/build.gradle.kts`, `android/gradle.properties`, `android/app/build.gradle.kts`, `android/gradlew` (wrapper 8.14.3), `app/src/main/AndroidManifest.xml`, `Frames.kt`, `Pairing.kt`, tests.
**Produces:** `object Frames { fun encode(msg: JSONObject): ByteArray; class Reader { fun feed(b: ByteArray): List<JSONObject> } }`; `data class PairOffer(host, port, fingerprint, code, name)`, `fun parseOffer(text: String): PairOffer?`.
- [ ] JVM tests mirror Task 1 cases and: `parseOffer` accepts the Task 3 QR text, rejects other schemes, non-hex fingerprints, codes that are not 6 digits.
- [ ] `./gradlew testDebugUnitTest` passes; `./gradlew assembleDebug` builds. Commit `feat(android): project, framing, QR parsing`.

### Task 8: Connection service (phone)
**Files:** `Pinning.kt`, `LinkService.kt`, `BootReceiver.kt`, manifest.
- [ ] `Pinning`: an `X509TrustManager` that accepts only the certificate whose SHA-256 equals the pinned value; anything else throws, and the UI shows "This is not the PC you paired with".
- [ ] `LinkService`: foreground service (`connectedDevice`), finds the PC with `NsdManager` (`_realink._tcp`), falls back to the last address; connects TLS; sends `hello`; sends `battery` on `ACTION_BATTERY_CHANGED`; `ring` plays the default ringtone on the alarm stream for 30 s with a Stop action; ping every 30 s; reconnect backoff 2, 4, 8 … 60 s.
- [ ] Token, PC fingerprint and name stored in app-private `SharedPreferences`.
- [ ] `BootReceiver` starts the service after boot when paired. Commit `feat(android): connection service`.

### Task 9: Phone screens (phone)
**Files:** `MainActivity.kt`, `ui/*.kt`
- [ ] Compose screens: not paired → "Scan the QR code on your PC" (ZXing scanner) → sends `pair.request` → success; paired → status (connected/searching), PC name, "Unpair"; permissions checklist (notifications, battery optimisation) with live ticks.
- [ ] Motion per apple-design: critically damped springs (`spring(dampingRatio = 1f, stiffness ≈ (2π/0.35)²)`), press feedback on touch down, reduced-motion falls back to fades.
- [ ] Commit `feat(android): pairing and status screens`.

### Task 10: End-to-end on the S20
- [ ] Build `app-debug.apk`; deliver to the phone without adb (KDE Connect share, still installed for now); owner installs it.
- [ ] Pair from Settings > My Devices; check battery shows and Ring rings; turn Wi-Fi off and on, check reconnect; record in `docs/manual-checks.md`. Commit `docs: stage 1 companion checks`.
