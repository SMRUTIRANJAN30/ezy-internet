# Architecture

```
main.py            start, single instance hand-off, theme + language before UI, --cli
ezy/netinfo.py     find adapters (kind, IP, gateway, public IP), bind sockets to one adapter
ezy/health.py      per-adapter TCP-handshake probes → latency / jitter / loss / score / captive portal
ezy/manager.py     settings, queue, priorities, strategies, failover, limits, budgets, schedule, events, power
ezy/engine.py      HttpTask (split pieces over adapters, auto streams, hashing), TorrentTask (libtorrent),
                   TokenBucket limits, SHA-256, disk space
ezy/store.py       SQLite (WAL, schema versions): download history, events
ezy/api.py         127.0.0.1 server: /add for browser extension, token-protected /api/* for the CLI
ezy/cli.py         command line client
ezy/report.py      JSON/text diagnostics (no secrets)
ezy/updater.py     update manifest check, HTTPS only, SHA-256 verified install
ezy/i18n.py        translations (en, hi, es)
ezy/theme.py       dark/light palettes and Qt style sheet
ezy/pages.py       Downloads, Connections, Insights, Settings, dialogs
ezy/window.py      main window, sidebar, tray, first-run guide, update flow
ezy/widgets.py     speed graph, piece map, share bar, toggles
```

## Data flow of one HTTP download
1. `Manager.tick()` (every 0.5 s) picks queued tasks by priority/order and the schedule.
2. `active_links()` decides which adapters to use (strategy, backup role, health, budgets, captive portal) and records a reason for each.
3. `HttpTask` splits the file into pieces; each stream takes a piece and downloads it over one adapter's bound socket.
4. Bytes pass through token buckets (per adapter, per download, slow mode).
5. When finished: optional SHA-256, history row in SQLite, event, notification, "when done" check.

## Threads
UI thread only touches Qt. Downloads, health probes, hashing and the API run in worker threads; they reach the UI only through Qt signals (`Bridge`).
