# Windows compatibility
- Tested: Windows 11 Pro (this machine), Python 3.12, PySide6, libtorrent 2.x. Built exe + Inno Setup installer 1.2.0.
- Adapter binding: binds each socket to the adapter's IPv4 address; Windows then uses that adapter (weak host model works for the tested adapters). No admin rights needed. No route changes.
- Single instance: SO_EXCLUSIVEADDRUSE on 127.0.0.1:17780.
- Magnet / .torrent: registered per user (HKCU), no admin.
- Power actions: `rundll32 powrprof.dll,SetSuspendState` (sleep), `shutdown /h`, `shutdown /s /t 0`.
- Fonts: Segoe UI; Hindi uses Nirmala UI.
- Unsigned exe: SmartScreen may warn until it is code signed (BLOCKED: certificate).
- Windows 10: expected to work (same APIs) — not tested in this session.
