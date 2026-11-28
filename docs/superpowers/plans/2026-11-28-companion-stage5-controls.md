# Companion stage 5: do not disturb, ringer, media, signal Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** The four phone buttons and the status line in the side panel work through our own phone app, without adb or KDE Connect.

## Protocol
| Direction | type | fields |
|---|---|---|
| phone→PC | `status` | `dnd` bool, `ringer` 0 silent / 1 vibrate / 2 sound, `signal` {`bars` 0–4, `type`} or null, `media` {`title`, `artist`, `playing`} or null; after `hello.ok` and whenever a value changes |
| PC→phone | `dnd.set` | `on` bool |
| PC→phone | `ringer.set` | `mode` 0–2 |
| PC→phone | `media.action` | `action`: `PlayPause`, `Next`, `Previous` |

Phone side: do not disturb through the notification listener (`requestInterruptionFilter`), ringer through `AudioManager` (silent needs "Do not disturb access"), media through `MediaSessionManager` with the listener's access, signal through `TelephonyManager` (`READ_PHONE_STATE` for the network type).

## Tasks
1. PC: `Companion` keeps `status`; `dnd()`, `ringer()`, `signal()`, `media()`, `set_dnd()`, `set_ringer()`, `media_action()`. Bad values ignored. Tests first.
2. Side panel uses them when the phone app is connected; adb only as the fallback.
3. Phone: `PhoneStatus.kt` (read, change, watch), pure mapping helpers with JVM tests, checklist rows for phone state and DND access.
4. End to end on the S20.
