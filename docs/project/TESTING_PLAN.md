# Testing plan
## Automatic (run `python -m pytest -q tests`) — 13 tests, all pass
link parsing, many-link finder, token bucket rate, schedule (incl. past midnight), file-type folders, queue priority/move, strategies + backup failover, reliability strategy, health maths, SHA-256 + free space, SQLite history/events, updater (newer/older/http refused/tampered file), API token and Origin rules.

## Real-network checks done (this session)
- kernel.org download: folder Archives, 67 pieces of 2 MB, live piece rows, per-download limit, SHA-256 equal to an independent calculation.
- Big Buck Bunny magnet: file chooser, Videos folder, 1,055 pieces, in-flight pieces with peer + client + connection, streaming status.
- UI screenshots: every page in dark, light and Hindi, first-run guide, file chooser.
- Built exe: CLI status / interfaces / strategy / add / downloads / pause / report.

## Still to test by hand
- Two or more real connections at once (this machine had only Wi-Fi online).
- Real sleep / shutdown (only dry-run tested).
- Update install from a real hosted manifest.
- Linux build.
