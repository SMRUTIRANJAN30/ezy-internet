# Feature matrix — Ezy Internet 1.2.0

Status words: **WORKING** = implemented and tested · **NEEDS IMPROVEMENT** · **PARTIAL** · **NOT IMPLEMENTED** · **PLATFORM-SPECIFIC** · **BLOCKED** (needs something outside this app).

| Area | Feature | Status | How it was checked |
|---|---|---|---|
| Combining | HTTP/FTP download split across every connection (per-interface bound sockets) | WORKING | Real downloads from cdn.kernel.org, per-connection byte counters |
| Combining | Automatic stream count per connection (hill-climb, backs off on 429/503) | WORKING | 3→9 streams, 5.5→10 MB/s measured |
| Combining | Torrent peers spread over all connections (outgoing interfaces) | WORKING | Peers-per-connection table |
| Combining | True bonding of a *single* TCP flow (games, video calls, one-stream servers) | BLOCKED | Needs a relay server (VPS) on the internet; no fake numbers are shown |
| Health | Latency, jitter, packet loss, uptime, score per connection (TCP handshake probes bound to each link) | WORKING | Live: WiFi 92–200 ms, unit tests for the maths |
| Health | Captive portal (login page) detection; link not used until signed in | WORKING | generate_204 check |
| Routing | Strategies: Maximum speed / Reliability first / Save mobile data | WORKING | Unit tests |
| Routing | Backup-only role with automatic failover + events | WORKING | Unit test (backup takes over when others drop) |
| Routing | Per-app routing / kill switch | BLOCKED | Needs a Windows WFP driver (admin + signed driver) or Linux cgroup rules |
| Downloads | Queue order (top/up/down/bottom), priority high/normal/low | WORKING | Unit test |
| Downloads | Per-download speed limit | WORKING | 1500 KB/s cap → 1327 KB/s average |
| Downloads | Per-connection limit, daily/monthly data budget, slow mode, schedule | WORKING | Earlier real tests (799/800 KB/s, 293/300 KB/s) |
| Downloads | Add many links at once (paste a list / any text) | WORKING | Unit test of link finder |
| Downloads | Auto folders by file type | WORKING | Unit + real test (Archives, Videos) |
| Downloads | Disk-space check before and during download | WORKING | free_space unit test |
| Downloads | Expired link → "Replace link", progress kept | WORKING | Earlier test |
| Files | SHA-256 after download, compare with publisher value, `#sha256=` in link | WORKING | Hash equal to independent calculation; match/mismatch tested |
| Torrent | Choose files before download starts | WORKING | Real magnet, dialog screenshot |
| Torrent | Watch while downloading (sequential + deadline on first/last pieces, Play button) | WORKING | Real magnet, stream status reported |
| Torrent | Total pieces, pieces done/left, pieces downloading now with peer, client and connection | WORKING | Real magnet: 1,055 pieces, 279 in flight with peer/client |
| Torrent | Re-check pieces | WORKING | libtorrent force_recheck |
| When done | Sleep / hibernate / shut down after all downloads, 60 s cancel | WORKING | Dry-run mode (`EZY_DRY_POWER=1`); real power action not triggered in tests |
| Insights | Rule-based suggestions with written reasons, one-click apply | WORKING | Screenshot; rules are deterministic, no AI service |
| Insights | Events log, download history (SQLite), export report (no cookies/tokens) | WORKING | Unit test + report check |
| UI | Dark + light theme, English / हिन्दी / Español | WORKING | Screenshots of all three |
| UI | First-run guide (7 steps, can reopen in Settings) | WORKING | Screenshot |
| Updates | Auto-update from a manifest you host, HTTPS only, SHA-256 verified | WORKING (no public server yet) | Unit test incl. tampered file refused |
| API/CLI | Local API with token, CLI `--cli status/interfaces/downloads/add/pause/resume/slow/strategy/report` | WORKING | Tested against the built exe |
| Browser | Chrome/Edge/Brave/Firefox extension, magnet/.torrent registration | WORKING | Earlier tests |
| Integrations | qBittorrent / Transmission / Deluge remote control | NOT IMPLEMENTED | None installed here to test against |
| Integrations | Package-manager acceleration (winget/apt/pip) | NOT IMPLEMENTED | Would need proxy mode; signatures must never be bypassed |
| Packaging | Windows installer (Inno Setup) | WORKING | Built 1.2.0 |
| Packaging | Linux .deb / AppImage scripts | PLATFORM-SPECIFIC | Scripts written; not built on Linux in this session |
| Packaging | Code signing | BLOCKED | Needs a paid certificate |
