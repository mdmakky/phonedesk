# Companion stage 2: notifications Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Phone notifications reach the PC through our own app: list, reply, dismiss, clear all. KDE Connect is used only when the companion app is not connected.

**Spec:** `docs/superpowers/specs/2026-11-28-android-companion-design.md` (stage 2).

## Protocol
| Direction | type | fields |
|---|---|---|
| phone→PC | `notifications.all` | `items`: list of notification objects; sent after `hello.ok` and when access is granted |
| phone→PC | `notification.posted` | one notification object (new or updated, same `id` replaces) |
| phone→PC | `notification.removed` | `id` |
| phone→PC | `notifications.access` | `granted` bool |
| PC→phone | `notification.dismiss` | `id` |
| PC→phone | `notification.reply` | `id`, `text` |

Notification object: `id` (the Android key), `app` (label), `title`, `text`, `icon` (base64 PNG of the app icon, 48 px, may be empty), `dismissable` bool, `replyable` bool. Strings are cut to 4000 characters.

Forwarded: not ongoing, not a group summary, not from REA Link itself, has a title or text.

## Tasks
1. **PC engine** (`realink/engine/phone.py`, `tests/test_link_phone.py`): `Companion` keeps notifications per phone; `CompanionNotifications(companion)` has the same methods the side panel uses on the KDE engine: `list() -> list[Note]`, `dismiss(id)`, `reply(id, text)`, `clear()`, `on_change(cb)`. Icons are written once to `~/.cache/realink/notify-icons/<sha256>.png`. Bad items (missing id, wrong types, icon not base64 PNG) are skipped. Tests first.
2. **Side panel** uses `CompanionNotifications` when the companion is active, and shows "Notification access is off" from `notifications.access` instead of the adb check.
3. **Phone** (`NotificationBridge.kt`, `Notes.kt`, manifest, checklist row): a `NotificationListenerService` that forwards through the live link, answers dismiss and reply (fills the action's `RemoteInput`). Pure `Notes.forward(...)` filter and `Notes.toJson(...)` with JVM tests first.
4. **End to end** on the S20: post, reply, dismiss, clear all; record in `docs/manual-checks.md`.
