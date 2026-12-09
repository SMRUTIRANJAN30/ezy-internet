"""Command-line control of a running Ezy Internet:

  EzyInternet --cli status            overall state
  EzyInternet --cli interfaces        every connection with measured health
  EzyInternet --cli downloads         download list
  EzyInternet --cli add URL [URL...]  add downloads
  EzyInternet --cli pause ID|all      pause      (resume works the same way)
  EzyInternet --cli slow on|off       slow mode
  EzyInternet --cli strategy max|reliable|save_mobile
  EzyInternet --cli report [FILE]     diagnostic report (prints, or saves to FILE)

(From source: python main.py --cli status)  It talks to the app over 127.0.0.1 using the token in settings.json.
"""

import json
import os
import sys
import urllib.error
import urllib.request

from .manager import CONFIG_DIR


def _conf():
    try:
        s = json.loads((CONFIG_DIR / "settings.json").read_text("utf-8"))
    except Exception:
        s = {}
    return int(s.get("api_port", 17780)), s.get("api_token", "")


def call(path, body=None):
    port, token = _conf()
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data,
                                 {"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


def _rate(b):
    return f"{b / 1e6:.2f} MB/s" if b >= 1e6 else f"{b / 1e3:.0f} KB/s"


def run(args):
    if not args or args[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    cmd, rest = args[0], args[1:]
    try:
        if cmd == "status":
            s = call("/api/status")
            print(f"{s['app']} {s['version']}  |  speed {_rate(s['total_speed_Bps'])}  |  "
                  f"{s['active_downloads']} downloading  |  strategy {s['strategy']}  |  slow mode {s['slow_mode']}")
            print("connections in use:", ", ".join(s["connections_in_use"]) or "none")
            if s["shared_lines"]:
                print("same internet line:", s["shared_lines"])
        elif cmd == "interfaces":
            for l in call("/api/interfaces")["interfaces"]:
                print(f"{l['name']:<28} {l['type']:<20} {l['status']:<13} {l['health']:<10} "
                      f"lat {_n(l['latency_ms'], ' ms')}  jit {_n(l['jitter_ms'], ' ms')}  loss {_n(l['loss_pct'], '%')}  "
                      f"-> {l['route']}")
        elif cmd == "downloads":
            for d in call("/api/downloads")["downloads"]:
                print(f"{d['id']}  {d['status']:<12} {d['progress']:>5}%  {_rate(d['speed_Bps']):>11}  {d['name']}")
        elif cmd == "add" and rest:
            call("/api/add", {"urls": rest})
            print(f"added {len(rest)}")
        elif cmd in ("pause", "resume") and rest:
            print(call(f"/api/{cmd}", {"ids": rest}))
        elif cmd == "slow" and rest and rest[0] in ("on", "off"):
            print(call("/api/slow", {"on": rest[0] == "on"}))
        elif cmd == "strategy" and rest:
            print(call("/api/strategy", {"strategy": rest[0]}))
        elif cmd == "report":
            rep = call("/api/report")["report"]
            if rest:
                open(rest[0], "w", encoding="utf-8").write(rep)
                print("saved", rest[0])
            else:
                print(rep)
        else:
            print(__doc__)
            return 2
    except urllib.error.HTTPError as e:
        print("Ezy Internet refused the request:", e.code, e.read().decode(errors="replace"))
        return 1
    except OSError:
        print("Ezy Internet is not running (start the app first).")
        return 1
    return 0


def _n(v, unit):
    return "-" if v is None else f"{v:.0f}{unit}"


def main(argv):
    if sys.platform.startswith("win") and sys.stdout is None:
        try:   # a windowed .exe has no sys.stdout
            import ctypes
            import msvcrt
            k32 = ctypes.windll.kernel32
            k32.GetStdHandle.restype = ctypes.c_void_p
            k32.GetFileType.argtypes = [ctypes.c_void_p]
            h = k32.GetStdHandle(-11)          # output redirected to a file or pipe? write there
            if h and h != ctypes.c_void_p(-1).value and k32.GetFileType(h) in (1, 3):     # disk file or pipe
                fd = msvcrt.open_osfhandle(h, os.O_WRONLY)
                sys.stdout = sys.stderr = open(fd, "w", encoding="utf-8", closefd=False)
            elif k32.AttachConsole(-1):        # otherwise borrow the console it was started from
                sys.stdout = open("CONOUT$", "w", encoding="utf-8")
                sys.stderr = sys.stdout
                print()
        except Exception:
            pass
    code = run(argv)
    try:
        sys.stdout.flush()
    except Exception:
        pass
    return code
