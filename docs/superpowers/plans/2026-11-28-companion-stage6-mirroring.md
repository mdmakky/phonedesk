# Companion stage 6: screen mirroring and control Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Show and control the phone screen from the PC through our own app, the same way Link to Windows does it (MediaProjection + AccessibilityService), with no adb. Apps tab lists phone apps and opens one.

## Flow
1. PC sends `mirror.start` {`max` long side px, `fps`}.
2. The phone shows Android's "start casting" consent. If REA Link may "display over other apps" it opens the consent itself; otherwise it posts a notification "Your PC wants to show this screen" to tap.
3. After consent `MirrorService` (foreground type `mediaProjection`) encodes the screen to H.264 and opens a **second** TLS connection to the PC: first frame is JSON `video.hello` {`token`, `id`, `width`, `height`}; after `video.ok` the connection carries binary video packets only.
4. PC shows a window with the video. Mouse and keyboard go back on the main connection as `input.*` messages; the phone's `RealinkAccessibility` service performs them.
5. `mirror.stop` from either side, or closing the window, ends it.

## Binary video packet (after `video.ok`)
`4-byte big-endian length N` | `8-byte big-endian presentation time µs` | `1 byte flags (1 = codec config, 2 = key frame)` | `N - 9 bytes H.264 Annex B`. N ≤ 4 MiB.

## Input messages (PC → phone), coordinates 0.0–1.0 of the phone screen
| type | fields |
|---|---|
| `input.tap` | `x`, `y` |
| `input.long` | `x`, `y` |
| `input.swipe` | `x1`, `y1`, `x2`, `y2`, `ms` |
| `input.key` | `key`: `back`, `home`, `recents`, `enter`, `backspace` |
| `input.text` | `text` |

## Apps
`apps.request` → `apps` {`items` [{`package`, `name`, `icon` base64 PNG 48 px}]}; `app.open` {`package`} launches it, then the PC starts mirroring.

## Limits (Android)
Consent every time mirroring starts; the whole screen is shown (no per-app windows); rotation keeps the starting size. Typing goes into the focused text field (no hardware key events).

## Tasks
1. PC: video packet reader, letterbox coordinate mapping, server `video.hello` handover, `CompanionMirror` commands. Tests first.
2. PC: mirror window (GStreamer `appsrc ! h264parse ! decodebin ! videoconvert ! gtk4paintablesink`), mouse and keyboard; Apps tab and the side-panel Screen action use it when the phone app is connected.
3. Phone: `Mirror.kt` pure helpers (packet header, scaled size, normalized → pixel) with JVM tests; `MirrorActivity` (consent), `MirrorService` (projection, encoder, video connection), `RealinkAccessibility`, apps list and open; checklist rows.
4. End to end on the S20.
