# Security review
| Item | Protection |
|---|---|
| Local server | Listens on 127.0.0.1 only; exclusive port; Host header must be 127.0.0.1/localhost (stops DNS rebinding) |
| Browser → app | `/add` accepts only extension origins (chrome-extension, moz-extension) or no Origin; websites cannot add downloads |
| CLI API `/api/*` | Random 32-byte token in settings.json, Bearer header; any browser Origin refused (unit tested) |
| Updates | HTTPS manifest only, file SHA-256 must match before it runs; tampered file is deleted (unit tested) |
| Reports | No cookies, headers, tokens or file contents |
| Network config | Never modified automatically |
| Torrents | Pieces verified by libtorrent hashes |
| Files | `.ezpart` temp files; existing files never overwritten (name (1).ext) |
| Package managers | Not touched; signature checks are never bypassed |
Open items: code signing (BLOCKED), settings.json token is readable by the same Windows user (acceptable: same trust level).
