---
version: 1
slug: "in-java-io-github-realink-mainactivity-kt-42b78de4"
primary_target: "android/app/src/main/java/io/github/realink/MainActivity.kt"
related_targets: []
---

# Phone companion app (Android)

Scope: the companion app's screens: unpaired, pairing, home (status, next step, quick actions). Mode: Operate.
Audience: anyone with an Android phone and a Linux PC running the desktop app; sets up once, opens rarely.
Task: pair, see the link is alive, finish the one missing permission, send something to the PC.
Constraints: Material 3 behaviour (system Back, insets, 48 dp targets, sp type); no settings-list look (owner); no gradients (owner); glass look (owner); name not final.

## Direction contract
THESIS: The phone shows the link, not a settings page: one live connection on your own wallpaper and only the next thing to do. Refuses the permission-switch list.
OWN-WORLD: The user's wallpaper, blurred by the system, under dark or light frosted glass (28 dp corners, hairline border, brighter top edge); ink #F5F5F7 / #111114; one accent taken from the wallpaper (Material You), fallback #B9A7FF dark / #5B4CF0 light; status chips in tabular figures; line-drawn phone and PC at 1.5 dp.
STORY: The visitor sees which PC the phone is linked to and that it is alive, finishes the one step left, and leaves.
FIRST VIEWPORT: small caps app label left, PC initials avatar right; hero glass card: LINKED state with pulsing dot, PC name at 34 sp bold, phone-wire-PC drawing with a dot travelling the wire, chips (Wi-Fi, Encrypted, latency, battery); section "N steps left" with five progress bars; the next-step card with title, one-line reason and the primary action; finished steps as check chips; two glass actions: Send to PC, Paste to PC.
FORM: Quick-start sheet (numbered step, lifted current step), raised to premium glass on wallpaper; position 5 of the grounded list; seed:953be0c111951322.
FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
