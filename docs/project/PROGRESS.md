# Progress

## 1.2.6 (2026-12-10)
Torrent boost: faster peer discovery and connection set-up (connection_speed 100, torrent_connect_boost 80,
peer_connect_timeout 7 s, min_reconnect_time 30 s, max_failcount 2, unchoke_slots_limit 20, DHT announce every
5 min, announce to all trackers and tiers). Public Debian DVD torrent, 45 s, alternating runs:
old 374 / 518 MB (10 MB/s after 29 / 18 s), boost 568 / 701 MB (10 MB/s after 22 / 15 s).

## 1.2.5 (2026-12-10)
Steadier multi-connection downloads (ideas studied from the open-source Plexo scheduler, written for Ezy):
- Stuck-stream rescue: a stream under 10% of the normal speed of the SAME connection (median of its last 20
  finished pieces and of warmed-up siblings) for 3 s, or silent for 8 s while others receive, is reconnected;
  at most 3 fresh connections per piece. Never compares a phone link with Wi-Fi. Lab test with deliberately
  stuck connections, 300 MB: unfinished after 400 s without it, done in 194 s with it (SHA-256 equal).
- Avoid rule: a piece that got nothing over one connection goes to another one when possible.
- Calm stream count: start at 4, double while every stream receives data (max 16), halve the ceiling on
  429/503 refusals and raise it by one per quiet minute; no speed-chasing. Very slow links keep 2 streams.
- Real internet test, cable + Wi-Fi + phone, 140 MB: 11-12 s, 11.7-12.7 MB/s average.

## 1.2.4 (2026-12-09)
Same-line detection also compares the home router (gateway): with carrier NAT one line can show different public IPs
per adapter (e.g. Ethernet and Wi-Fi behind one router getting two different public IPs). Insights explains that such
connections cannot exceed the plan speed. New torrent port check: Ezy reads the router's UPnP / NAT-PMP answer and, when
the port stays closed, tells the user on torrent rows and in Insights how to turn UPnP on.
Fixed: switches (Slow mode and all others) jumped to the corner of their box when clicked: the animation used
the property name "pos", which is the widget's screen position in Qt. Renamed to "knob"; all 11 switches tested.
Removing an unfinished download now asks: "Remove and delete unfinished data" (default) or "Remove, keep data";
before, unfinished torrents left their partial files on disk. Finished downloads: "Remove from list" (default) or
"Remove and delete file". The uninstaller offers to delete the download list, settings and history for a fresh start
(never the downloaded files; silent uninstalls keep everything).

## 1.2.3 (2026-12-09)
Torrent files as a folder tree everywhere: the download details now show folders and sub-files (before: a flat list
of names) with tick boxes (a folder ticks everything inside), size, progress and priority (right-click: download
first / normal / low / skip; open file, show in folder). The "Choose files" window uses the same tree with search and
open/close all; small torrents open every folder. Torrent padding files (.pad) are hidden. Tested with a real local
seed: unticked folder was not downloaded, all ticked files complete.
Also in 1.2.3: a live piece strip on every download row (coloured by the connection fetching each part) and the
PIECES map moved to the top of the details; web pages and typeless links get real names (ezy-internet.html instead of
"download"); files under 1 MB use one fast connection instead of being split (a 38 KB page no longer waits on a slow
phone link); a popup asks once to "Keep Wi-Fi on" when Windows switches Wi-Fi off; Slow mode shows a clear warning on
active downloads; the .exe and the setup carry the app name and version (Task Manager, Properties, Apps list).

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
