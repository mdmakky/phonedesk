# Companion stage 3: SMS, call history, contacts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Messages tab, call history and contact search work from our own phone app. KDE Connect and Bluetooth phonebook are used only when it is not connected. Call audio stays on Bluetooth.

## Protocol
| Direction | type | fields |
|---|---|---|
| PC→phone | `sms.conversations.request` | — |
| phone→PC | `sms.conversations` | `items`: newest message of each thread |
| PC→phone | `sms.thread.request` | `thread`, `count` (≤ 200) |
| phone→PC | `sms.thread` | `thread`, `items` |
| phone→PC | `sms.changed` | `items`: messages that arrived or changed since the last report |
| PC→phone | `sms.send` | `numbers` (list), `text` |
| phone→PC | `sms.sent` | `ok` bool, `reason` |
| PC→phone | `phonebook.request` | — |
| phone→PC | `phonebook` | `contacts` [{`name`, `numbers`}], `calls` [{`name`, `number`, `kind` Incoming/Outgoing/Missed, `date` ms}] (newest 300) |

Message object: `thread` int, `uid` int (negative for MMS), `body`, `numbers` list, `date` ms, `incoming` bool, `read` bool.

## Out of this stage
Sending pictures (MMS needs the default SMS app role or PDU building), picture previews in received MMS.

## Tasks
1. PC engine: `CompanionMessages` with the methods `MessagesPage` calls on the KDE engine; `Companion.phonebook()` returns `(contacts, history)` as phonebook `Entry` lists, waiting up to 20 s for the phone. Tests first.
2. Pages pick the companion engine when it is connected.
3. Phone: `Sms.kt` (read threads, thread history, send, observer), `Phonebook.kt` (contacts, call log), permissions in the checklist. Pure parsing helpers with JVM tests.
4. End to end on the S20.
