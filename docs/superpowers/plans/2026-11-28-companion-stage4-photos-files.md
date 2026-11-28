# Companion stage 4: photos, files, clipboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Photos tab, sending files both ways and clipboard text work through our own phone app. KDE Connect stays only as the fallback.

## Protocol
| Direction | type | fields |
|---|---|---|
| PC→phone | `photos.request` | `count` (≤ 200) |
| phone→PC | `photos` | `items`: [{`id` int, `name`, `date` ms, `size`, `mime`}], newest first |
| PC→phone | `photo.thumb.request` / `photo.full.request` | `id` |
| phone→PC | `photo.thumb` / `photo.full` | `id`, `data` (base64 JPEG thumbnail 320 px, or the original bytes), or `error` |
| either | `file.begin` | `id` (random hex), `name`, `size` |
| either | `file.chunk` | `id`, `data` (base64, ≤ 512 KiB raw) |
| either | `file.end` | `id` |
| either | `clipboard` | `text` (≤ 1 MiB) |

Received files go to the receiver's Downloads folder. Names are reduced to a plain file name; an existing file is never overwritten (`name (1).ext`). A transfer whose bytes do not match `size` is deleted. Originals over 11 MiB are refused (their base64 would not fit a 16 MiB frame) for viewing on the PC (`error`).

Phone to PC: the phone's Share menu gets "REA Link": files are sent, plain text goes to the PC clipboard.

## Out of this stage
Deleting photos from the PC: Android asks the owner on the phone for every delete by another app, which a background service cannot show. The PC says to delete on the phone.

## Tasks
1. PC: `LinkServer.send` becomes safe for several threads; `Companion` waits for replies by type and id; `CompanionPhotos` (list, thumbnail file, full file, in a private cache); incoming files and clipboard; `CompanionFiles.send_files`, `send_clipboard`. Tests first, including a path-traversal name.
2. PC pages use the companion when it is connected.
3. Phone: `Photos.kt`, `Transfers.kt` (incoming and outgoing chunks, Downloads via MediaStore), `ShareActivity`, clipboard. Pure helpers with JVM tests (safe names, chunk ranges).
4. End to end on the S20.
