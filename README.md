<div align="center">

<img src="docs/img/logo.png" width="88" alt="Ezy Internet logo">

# Ezy Internet

**Use Wi-Fi, Ethernet and your phone's internet at the same time — for one download.**
Free, open-source download manager for Windows and Linux that shows which connection fetches every piece.

[![Latest release](https://img.shields.io/github/v/release/SMRUTIRANJAN30/ezy-internet?color=e8a23a&label=download)](https://github.com/SMRUTIRANJAN30/ezy-internet/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/SMRUTIRANJAN30/ezy-internet/total?color=e8a23a)](https://github.com/SMRUTIRANJAN30/ezy-internet/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-3a3a3a)](LICENSE)
[![Windows | Linux](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-3a3a3a)](#install)
[![Stars](https://img.shields.io/github/stars/SMRUTIRANJAN30/ezy-internet?style=social)](https://github.com/SMRUTIRANJAN30/ezy-internet/stargazers)

### [⬇ Download for Windows](https://github.com/SMRUTIRANJAN30/ezy-internet/releases/latest/download/EzyInternet-Setup-x64.exe) · [Website](https://smrutiranjan30.github.io/ezy-internet/) · [How it works](#what-it-does)

<img src="docs/img/dark_tor_pieces.png" width="860" alt="Ezy Internet: every piece of the file, coloured by the connection downloading it">

</div>

## Why

Your laptop often has two or three internet connections — home Wi-Fi, a cable, a phone over USB — but Windows
downloads over just one. Ezy Internet splits each file into pieces and fetches them over **all of them at once**,
then shows you, piece by piece, which connection did what. No VPN, no server in the middle, no account.

**Measured, not promised** (real runs on one home PC, cable + Wi-Fi + phone):

| Test | Result |
|---|---|
| 140 MB file over 3 connections | **11–12 s**, about **12 MB/s** average |
| Public Debian torrent, first 45 s | **568–701 MB**, peak **23.8 MB/s** (1.2.6 torrent boost, +35–50 % over 1.2.5) |
| Stuck connections in a 300 MB download | unfinished after 400 s without the rescue, **done in 194 s** with it |

Honest limits, shown in the app too: two connections from the **same router** are one internet line and can't
beat your plan; a torrent is never faster than the people sharing it.

## Highlights

- **Every connection at once** — Ethernet, Wi-Fi, USB/Bluetooth tethering, hotspots, mobile broadband; links that join mid-download are used straight away.
- **See everything** — live piece map coloured by connection, per-link speed, latency, jitter, loss and health.
- **Steady** — stuck connections are reconnected, failed pieces move to another network, slow pieces at the end are handed to faster links.
- **Torrents and magnets** — folder tree with per-file choice, watch-while-downloading, router port (UPnP) check.
- **Safe** — SHA-256 check, auto-update verified by checksum, nothing changed on your system without asking.
- **Yours** — no account, no telemetry, MIT licence. English · हिन्दी · Español.

<a id="install"></a>
## Install

- **Windows 10/11:** [EzyInternet-Setup-x64.exe](https://github.com/SMRUTIRANJAN30/ezy-internet/releases/latest/download/EzyInternet-Setup-x64.exe) (SmartScreen may warn because it isn't code-signed yet: *More info → Run anyway*).
- **Linux / from source:** see [Run](#run) below.

If Ezy Internet is useful to you, a ⭐ on GitHub helps other people find it.

## What it does

- **Combines connections.** Each file is split into pieces. Every active connection opens its own
  streams (4 per connection by default), bound to that adapter. Faster links take more pieces. Near the end,
  slow pieces are split and handed to idle links. If a link drops, its pieces move to the others, and a link
  that you plug in during a download joins in automatically.
- **Torrents and magnets.** Uses libtorrent with peer connections spread across all active links.
  Paste a magnet link, paste a `.torrent` URL, or open a `.torrent` file.
- **Shows each connection.** For every adapter you see its type (Ethernet, Wi-Fi, Mobile Hotspot,
  USB Tethering and so on), network name, IP, gateway, link speed, latency, live download and upload speed,
  its share of the total, and a per-link or combined speed test. The fastest link gets a badge.
- **Easy to use.** Paste a link and press Enter. You can also drag and drop. Copied links are detected,
  and you can pause, resume, re-order, retry and open files. Downloads continue after a restart.

## Download details (click any download)
- **What's happening now:** plain-language notes, updated live, about what combining is and isn't doing.
  Examples: the server refuses split downloads, only one connection is online, two connections share one
  internet line (same public IP), a network has no torrent peers, the torrent has too few seeds, a connection is adding almost nothing.
- **Which internet is downloading:** speed, total and share for each connection, plus peer count for torrents.
- **Piece map:** every piece of the file. Grey means done, dark means missing, and a coloured, pulsing square
  is being downloaded right now, in the colour of the connection fetching it.
- **Torrent files:** untick files to skip them. **Peers:** each peer's IP, app, speed, and which of your connections it uses.
- **Activity log:** for example, when a connection joins or drops, its pieces move to the others, or the final pieces are split.

## New in 1.2.0
- **Pieces downloading now:** total pieces and size, done / left, and a live table of each piece being fetched,
  with the peer, its app and which of your connections it uses (torrents), or the byte range and stream (web downloads).
  Hover any square of the piece map to see its piece numbers.
- **Torrents:** choose files before the download starts; **watch while downloading** (video downloaded in order, Play button).
- **File check:** SHA-256 after each download; paste the publisher's checksum to compare. Links ending in `#sha256=...` are checked automatically.
- **Folders by file type** (Videos, Music, Pictures, Documents, Archives, Programs, Disk images).
- **When everything finishes:** sleep, hibernate or shut down (60-second cancel).
- **Queue order and priority** (right-click), **speed limit per download**, **add many links** at once.
- **Connection health:** latency, jitter, packet loss, uptime and score for each connection; login-page (captive portal) detection.
- **Routing strategy:** Maximum speed, Reliability first or Save mobile data; any connection can be **backup only** (automatic failover).
- **Insights page:** suggestions with their reasons, events, download history and an exportable report.
- **Light theme, Hindi and Spanish**, a **first-run guide**, verified **auto-update**, and a **command line**:
  `EzyInternet.exe --cli status | interfaces | downloads | add URL | pause all | slow on | strategy max | report FILE`.
- Project documents (feature status, security, tests, roadmap) are in [`docs/project/`](docs/project/). Tests: `python -m pytest -q tests`.

## Control and limits
- **Automatic streams:** finds the best number of parallel streams for each connection. It adds 2 more while
  the speed keeps rising by 10% or more, steps back when it stops rising, and halves the count when a server
  answers "429 Too Many Requests". You can switch this off and set a fixed number in Settings.
- **Per-network settings** (gear icon on each connection card): rename it, pick its colour, set a
  **daily/monthly data limit** (when it is reached, that network stops being used and the others carry on), and set a
  **speed cap** (normal downloads). Data used by Ezy on each network is counted per day and per month.
- **Slow mode** (switch on the Downloads page or in the tray menu): one speed limit for everything, torrents included.
- **Schedule:** download only between two times, for example 01:00-07:00. Right-click a download and choose
  "Start now" to skip the wait.
- **Replace link:** when a link expires (HTTP 401/403/404/410), the app says so. Right-click the download,
  choose "Replace link…", and paste a fresh link. If the new link is the same file, the download continues
  where it stopped. A different file is refused, and nothing is lost.
- If a server drops connections from programs that claim to be a browser, the app retries with a plain
  download-manager identity.

## Browser extension and magnet links
- `browser_extension/chromium`: for Chrome, Edge, Brave and Opera. Open `chrome://extensions`, turn on Developer
  mode, click **Load unpacked**, and choose this folder.
- `browser_extension/firefox`: open `about:debugging` > This Firefox > Load Temporary Add-on, and pick its `manifest.json`.
- Right-click any link, then choose **Download with Ezy Internet**. Cookies and the referring page are passed on, so
  links that need you to be logged in still work. In the toolbar popup you can turn on "Catch all browser downloads".
- The extension talks to the app through `127.0.0.1:17780`. Only this computer can reach that address. Requests
  from ordinary web pages are refused.
- Settings > "Open magnet links and .torrent files" makes magnet clicks and .torrent double-clicks open in Ezy Internet.
  A second launch hands its link to the running window.

## Run

| | Windows | Linux |
|---|---|---|
| Ready-made app | `dist\EzyInternet\EzyInternet.exe` | `./build_linux.sh` then the app menu |
| From source | `run_windows.bat` | `./run_linux.sh` |
| Installer | `installer\Output\EzyInternet-Setup-1.2.6.exe` | `packaging/linux/build_deb.sh` or `build_appimage.sh` |
| Build yourself | `build_windows.bat` (also builds the installer if Inno Setup 6 is installed) | `./build_linux.sh` |

You need Python 3.10 or newer to run from source or to build.

### Linux: one-time routing step
By default Linux sends all traffic through one default route. To make each connection carry its own
traffic, run this once after connecting your networks:

```
sudo ./linux_multilink_routing.sh
```

## Getting the most speed
- Connect more than one network at the same time. For example: Ethernet + Wi-Fi + phone USB tethering.
- A laptop has a single Wi-Fi card, so it can join only one Wi-Fi network at a time. To use a phone hotspot
  *and* home Wi-Fi together, either use **USB tethering** for the phone or add a cheap USB Wi-Fi adapter.
- Combining only helps when the server allows partial downloads (most file hosts and CDNs do) and for
  torrents. A single video stream or a website still loads over one connection.

Settings and the download list are stored in `%APPDATA%\EzyInternet` on Windows and `~/.config/EzyInternet` on Linux.

## License
MIT — see [LICENSE](LICENSE). Free to use, change and share.
