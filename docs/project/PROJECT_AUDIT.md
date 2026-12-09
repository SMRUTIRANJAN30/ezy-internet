# Project audit — Ezy Internet 1.2.0

## What the project is
A desktop download manager (Python 3.12 + PySide6) that uses **every internet connection at the same time** (Wi-Fi, Ethernet, phone USB tethering, hotspot) by binding each download stream to one network adapter. Torrents use libtorrent 2.x.

## Size
About 7,400 lines of Python in `ezy/`, plus browser extensions, installer and packaging scripts, and `tests/`.

## Honest strengths
- Speeds shown are **measured** byte counters, never estimates.
- Every visible switch has a real implementation; unavailable things are written as unavailable.
- Network settings of the computer are **never changed** (no route edits on Windows; on Linux the optional routing script is run only by the user).

## Honest limits
- Combining helps only when the server allows many connections (most download servers and torrents do). A single-stream connection (one video call) cannot be split without a relay server → BLOCKED.
- Two adapters that share one internet line (same public IP) cannot add speed; the app detects and says this.
- The Linux build was written for Linux but only tested on Windows in this session.

## Problems found and fixed in this round
- File chooser did not open (status was set after the request) → fixed.
- Light theme button icons used the dark-theme colour → fixed.
- Torrent "Videos" folder chosen from the wrong file → fixed.
- CLI printed nothing when its output was captured → fixed.
- A variable named `tr` hid the translate function in Settings (crash) → fixed.

See FEATURE_MATRIX.md for the status of every feature.
