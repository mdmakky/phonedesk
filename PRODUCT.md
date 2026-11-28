# Product

<!-- impeccable:product-schema 1 -->

## Platform

android

## Users
Linux desktop users with an Android phone who want what Microsoft Phone Link gives Windows users. First user: the owner, Fedora GNOME PC with a Samsung Galaxy S20 5G (Android 13). The project will be open source, so the phone app must work on other Android phones and other Linux PCs, set up by people who have never seen it.

## Product Purpose
Use the phone from the PC: notifications, SMS, calls, contacts and call history, photos, files both ways, clipboard, phone controls (do not disturb, ringer, media), and screen mirroring with control. The phone app is the companion: install, pair once by QR code, allow permissions once, then it works in the background. People open it to pair, check the connection, fix a permission, or allow screen mirroring.

## Positioning
No account, no cloud, no Play Store dependency, no developer options or debugging. Phone and PC talk directly over the local Wi-Fi with an encrypted, pinned connection; call audio uses Bluetooth.

## Operating Context
Two apps: a GTK 4 / libadwaita desktop app whose layout follows the Windows Phone Link app (sizes read from its package with REA), and this Android companion (Kotlin, Jetpack Compose, min SDK 29, target SDK 35). The phone app is sideloaded as an APK; Samsung and recent Android versions require "Allow restricted settings" before notification and accessibility access.

## Capabilities and Constraints
- Android limits: screen mirroring needs the user's consent each time it starts; no separate window per phone app; background apps cannot read the clipboard; deleting media owned by other apps needs a confirmation on the phone.
- Permissions are many and sensitive (notifications including OTPs, SMS, contacts, call log, photos, phone state, do not disturb, accessibility for remote control); each must be explained plainly at the moment it is asked.
- The product name is PhoneDesk (chosen 2026-11-28; `phonedesk.com/.app/.io` are taken, `phonedesk.org` looked free; an unrelated GitHub project of the same name turns an Android phone into a Windows desk display). Internal ids stay `io.github.realink` so existing installs and pairings keep working.
- Open source license: MIT (chosen 2026-11-28); the bundled Inter font is SIL OFL 1.1.

## Brand Commitments
- Feel: smooth and premium; motion follows the installed `apple-design` skill (critically damped springs, immediate press feedback, interruptible, reduced-motion fallbacks).
- No Microsoft names, logos, icons or assets.

## Evidence on Hand
Owner-confirmed manual checks in `docs/manual-checks.md`. No users, testimonials or store listing exist; none may be invented.

## Product Principles
1. Set up once, then disappear: the phone app should rarely need opening.
2. Every permission earns its ask with one plain sentence about what it enables.
3. Privacy is structural: data goes only to the paired PC, never anywhere else.
4. Works on any Android phone a stranger brings, not only the owner's.

## Accessibility & Inclusion
Follow the phone's font size and reduced-motion settings; all controls reachable by TalkBack.
