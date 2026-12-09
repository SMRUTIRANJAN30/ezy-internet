# Progress

## 1.2.2 (2026-12-09)
Magnet links: Ezy now detects when clicked magnet links open in another app (e.g. BitTorrent Web) and offers
"Use Ezy for magnet links" (or "Not now"); when Windows locks the choice, it opens Default apps with instructions.
Clear torrent notices: waiting for your file choice, and "no one is sharing this torrent" after 3 minutes without peers.
The "Choose files" window always comes to the front and flashes the taskbar.

## 1.2.1 (2026-12-09)
Fixed: with one fast and one slow connection (e.g. Wi-Fi + weak phone tethering) the end of a download crawled at KB/s,
because pieces already started on the slow link could never be helped. Now a free fast stream takes over (or splits by
measured speed) the piece that would finish last; very slow links are kept to 2 streams; the download completes as soon
as all bytes have arrived. Real test: 140 MB, Wi-Fi + phone: stuck at 98% after 76 s before, done in 27 s after
(SHA-256 equal to kernel.org).
Added: detection of Windows' "minimize simultaneous connections" rule switching Wi-Fi off, with a "Keep Wi-Fi on" fix
(admin prompt, undo in Settings); calmer health states (hysteresis, changes must last ~6 s); an idle note under the speed.

## 1.2.0 (2026-12-09)
Added: auto-update (verified), torrent file chooser, watch while downloading, SHA-256 check, file-type folders, sleep/shutdown when done, queue order + priority, per-download speed limit, add many links, first-run guide, light theme, Hindi + Spanish, connection health (latency/jitter/loss/score), captive portal detection, routing strategies, backup-only + failover, Insights page (suggestions with reasons, events, history, export), SQLite history, token-protected API, command line, pieces-downloading-now table (piece, peer, app, connection), 13 automatic tests.
Built: `installer/Output/EzyInternet-Setup-1.2.0.exe`.

## 1.1.0
Per-connection names/colours/limits/budgets, slow mode, schedule, replace expired link, browser extensions, magnet registration, installer.

## 1.0.0
Multi-connection HTTP + torrent downloader, piece map per connection, live notices.
