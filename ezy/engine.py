"""Download engines.

HttpTask  - splits a file into pieces and downloads them over *every* active
            connection at once (each connection gets its own worker sockets bound
            to it). Faster links automatically take more pieces, slow pieces are
            split and stolen at the end, and a dropped link hands its work over.
TorrentTask - libtorrent session whose peer connections are spread across all
            active connections (outgoing_interfaces).
"""

import hashlib
import os
import re
import shutil
import threading
import time
import uuid
import warnings
from collections import deque
from urllib.parse import unquote, urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPConnection

from . import netinfo

import socket as _socket
import urllib3.util.connection as _uc

# ---- dual-stack, per-connection socket creation -------------------------------------
# Each HTTP socket is pinned to one internet connection. Pools carry that connection's IPv4
# as source_address. When a server is reachable over IPv6, the same connection's IPv6 address
# is used instead. The family that worked is remembered per server, so later sockets skip a
# dead route (some servers are only reachable over one family from a given network).
_V6_FOR_V4 = {}
_GOOD = {}


def register_link(link):
    if link.ipv4:
        _V6_FOR_V4[link.ipv4] = tuple(link.ipv6)


def _create_connection(address, timeout=_socket._GLOBAL_DEFAULT_TIMEOUT, source_address=None, socket_options=None):
    host, port = address
    host = host.strip("[]")
    infos = _socket.getaddrinfo(host, port, 0, _socket.SOCK_STREAM)
    v4 = source_address[0] if source_address else None
    attempts = []
    for info in infos:
        if info[0] == _socket.AF_INET:
            attempts.append((info, v4))
    for info in infos:
        if info[0] == _socket.AF_INET6:
            if v4 is None:
                attempts.append((info, None))
            else:
                attempts += [(info, src) for src in _V6_FOR_V4.get(v4, ())]
    good = _GOOD.get((host, v4))
    if good:
        attempts.sort(key=lambda a: (a[0][4][0], a[1]) != good)
    numeric = isinstance(timeout, (int, float))
    err = None
    for n, ((af, st, proto, _, sa), src) in enumerate(attempts):
        sock = None
        try:
            sock = _socket.socket(af, st, proto)
            for opt in socket_options or ():
                sock.setsockopt(*opt)
            if numeric:
                sock.settimeout(min(timeout, 4.0) if n < len(attempts) - 1 else timeout)
            if src:
                sock.bind((src, 0))
            sock.connect(sa)
            if numeric:
                sock.settimeout(timeout)
            elif timeout is None:
                sock.settimeout(None)
            _GOOD[(host, v4)] = (sa[0], src)
            return sock
        except OSError as ex:
            err = ex
            if sock is not None:
                sock.close()
    raise err or OSError("could not connect to " + host)


_uc.create_connection = _create_connection

try:
    import libtorrent as lt
except Exception:  # pragma: no cover
    lt = None

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36 EzyInternet/1.0"
# Some servers (bot protection) drop connections that claim to be a browser but aren't one.
# If that happens we retry with an honest download-manager identity.
ALT_UA = "EzyInternet/1.0 (multi-connection download manager)"

QUEUED, CONNECTING, DOWNLOADING, PAUSED, DONE, FAILED, SEEDING, CHECKING, METADATA, CHOOSE = (
    "Queued", "Connecting", "Downloading", "Paused", "Completed", "Failed", "Seeding", "Checking", "Fetching metadata",
    "Choose files")
PRIORITIES = ("high", "normal", "low")
ACTIVE_STATES = (CONNECTING, DOWNLOADING, CHECKING, METADATA)
EXPIRED_CODES = (401, 403, 404, 410)
MEDIA_EXT = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v", ".wmv", ".flv", ".ts", ".mpg", ".mpeg",
             ".mp3", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wav"}
EXPIRED_MSG = ("The server now refuses this link (HTTP {code}) - it has probably expired. Right-click the download "
               "and choose 'Replace link', then paste a fresh link to the same file. Your progress is kept.")


class BoundAdapter(HTTPAdapter):
    def __init__(self, link, **kw):
        self.link = link
        super().__init__(**kw)

    def init_poolmanager(self, connections, maxsize, block=False, **kw):
        kw["source_address"] = (self.link.ipv4, 0)
        kw["socket_options"] = list(HTTPConnection.default_socket_options) + netinfo.socket_options(self.link)
        super().init_poolmanager(connections, maxsize, block, **kw)


def session_for(link):
    register_link(link)
    s = requests.Session()
    ad = BoundAdapter(link, pool_connections=2, pool_maxsize=4, max_retries=0)
    s.mount("http://", ad)
    s.mount("https://", ad)
    s.headers.update({"User-Agent": UA, "Accept-Encoding": "identity"})
    return s


def safe_name(name):
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name).strip(" .")
    return name[:200] or "download"


def unique_path(folder, name):
    base, ext = os.path.splitext(name)
    p, i = os.path.join(folder, name), 1
    while os.path.exists(p) or os.path.exists(p + ".ezpart"):
        p = os.path.join(folder, f"{base} ({i}){ext}")
        i += 1
    return p


def name_from_response(r, url):
    cd = r.headers.get("Content-Disposition", "")
    m = re.search(r"filename\*\s*=\s*[^']*''([^;]+)", cd) or re.search(r'filename\s*=\s*"?([^";]+)"?', cd)
    if m:
        return safe_name(unquote(m.group(1)))
    u = urlparse(r.url or url)
    n = unquote(os.path.basename(u.path.rstrip("/") if u.path.endswith("/") and u.path.strip("/") else u.path))
    if not n:                                    # "https://site.com/" -> name it after the site
        n = (u.hostname or "download").replace("www.", "", 1)
        n = n.rsplit(".", 1)[0] if n.count(".") >= 1 else n
    if u.path.endswith("/") or not os.path.splitext(n)[1]:
        ext = ext_for_type(r.headers.get("Content-Type", ""))
        if ext and not n.lower().endswith(ext):
            n += ext
    return safe_name(n)


_TYPE_EXT = {"text/html": ".html", "application/xhtml+xml": ".html", "text/plain": ".txt", "application/pdf": ".pdf",
             "application/json": ".json", "application/zip": ".zip", "image/jpeg": ".jpg", "image/png": ".png",
             "image/webp": ".webp", "image/gif": ".gif", "video/mp4": ".mp4", "audio/mpeg": ".mp3",
             "application/x-bittorrent": ".torrent", "text/csv": ".csv", "application/xml": ".xml", "text/xml": ".xml"}


def ext_for_type(ctype):
    """File extension for a Content-Type, or '' when unknown / generic binary."""
    t = (ctype or "").split(";")[0].strip().lower()
    if not t or t in ("application/octet-stream", "binary/octet-stream", "application/force-download"):
        return ""
    if t in _TYPE_EXT:
        return _TYPE_EXT[t]
    import mimetypes
    return mimetypes.guess_extension(t) or ""


class TokenBucket:
    """Blocks callers so that, together, they never pass more than `rate` bytes per second."""

    def __init__(self, rate=0):
        self.rate = 0.0
        self.tokens = 0.0
        self.t = time.monotonic()
        self.lock = threading.Lock()
        self.set_rate(rate)

    def set_rate(self, rate):
        rate = float(rate or 0)
        if rate != self.rate:
            with self.lock:
                self.rate = rate
                self.tokens = min(self.tokens, rate * 0.25)

    def take(self, n, stop=None):
        while self.rate > 0:
            with self.lock:
                now = time.monotonic()
                self.tokens = min(self.rate * 0.5, self.tokens + (now - self.t) * self.rate)
                self.t = now
                if self.tokens >= 0:
                    self.tokens -= n
                    return
                wait = -self.tokens / self.rate
            if stop is not None and stop.is_set():
                return
            time.sleep(min(wait, 0.25))


def free_space(folder):
    """Free bytes on the drive holding `folder` (walks up to an existing parent)."""
    f = os.path.abspath(folder)
    while f and not os.path.exists(f):
        parent = os.path.dirname(f)
        if parent == f:
            break
        f = parent
    try:
        return shutil.disk_usage(f).free
    except OSError:
        return None


def sha256_file(path, progress=None, stop=None):
    h = hashlib.sha256()
    size = os.path.getsize(path) or 1
    got = 0
    with open(path, "rb") as f:
        while True:
            b = f.read(4 * 1024 * 1024)
            if not b or (stop is not None and stop.is_set()):
                break
            h.update(b)
            got += len(b)
            if progress:
                progress(got / size)
    return h.hexdigest()


class Task:
    kind = "http"
    COMMON = ("priority", "order", "limit_kbs", "sha256", "expected_sha256", "verify", "finished", "category")

    def __init__(self, manager, tid=None):
        self.mgr = manager
        self.id = tid or uuid.uuid4().hex[:12]
        self.name = ""
        self.save_dir = ""
        self.path = ""
        self.total = 0
        self.done = 0
        self.status = QUEUED
        self.error = ""
        self.speed = 0.0
        self.up_speed = 0.0
        self.link_speed = {}         # link key -> bytes/s
        self.link_total = {}         # link key -> bytes
        self.added = time.time()
        self._last_done = 0
        self._last_link = {}
        self.log = deque(maxlen=80)  # (time, level, text) live activity for the user
        self._slow_since = {}
        self.force = False           # "Start now": ignore the download schedule
        self.held = False            # put back in the queue by the schedule
        self._usage_seen = {}        # link_total already counted towards data limits
        self.priority = "normal"     # high / normal / low (queue order and bandwidth share)
        self.order = self.added      # queue position: lower starts first
        self.limit_kbs = 0           # speed limit for this download only (0 = none)
        self.bucket = TokenBucket()
        self.sha256 = ""             # computed after the download finishes
        self.expected_sha256 = ""    # what the user (or the link) says it should be
        self.verify = ""             # "", "computing", "ok", "mismatch", "unknown", "torrent"
        self.verify_progress = 0.0
        self.finished = 0.0
        self.category = ""
        self.active_secs = 0.0       # time spent downloading (for average speed)
        self._start_done = None

    def common_dict(self):
        return {k: getattr(self, k) for k in self.COMMON}

    def load_common(self, d):
        for k in self.COMMON:
            if d.get(k) is not None:
                setattr(self, k, d[k])
        if self.verify == "computing":
            self.verify = ""
        self.set_limit(self.limit_kbs)

    def set_limit(self, kbs):
        self.limit_kbs = int(kbs or 0)
        self.bucket.set_rate(self.limit_kbs * 1024)

    @property
    def avg_speed(self):
        if self.active_secs < 1 or self._start_done is None:
            return 0.0
        return max(0, self.done - self._start_done) / self.active_secs

    def verify_with(self, expected):
        """Compare the finished file's SHA-256 with what the user expects."""
        self.expected_sha256 = (expected or "").strip().lower()
        if self.sha256 and self.expected_sha256:
            self.verify = "ok" if self.sha256 == self.expected_sha256 else "mismatch"
        self.mgr.save_soon()

    def compute_hash(self):
        if self.kind != "http" or not self.path or not os.path.isfile(self.path) or self.verify == "computing":
            return

        def work():
            self.verify, self.verify_progress = "computing", 0.0
            try:
                self.sha256 = sha256_file(self.path, lambda f: setattr(self, "verify_progress", f))
                if self.expected_sha256:
                    self.verify = "ok" if self.sha256 == self.expected_sha256 else "mismatch"
                    self._log("File check: SHA-256 matches - the file is not damaged." if self.verify == "ok" else
                              "File check FAILED: SHA-256 does not match the expected value. The file may be damaged "
                              "or different.", "good" if self.verify == "ok" else "bad")
                else:
                    self.verify = "unknown"
                    self._log("SHA-256 calculated. Paste the publisher's checksum to confirm the file is genuine.")
                self.mgr.on_hash(self)
            except OSError as ex:
                self.verify = ""
                self._log(f"Could not read the file to check it: {ex}", "bad")
            self.mgr.save_soon()
        threading.Thread(target=work, daemon=True).start()

    def hold(self):
        """Stop for now and go back to the queue (used by the schedule)."""
        self.pause()
        self.held = True
        self.status = QUEUED

    def _log(self, text, level="info"):
        if not self.log or self.log[-1][2] != text:
            self.log.append((time.time(), level, text))

    def _common_notices(self):
        """Live explanations of what combining is / isn't doing right now."""
        out = []
        if not self.active:
            return out
        nm = self.mgr.nm
        links = self.mgr.active_links()
        limited = [l for l in self.mgr.links() if l.limited and l.usable]
        if len(links) == 1:
            out.append(("info", f"Only 1 connection in use ({links[0].name}). There is nothing to combine yet: "
                                "plug in Ethernet or turn on phone USB tethering to add speed."))
        elif not links:
            out.append(("bad", "No usable internet connection - the download will continue when one comes back."))
        for l in limited:
            out.append(("warn", f"{l.name} is not used: {l.limited}. Change the limit on the Connections page."))
        if self.mgr.settings.get("slow_mode"):
            out.append(("warn" if self.status in ACTIVE_STATES else "info",
                        f"Slow mode is ON: all downloads together are limited to "
                        f"{self.mgr.settings.get('slow_kbs', 500)} KB/s. Switch off 'Slow mode' at the top for full speed."))
        for l in links:
            cap = self.mgr.pref(l.key).get("speed_kbs")
            if cap and self.kind == "http":
                out.append(("info", f"{l.name} is capped at {cap} KB/s by your speed limit."))
        for grp in self.mgr.shared_groups():
            used = [nm(k) for k in grp if k in self.link_speed or k in {l.key for l in links}]
            if len(used) > 1:
                out.append(("warn", f"{' and '.join(used)} use the same internet line (same public IP). "
                                    "Using both together will not add speed."))
        tot = sum(self.link_speed.values())
        now = time.time()
        if tot > 200 * 1024 and len(self.link_speed) > 1:
            for k, v in self.link_speed.items():
                if k in {l.key for l in links} and v < tot * 0.04:
                    self._slow_since.setdefault(k, now)
                    if now - self._slow_since[k] > 8:
                        out.append(("warn", f"{nm(k)} is adding almost nothing right now (slow, busy or heavily throttled)."))
                else:
                    self._slow_since.pop(k, None)
        return out

    def notices(self):
        return self._common_notices()

    # common sampling for speed / per-link speed
    def sample(self, dt):
        d = self.done - self._last_done
        self._last_done = self.done
        inst = max(d, 0) / dt
        self.speed = inst if self.status not in ACTIVE_STATES else self.speed * 0.55 + inst * 0.45
        if self.status in ACTIVE_STATES:
            if self._start_done is None:
                self._start_done = self.done
            self.active_secs += dt
        snap = dict(self.link_total)
        for k, v in snap.items():
            dv = max(0, v - self._last_link.get(k, 0)) / dt
            self.link_speed[k] = self.link_speed.get(k, 0) * 0.55 + dv * 0.45
        self._last_link = snap
        if self.status not in ACTIVE_STATES:
            self.speed = 0.0
            self.link_speed = {k: 0.0 for k in self.link_speed}

    @property
    def progress(self):
        return (self.done / self.total) if self.total else (1.0 if self.status == DONE else 0.0)

    @property
    def eta(self):
        if self.speed > 1 and self.total:
            return max(0, (self.total - self.done) / self.speed)
        return None

    @property
    def active(self):
        return self.status in ACTIVE_STATES


class HttpTask(Task):
    kind = "http"
    MIN_SPLIT = 128 * 1024       # never cut a piece into parts smaller than this
    CRAWL_RATIO = 0.1            # a stream under 10% of its siblings' usual speed on the same link is stuck
    CRAWL_FOR = 3.0              # ... for this long (seconds) after warming up
    WARM_SECS = 4.0              # speeds mean nothing during a connection's first seconds
    SILENT_SECS = 8.0            # nothing at all for this long while others receive: dead, not slow
    MAX_REFRESH = 3              # fresh connections per piece, at most
    SMALL_FILE = 1024 * 1024     # below this, splitting costs more (extra connection setups) than it saves
    WORTH_SECS = 2.0             # only help with a piece that needs longer than this to finish

    def __init__(self, manager, url, save_dir, tid=None, headers=None):
        super().__init__(manager, tid)
        self.headers = dict(headers or {})   # e.g. Cookie / Referer sent by the browser extension
        self.expired = False                 # server now refuses the link (probably expired)
        self.streams = {}                    # link key -> parallel streams running now
        self._ctl = {}                       # auto-streams controller per link
        self.url = url
        self.final_url = url
        self.save_dir = save_dir
        self.name = safe_name(unquote(os.path.basename(urlparse(url).path))) or url
        self.ranges = True
        self.pending = None          # list of [start, end] still to fetch
        self._active = {}
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._dead_links = set()
        self.links_used = set()
        self._active_link = {}       # worker id -> link key (which internet fetches which piece)
        self._steal_logged = False
        self._running = {}           # link key -> worker threads alive
        self._target = {}            # link key -> wanted worker count
        self._codes = {}             # link key -> last HTTP error status
        self._seg_start = {}         # worker id -> where its current piece started
        self._wstat = {}             # worker id -> [bytes on current piece, start time]
        self._resp = {}              # worker id -> its open HTTP response (closed to force a fresh connection)
        self._refresh = set()        # worker ids whose connection the watchdog closed on purpose
        self._wwin = {}              # worker id -> recent (time, bytes) samples, for its current speed
        self._slow_since = {}        # worker id -> when it started crawling next to faster siblings
        self._refreshed = {}         # piece end offset -> fresh connections already tried for it
        self._avoid = {}             # piece end offset -> link that got nothing from it last time
        self._wd_t = 0.0
        self._lhist = {}             # link -> speeds of its last finished pieces (median = its normal speed)
        self._answered = set()       # worker ids that have received data at least once
        self._fh = None              # shared file handle while a split download runs
        self._lrate = {}             # link key -> measured speed of ONE stream (bytes/s, smoothed)
        self.piece_size = 0
        m = re.search(r"#sha256=([0-9a-fA-F]{64})", url)
        if m:                        # links like https://host/file.iso#sha256=... carry their checksum
            self.expected_sha256 = m.group(1).lower()
            self.url = self.final_url = url.split("#")[0]

    # ---------------------------------------------------------------- live info
    def notices(self):
        out = []
        if self.active and self.status == DOWNLOADING and not self.ranges:
            out.append(("warn", "This server does not allow split downloads, so only ONE connection can be used "
                                "for this file. Other connections stay free for other downloads."))
        for k in sorted(self._dead_links):
            out.append(("bad", f"{self.mgr.nm(k)} kept failing with this server and was taken off this download."))
        out += self._common_notices()
        if self.active and self.status == DOWNLOADING and self.ranges and self.mgr.settings.get("auto_streams", True):
            parts = [f"{self.mgr.nm(k)} {n}" for k, n in sorted(self.streams.items()) if n]
            if parts:
                out.append(("info", "Auto streams: " + ", ".join(parts) + " parallel streams. They double while every "
                                    "stream receives data, and drop if the server refuses connections."))
        return out

    def piece_map(self, cells=600):
        """Byte map of the file: list of (done_fraction, link key fetching it or None)."""
        if not self.total:
            return []
        with self._lock:
            todo = [(s, e, None) for s, e in (self.pending or [])]
            todo += [(s[0], s[1], self._active_link.get(w)) for w, s in self._active.items() if s[0] <= s[1]]
            if self.pending is None and self.status != DONE:
                todo = [(self.done, self.total - 1, None)]
        cells = max(1, min(cells, self.total // 1024 or 1))
        size = self.total / cells
        miss = [0.0] * cells
        who = [None] * cells
        for s, e, k in todo:
            a, b = int(s / size), min(int(e / size), cells - 1)
            for c in range(a, b + 1):
                lo, hi = max(s, c * size), min(e + 1, (c + 1) * size)
                if hi > lo:
                    miss[c] += hi - lo
                    if k:
                        who[c] = k
        return [(max(0.0, 1 - miss[c] / size), who[c]) for c in range(cells)]

    def piece_rows(self):
        """Pieces being fetched right now: which part of the file, how far, over which connection."""
        ps = self.piece_size or 1
        rows = []
        with self._lock:
            for w, seg in self._active.items():
                st = self._seg_start.get(w, seg[0])
                if seg[0] > seg[1]:
                    continue
                rows.append({"piece": st // ps + 1, "start": st, "end": seg[1], "got": seg[0] - st,
                             "size": seg[1] - st + 1, "link": self._active_link.get(w) or "Other", "stream": w})
        rows.sort(key=lambda r: r["start"])
        total_pieces = -(-self.total // ps) if self.total and self.piece_size else 0
        return rows, total_pieces

    def cell_text(self, i, cells):
        if not self.total or not cells:
            return ""
        size = self.total / cells
        a, b = int(i * size), int((i + 1) * size) - 1
        return f"Bytes {a:,} - {b:,}"

    # ---------------------------------------------------------------- state
    def to_dict(self):
        with self._lock:
            pend = [list(r) for r in (self.pending or [])] + [[s[0], s[1]] for s in self._active.values() if s[0] <= s[1]]
        return {"kind": "http", "id": self.id, "url": self.url, "final_url": self.final_url, "name": self.name,
                "save_dir": self.save_dir, "path": self.path, "total": self.total, "done": self.done,
                "status": self.status if self.status in (DONE, FAILED, PAUSED) else QUEUED,
                "error": self.error, "pending": pend if self.pending is not None else None, "ranges": self.ranges,
                "added": self.added, "link_total": self.link_total, "headers": self.headers, "expired": self.expired,
                "piece_size": self.piece_size, **self.common_dict()}

    @classmethod
    def from_dict(cls, mgr, d):
        t = cls(mgr, d["url"], d["save_dir"], d["id"], headers=d.get("headers"))
        for k in ("final_url", "name", "path", "total", "done", "status", "error", "pending", "ranges", "added",
                  "link_total", "expired", "piece_size"):
            if k in d and d[k] is not None:
                setattr(t, k, d[k])
        t.load_common(d)
        if t.status == PAUSED and t.path and not os.path.exists(t.path + ".ezpart"):
            t.pending, t.done, t.link_total = None, 0, {}
        t._last_done = t.done
        t._last_link = dict(t.link_total)
        t._usage_seen = dict(t.link_total)
        return t

    # ---------------------------------------------------------------- control
    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self.error = ""
        self.held = False
        self._dead_links = set()
        self.status = CONNECTING
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def pause(self):
        if self.status in ACTIVE_STATES or self.status == QUEUED:
            self._stop.set()
            self.status = PAUSED

    def replace_url(self, url):
        """Swap in a fresh link for the same file (old one expired). Progress is kept if the size matches."""
        was = self.status
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
        self._old_url = (self.url, self.final_url)
        self.url = self.final_url = url
        self.expired = False
        self._replaced = True
        self._log("Link replaced with a new one; checking it is the same file...")
        self.status = PAUSED if was == PAUSED else QUEUED
        self.error = ""

    def remove(self, delete_file=False):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)
        if self.path:
            try:
                if os.path.exists(self.path + ".ezpart"):
                    os.remove(self.path + ".ezpart")
                if delete_file and os.path.exists(self.path):
                    os.remove(self.path)
            except OSError:
                pass

    # ---------------------------------------------------------------- run
    def _links(self):
        return [l for l in self.mgr.active_links() if l.key not in self._dead_links]

    def _session(self, link):
        s = session_for(link)
        if self.headers:
            s.headers.update(self.headers)
        if getattr(self, "_ua", None):
            s.headers["User-Agent"] = self._ua
        return s

    def _probe(self, links):
        last, code = None, 0
        for link in links:
            for ua in (None, ALT_UA):
                if ua and getattr(self, "_ua", None):
                    break
                try:
                    s = self._session(link)
                    if ua:
                        s.headers["User-Agent"] = ua
                    r = s.get(self.url, headers={"Range": "bytes=0-0"}, stream=True, timeout=(10, 20), allow_redirects=True)
                    r.close()
                    if r.status_code >= 400:
                        last, code = f"Server replied {r.status_code} {r.reason}", r.status_code
                        if r.status_code == 403:
                            continue        # may be bot protection: retry with the plain identity
                        break
                    if ua:
                        self._ua = ua
                        self._log("This server refuses browser-like requests; using a plain download-manager identity.")
                    return r
                except requests.exceptions.ConnectionError as ex:
                    last = str(ex).split("\n")[0][:160]
                    if not any(w in last for w in ("RemoteDisconnected", "aborted", "reset")):
                        break               # a real network problem, not a refusal
                except Exception as ex:
                    last = str(ex).split("\n")[0][:160]
                    break
        if code in EXPIRED_CODES and self.done:
            self.expired = True
            raise RuntimeError(EXPIRED_MSG.format(code=code))
        raise RuntimeError(last or "No connection could reach the server")

    def _run(self):
        try:
            links = self._links()
            if not links:
                netinfo_wait = time.time() + 8
                while not links and time.time() < netinfo_wait and not self._stop.is_set():
                    time.sleep(0.5)
                    links = self._links()
                if not links:
                    raise RuntimeError("No internet connection available")
            r = self._probe(links)
            if self._stop.is_set():
                return
            self.final_url = r.url or self.url
            total = 0
            if r.status_code == 206:
                m = re.search(r"/(\d+)\s*$", r.headers.get("Content-Range", ""))
                total = int(m.group(1)) if m else 0
                self.ranges = total > 0
            else:
                total = int(r.headers.get("Content-Length") or 0)
                self.ranges = False
            if not self.path:
                self.name = name_from_response(r, self.url)
                self.save_dir, self.category = self.mgr.category_dir(self.save_dir, self.name)
                os.makedirs(self.save_dir, exist_ok=True)
                self.path = unique_path(self.save_dir, self.name)
                self.name = os.path.basename(self.path)
                if self.category:
                    self._log(f"Saving to the {self.category} folder (sorted by file type).")
            part = self.path + ".ezpart"
            if getattr(self, "_replaced", False):
                self._replaced = False
                if self.total and total != self.total:
                    self.url, self.final_url = self._old_url
                    raise RuntimeError(f"The new link is a different file ({total:,} bytes, expected {self.total:,}). "
                                       "Old link kept; nothing was lost.")
                self._log("New link is the same file: continuing where it stopped.", "good")
            if self.pending is not None and (total != self.total or not os.path.exists(part)):
                self.pending, self.done, self.link_total = None, 0, {}
            self.total = total
            need = (total - self.done) if self.pending is not None and self.ranges else total
            free = free_space(self.save_dir)
            if total and free is not None and free < need + 20 * 1024 * 1024:
                raise RuntimeError(f"Not enough disk space: this file needs {need / 1e9:.2f} GB more, but only "
                                   f"{free / 1e9:.2f} GB is free. Free up space or change the download folder, then resume.")
            if self.ranges and total and total < self.SMALL_FILE and self.pending is None:
                self._log(f"Small file ({total / 1024:.0f} KB): one connection is quickest, no need to split it.")
                self._run_single(part, links)
            elif self.ranges:
                self._log(f"Server allows split downloads: the file is cut into pieces and every connection fetches pieces at the same time.")
                self._run_multi(part)
            else:
                self._log("Server does not allow split downloads: using only the fastest single connection.", "warn")
                self._run_single(part, links)
            if self._stop.is_set():
                return
            os.replace(part, self.path)
            self.pending = []
            self.status = DONE
            self.finished = time.time()
            tot = sum(self.link_total.values()) or 1
            self._log("Finished. Share per connection: " + ", ".join(
                f"{self.mgr.nm(k)} {v / tot * 100:.0f}%" for k, v in sorted(self.link_total.items(), key=lambda x: -x[1])), "good")
            self.mgr.notify_done(self)
            if self.mgr.settings.get("verify_after", True) or self.expected_sha256:
                self.compute_hash()
        except Exception as ex:
            if not self._stop.is_set():
                self.error = str(ex)[:200]
                self.status = FAILED
                self._log("Stopped: " + self.error, "bad")
        finally:
            self.mgr.save_soon()

    def _run_single(self, part, links):
        self.done, self.link_total = 0, {}
        # fastest link: measured per-stream speed if known, else the quickest to answer
        link = max(links, key=lambda l: (self._lrate.get(l.key, 0), -(l.latency or 9999)))
        self.links_used = {link.key}
        self._log(f"Downloading over {link.name} only.")
        s = self._session(link)
        with s.get(self.final_url, stream=True, timeout=(10, 30)) as r, open(part, "wb") as f:
            r.raise_for_status()
            self.status = DOWNLOADING
            for chunk in r.iter_content(131072):
                if self._stop.is_set():
                    return
                f.write(chunk)
                self.done += len(chunk)
                self.link_total[link.key] = self.link_total.get(link.key, 0) + len(chunk)
                self.mgr.throttle(link.key, len(chunk), self._stop, self)
        if not self.total:
            self.total = self.done

    def _run_multi(self, part):
        if self.pending is None:
            with open(part, "wb") as f:
                f.truncate(self.total)
            piece = 4 * 1024 * 1024 if self.total > 256 * 1024 * 1024 else max(256 * 1024, min(2 * 1024 * 1024, self.total // 16 or 1))
            self.piece_size = piece
            self.pending = [[s, min(s + piece, self.total) - 1] for s in range(0, self.total, piece)]
            self.done = 0
        self._active = {}
        self._fh = open(part, "r+b")          # one shared handle: writes happen under the lock
        try:
            self._multi_loop(part)
        finally:
            with self._lock:
                fh, self._fh = self._fh, None
            fh.close()                         # slow streams still waiting on the network just stop writing
        if not self._stop.is_set() and self.done < self.total:
            raise RuntimeError("Download incomplete")

    def _multi_loop(self, part):
        self.status = DOWNLOADING
        workers = {}
        wid = 0
        present = set()
        nm = self.mgr.nm
        self._ctl = {}
        while not self._stop.is_set():
            auto = self.mgr.settings.get("auto_streams", True)
            manual = max(1, int(self.mgr.settings.get("connections_per_link", 4)))
            now_links = self._links()
            keys = {l.key for l in now_links}
            if not present and keys:
                self._log(f"Using {len(keys)} connection{'s' if len(keys) != 1 else ''}: "
                          f"{', '.join(nm(k) for k in sorted(keys))}.", "good")
            else:
                for k in keys - present:
                    self._log(f"{nm(k)} joined: now downloading over {len(keys)} connections together.", "good")
            for k in present - keys:
                why = next((l.limited for l in self.mgr.links() if l.key == k and l.limited), "")
                self._log(f"{nm(k)} stopped ({why}): its unfinished pieces moved to the other connections." if why else
                          f"{nm(k)} is gone (disconnected or switched off): its unfinished pieces moved to the other connections.",
                          "warn")
            present = keys
            for link in now_links:
                per_link = self._auto_tune(link.key) if auto else manual
                if self.priority == "low" and self.mgr.busy_with_higher(self):
                    per_link = 1         # low priority: leave the bandwidth to more important downloads
                self._target[link.key] = per_link
                alive = [t for (k, _), t in workers.items() if k == link.key and t.is_alive()]
                self.streams[link.key] = len(alive)
                for _ in range(per_link - len(alive)):
                    with self._lock:
                        if not self.pending and not self._stealable():
                            break
                    wid += 1
                    th = threading.Thread(target=self._worker, args=(link, wid, part), daemon=True)
                    workers[(link.key, wid)] = th
                    self.links_used.add(link.key)
                    th.start()
            with self._lock:
                left = bool(self.pending) or any(sg[0] <= sg[1] for sg in self._active.values())
            if not left and self.done >= self.total:
                break                          # every byte is here: don't wait for stalled streams
            if not any(t.is_alive() for t in workers.values()):
                with self._lock:
                    left = bool(self.pending)
                if left and not self._links():
                    if self._codes and all(c in EXPIRED_CODES for c in self._codes.values()):
                        self.expired = True
                        raise RuntimeError(EXPIRED_MSG.format(code=list(self._codes.values())[0]))
                    raise RuntimeError("All connections dropped - press resume to continue")
            self._watchdog()
            time.sleep(0.4)
        deadline = time.time() + 2
        for t in workers.values():
            t.join(timeout=max(0.0, deadline - time.time()))
        self.streams = {}

    def _auto_tune(self, key):
        """Streams per connection, calm on purpose (no chasing of noisy speed numbers):
        start with 4; double once every stream on it is receiving data, up to 16; a server that refuses
        connections (429 / 503) halves the ceiling, which then rises by one each minute without refusals.
        A connection far slower than the others keeps 2 streams (its pieces move to faster ones near the end)."""
        now = time.time()
        c = self._ctl.get(key)
        if c is None:
            c = self._ctl[key] = {"n": 4, "cap": 16, "t": now + 2, "rec": 0.0, "slow": False}
        if now < c["t"]:
            return min(c["n"], 2) if c["slow"] else c["n"]
        c["t"] = now + 2
        if c["cap"] < 16 and c["rec"] and now >= c["rec"]:
            c["cap"] += 1
            c["rec"] = now + 60 if c["cap"] < 16 else 0.0
        top = max(self.link_speed.values(), default=0)
        sp = self.link_speed.get(key, 0)
        slow = top > 1e6 and 0 < sp < top * 0.05
        if slow and not c["slow"] and c["n"] > 2:
            self._log(f"{self.mgr.nm(key)} is far slower than your other connections: kept to 2 streams, "
                      "and its pieces are handed to faster connections near the end.")
        c["slow"] = slow
        if slow:
            return 2
        with self._lock:
            mine = [w for w, k in self._active_link.items() if k == key and w in self._wstat]
            heard = sum(1 for w in mine if w in self._answered)
        limited = self.mgr.pref(key).get("speed_kbs") or self.mgr.settings.get("slow_mode")
        if not limited and len(mine) >= c["n"] and heard >= c["n"] and c["n"] < c["cap"]:
            c["n"] = min(c["cap"], c["n"] * 2)
        c["n"] = min(c["n"], c["cap"])
        return c["n"]

    def _refused(self, key):
        """The server turned a stream away (too many connections): halve this connection's ceiling."""
        c = self._ctl.get(key)
        if c:
            c["cap"] = max(1, c["n"] // 2)
            c["n"] = c["cap"]
            c["rec"] = time.time() + 60

    def _too_many(self, key):
        """True if this connection runs more streams than its target (this worker should stop)."""
        with self._lock:
            if self._running.get(key, 0) > self._target.get(key, 99):
                self._running[key] -= 1      # counted off here, so only the extra workers leave
                return True
        return False

    def _stream_rate(self, key):
        """Speed one stream of this connection reaches (bytes/s); 0 if not measured yet."""
        r = self._lrate.get(key, 0.0)
        if not r:
            n = max(1, self._running.get(key, 0))
            r = self.link_speed.get(key, 0.0) / n
        return r

    def _wid_rate(self, wid):
        st = self._wstat.get(wid)
        if not st:
            return 0.0
        el = time.time() - st[1]
        if el < 1.5:                 # just started: use the usual speed of its connection instead
            return self._stream_rate(self._active_link.get(wid))
        return st[0] / el

    def _pick_victim(self, thief_wid, thief_key):
        """End-game. Find the piece that will finish LAST and decide how much of it the asking stream
        should take: all of it (take-over) when the asker is much faster, else a speed-weighted part.
        Returns (segment, cut) - the asker fetches [cut, segment end] - or None. Call with the lock held."""
        mine = self._stream_rate(thief_key)
        best = None
        for wid, seg in self._active.items():
            if wid == thief_wid:
                continue
            left = seg[1] - seg[0] + 1
            if left <= 0:
                continue
            vr = self._wid_rate(wid)
            eta = left / max(vr, 1.0)
            if best is None or eta > best[0]:
                best = (eta, seg, vr, left)
        if best is None:
            return None
        eta, seg, vr, left = best
        if eta < self.WORTH_SECS:
            return None
        if vr and mine and mine <= vr * 4 and left >= 2 * self.MIN_SPLIT:
            share = mine / (mine + vr)           # similar speeds: split so both parts end together
            take = max(self.MIN_SPLIT, int(left * share))
            if left - take >= self.MIN_SPLIT:
                return seg, seg[1] - take + 1
        if mine and left / mine >= eta:          # a take-over only helps if the asker is quicker
            return None
        return seg, seg[0]                       # take the whole rest (the slow stream stops)

    def _stealable(self):
        """Is any running piece slow enough that another stream should help? (lock held)"""
        return any(seg[1] >= seg[0] and (seg[1] - seg[0] + 1) / max(self._wid_rate(w), 1.0) > self.WORTH_SECS
                   for w, seg in self._active.items())

    def _watchdog(self):
        """Rescue single stuck TCP streams. A stream can crawl (lost packets collapsed its window, a bad
        server node or route) while its siblings on the same connection run fine; a fresh connection
        usually lands somewhere healthy. Only relative thresholds: nothing here assumes how fast a
        network ought to be, so a slow phone link is compared with itself, never with Wi-Fi."""
        now = time.time()
        if now - self._wd_t < 1.0:
            return
        self._wd_t = now
        close = []
        with self._lock:
            rates, by_link = {}, {}
            anyone_receiving = False
            for wid, st in self._wstat.items():
                win = self._wwin.setdefault(wid, deque(maxlen=12))
                win.append((now, st[0]))
                while len(win) > 2 and now - win[0][0] > 4.5:
                    win.popleft()
                if now - st[1] < 1.0 or len(win) < 2:
                    continue
                dt = win[-1][0] - win[0][0]
                r = (win[-1][1] - win[0][1]) / dt if dt > 0 else 0.0
                rates[wid] = r
                if r > 0:
                    anyone_receiving = True
                by_link.setdefault(self._active_link.get(wid), []).append(wid)
            for key, wids in by_link.items():
                for wid in wids:
                    st, seg = self._wstat.get(wid), self._active.get(wid)
                    if not st or not seg or wid in self._refresh or seg[0] > seg[1]:
                        continue
                    age = now - st[1]
                    if self._refreshed.get(seg[1], 0) >= self.MAX_REFRESH:
                        continue
                    why = None
                    win = self._wwin.get(wid)
                    quiet = win and len(win) >= 2 and win[-1][1] == win[0][1] and now - win[0][0] >= 4
                    if age >= self.SILENT_SECS and quiet and st[0] == 0 and anyone_receiving:
                        why = "silent"
                    elif age >= self.WARM_SECS:
                        # reference: siblings on the SAME connection that have run a while, plus the speed
                        # its streams reached on recently finished pieces (fast streams finish pieces too
                        # quickly to ever look "warm")
                        ref = [rates[w] for w in wids if w != wid and w in rates and
                               now - self._wstat[w][1] >= self.WARM_SECS]
                        hist = sorted(self._lhist.get(key, ()))
                        if hist:                   # median: a few stuck pieces can't drag "normal" down
                            ref.append(hist[len(hist) // 2])
                        elif self._lrate.get(key):
                            ref.append(self._lrate[key])
                        ref.sort()
                        med = ref[len(ref) // 2] if ref else 0
                        if med > 32 * 1024 and rates.get(wid, 0) < med * self.CRAWL_RATIO:
                            self._slow_since.setdefault(wid, now)
                            if now - self._slow_since[wid] >= self.CRAWL_FOR:
                                why = "crawl"
                        else:
                            self._slow_since.pop(wid, None)
                    if why:
                        self._refresh.add(wid)
                        self._refreshed[seg[1]] = self._refreshed.get(seg[1], 0) + 1
                        self._slow_since.pop(wid, None)
                        r = self._resp.get(wid)
                        if r is not None:
                            close.append((r, wid, key, why))
        for r, wid, key, why in close:
            self.refreshes = getattr(self, "refreshes", 0) + 1
            if self.refreshes <= 3:
                self._log(f"A stream on {self.mgr.nm(key)} " + ("got stuck at a crawl while the others ran fine"
                          if why == "crawl" else "stopped receiving") + ": reconnected it (a fresh connection usually "
                          "takes a healthy route).")
            try:
                r.close()             # the worker's read ends; its piece goes back and is fetched again
            except Exception:
                pass

    def _take(self, wid, key=None):
        several = len(self._links()) > 1 if self._avoid else False
        with self._lock:
            self._active_link[wid] = key
            if self.pending:
                # a piece that got nothing over this connection last time goes to another one, if any is on
                i = 0
                if self._avoid and several:
                    i = next((j for j, sg in enumerate(self.pending) if self._avoid.get(sg[1]) != key), 0)
                seg = self.pending.pop(i)
            else:
                pick = self._pick_victim(wid, key)
                if not pick:
                    return None
                victim, cut = pick
                seg = [cut, victim[1]]
                victim[1] = cut - 1                 # the other stream stops at the cut
                if not self._steal_logged:
                    self._steal_logged = True
                    self._log("Final stretch: pieces stuck on a slower connection are handed to a faster one, "
                              "so the end of the download does not crawl.")
            self._active[wid] = seg
            self._seg_start[wid] = seg[0]
            self._wstat[wid] = [0, time.time()]
            return seg

    def _worker(self, link, wid, part):
        with self._lock:
            self._running[link.key] = self._running.get(link.key, 0) + 1
        res = None
        try:
            res = self._worker_loop(link, wid, part)
        finally:
            if res != "excess":
                with self._lock:
                    self._running[link.key] = max(0, self._running.get(link.key, 0) - 1)

    def _worker_loop(self, link, wid, part):
        sess = self._session(link)
        fails = 0
        if True:
            while not self._stop.is_set() and self._fh is not None:
                if link.key in self._dead_links or link.key not in {l.key for l in self.mgr.active_links()}:
                    return
                if self._too_many(link.key):
                    return "excess"
                seg = self._take(wid, link.key)
                if seg is None:
                    return
                try:
                    hdr = {"Range": f"bytes={seg[0]}-{seg[1]}"}
                    with sess.get(self.final_url, headers=hdr, stream=True, timeout=(8, 20)) as r:
                        if r.status_code != 206:
                            self._codes[link.key] = r.status_code
                            if r.status_code in (429, 503):
                                self._refused(link.key)       # server says "too many": fewer streams
                            raise IOError(f"range refused ({r.status_code})")
                        self._codes.pop(link.key, None)
                        with self._lock:
                            self._resp[wid] = r
                        for data in r.iter_content(65536):
                            if self._stop.is_set():
                                break
                            with self._lock:
                                fh = self._fh
                                n = min(len(data), seg[1] - seg[0] + 1)   # part may have been handed over
                                if fh is None or n <= 0:
                                    break
                                fh.seek(seg[0])
                                fh.write(data[:n] if n < len(data) else data)
                                seg[0] += n
                                self.done += n
                                self.link_total[link.key] = self.link_total.get(link.key, 0) + n
                                st = self._wstat.get(wid)
                                if st:
                                    st[0] += n
                                self._answered.add(wid)
                            self.mgr.throttle(link.key, n, self._stop, self)
                            if seg[0] > seg[1]:
                                break
                    fails = 0
                except Exception:
                    if wid not in self._refresh:          # closed on purpose by the watchdog: not a failure
                        fails += 1
                finally:
                    with self._lock:
                        self._resp.pop(wid, None)
                        self._refresh.discard(wid)
                        self._wwin.pop(wid, None)
                        self._slow_since.pop(wid, None)
                        self._active.pop(wid, None)
                        st = self._wstat.pop(wid, None)
                        if st is not None and st[0] == 0 and seg[0] <= seg[1] and not self._stop.is_set():
                            self._avoid[seg[1]] = link.key          # nothing came over this link for this piece
                        elif st and st[0] > 0:
                            self._avoid.pop(seg[1], None)
                        if st and st[0] >= 64 * 1024:
                            el = max(0.2, time.time() - st[1])
                            r = st[0] / el
                            old = self._lrate.get(link.key)
                            self._lrate[link.key] = r if not old else old * 0.6 + r * 0.4
                            self._lhist.setdefault(link.key, deque(maxlen=20)).append(r)
                        if seg[0] <= seg[1]:
                            self.pending.insert(0, [seg[0], seg[1]])
                if fails >= 6:
                    self._dead_links.add(link.key)
                    self._log(f"{self.mgr.nm(link.key)} keeps failing with this server: removed from this download, "
                              "others continue.", "bad")
                    return
                if fails:
                    self._stop.wait(min(2 ** fails, 10))


# Faster peer discovery and connection set-up. Measured with a public torrent (see PROGRESS.md):
# the gain is in how fast a torrent reaches full speed; the top speed is still set by the line and the peers.
TORRENT_BOOST = {
    "connection_speed": 100,          # new peer connection attempts per second (default 30)
    "torrent_connect_boost": 80,      # peers tried at once when a torrent starts (default 30)
    "peer_connect_timeout": 7,        # give up sooner on peers that never answer (default 15 s)
    "min_reconnect_time": 30,         # try a dropped peer again sooner (default 60 s)
    "max_failcount": 2,               # forget peers that keep failing (default 3)
    "unchoke_slots_limit": 20,        # upload to more peers: they upload back (default 8)
    "dht_announce_interval": 300,     # ask the DHT for new peers every 5 min (default 15)
    "announce_to_all_trackers": True, # all trackers at once, not one by one
    "announce_to_all_tiers": True,
    "max_peerlist_size": 4000,
}


class TorrentEngine:
    def __init__(self, settings):
        self.ses = None
        self.error = ""
        if lt is None:
            self.error = "libtorrent is not installed (pip install libtorrent)"
            return
        port = int(settings.get("torrent_port", 6881))
        try:
            self.ses = lt.session({
                "listen_interfaces": f"0.0.0.0:{port},[::]:{port}",
                "user_agent": "EzyInternet/1.0 libtorrent/" + lt.__version__,
                "enable_dht": True, "enable_lsd": True, "enable_upnp": True, "enable_natpmp": True,
                "connections_limit": 800, "active_downloads": 8, "active_seeds": 8, "active_limit": 16,
                "alert_mask": int(lt.alert.category_t.port_mapping_notification),
            })
            if not os.environ.get("EZY_TORRENT_DEFAULTS"):
                self.ses.apply_settings(TORRENT_BOOST)
            for r in ("router.bittorrent.com:6881", "dht.transmissionbt.com:6881", "router.utorrent.com:6881"):
                h, p = r.split(":")
                try:
                    self.ses.add_dht_node((h, int(p)))
                except Exception:
                    pass
        except Exception as ex:
            self.error = str(ex)
            self.ses = None
        self._ifaces = None
        self.port = port
        self.port_open = None         # None = not known yet, True = router opened it, False = router refused / no UPnP
        self.port_note = ""
        self._pm_ok, self._pm_err, self._pm_t0 = set(), [], time.time()

    def port_state(self):
        """Did the router open the torrent port (UPnP / NAT-PMP)? Without it only outgoing peer connections work,
        so torrents find fewer peers. Returns (open: True/False/None, explanation)."""
        if not self.ses:
            return None, ""
        try:
            for a in self.ses.pop_alerts():
                n = type(a).__name__
                if n == "portmap_alert":
                    self._pm_ok.add(getattr(a, "external_port", 0))
                elif n == "portmap_error_alert":
                    self._pm_err.append(a.message())
        except Exception:
            pass
        if self._pm_ok:
            self.port_open, self.port_note = True, f"Your router opened port {self.port} for torrents (UPnP)."
        elif self._pm_err or time.time() - self._pm_t0 > 60:
            self.port_open = False
            self.port_note = (f"Your router did not open port {self.port} for torrents (UPnP / NAT-PMP is off or not "
                              "supported). Other people cannot connect to you, so torrents find fewer peers.")
        return self.port_open, self.port_note

    def set_rate_limit(self, bps):
        if self.ses:
            try:
                self.ses.apply_settings({"download_rate_limit": int(bps)})
            except Exception:
                pass

    def set_links(self, links):
        if not self.ses:
            return
        ifs = ",".join([l.ipv4 for l in links if l.ipv4] + [a for l in links for a in l.ipv6[:1]])
        if ifs != self._ifaces:
            self._ifaces = ifs
            try:
                self.ses.apply_settings({"outgoing_interfaces": ifs})
            except Exception:
                pass


class TorrentTask(Task):
    kind = "torrent"

    def __init__(self, manager, source, save_dir, tid=None):
        super().__init__(manager, tid)
        self.source = source          # magnet URI or path to .torrent
        self.save_dir = save_dir
        self.name = "Torrent"
        self.handle = None
        self.peers = 0
        self.seeds = 0
        self.uploaded = 0
        self.want_paused = False
        m = re.search(r"[?&]dn=([^&]+)", source)
        if m:
            self.name = unquote(m.group(1).replace("+", " "))
        elif source.lower().endswith(".torrent"):
            self.name = os.path.basename(source)[:-8]
        self.link_total = {}
        self.peers_by_link = {}      # link key -> connected peers
        self.file_prios = None       # saved file selection (list of 0/4)
        self._prios_applied = False
        self._peer_cache = []
        self._last_state = None
        self._seen_links = set()
        self.need_choice = bool(manager.settings.get("ask_files", True))   # let the user pick files first
        self.stream = False          # download in order so a video can be watched while it downloads
        self._placed = False         # category folder decided
        self._choice_sent = False
        self._disk_warned = False

    def to_dict(self):
        return {"kind": "torrent", "id": self.id, "source": self.source, "save_dir": self.save_dir, "name": self.name,
                "status": self.status if self.status != CHOOSE else QUEUED, "total": self.total, "done": self.done,
                "added": self.added, "paused": self.status == PAUSED, "error": self.error, "file_prios": self.file_prios,
                "link_total": self.link_total, "need_choice": self.need_choice, "stream": self.stream,
                "placed": self._placed, **self.common_dict()}

    @classmethod
    def from_dict(cls, mgr, d):
        t = cls(mgr, d["source"], d["save_dir"], d["id"])
        for k in ("name", "total", "done", "added", "error", "file_prios", "link_total", "need_choice", "stream"):
            if d.get(k) is not None:
                setattr(t, k, d[k])
        t._placed = bool(d.get("placed"))
        t.load_common(d)
        t.status = d.get("status", PAUSED)
        if t.status in ACTIVE_STATES or t.status in (SEEDING, CHOOSE):
            t.status = QUEUED
        t._last_done = t.done
        t._usage_seen = dict(t.link_total)
        return t

    def _ensure_handle(self):
        if self.handle is not None:
            return True
        eng = self.mgr.torrents
        if not eng.ses:
            self.status, self.error = FAILED, eng.error or "Torrent engine unavailable"
            return False
        try:
            if self.source.startswith("magnet:"):
                atp = lt.parse_magnet_uri(self.source)
            else:
                atp = lt.add_torrent_params()
                atp.ti = lt.torrent_info(self.source)
                self.name = atp.ti.name()
            atp.save_path = self.save_dir
            os.makedirs(self.save_dir, exist_ok=True)
            self.handle = eng.ses.add_torrent(atp)
            if self.limit_kbs:
                self.handle.set_download_limit(self.limit_kbs * 1024)
            if self.stream:
                self.set_stream(True)
            return True
        except Exception as ex:
            self.status, self.error = FAILED, str(ex)[:200]
            return False

    def set_limit(self, kbs):
        super().set_limit(kbs)
        if self.handle is not None and self.handle.is_valid():
            self.handle.set_download_limit(self.limit_kbs * 1024 if self.limit_kbs else -1)

    # ------------------------------------------------------------ choose files / watch while downloading
    def apply_choice(self, prios):
        """The user picked which files to download (list of 0 = skip / 4 = download)."""
        if not any(prios):
            return False
        self.file_prios = list(prios)
        self.need_choice = False
        self._choice_sent = False
        h = self.handle
        if h is not None and h.is_valid():
            h.prioritize_files(self.file_prios)
        self._place()
        n = sum(1 for p in prios if p)
        self._log(f"You chose {n} of {len(prios)} file{'s' if len(prios) != 1 else ''}. Starting.", "good")
        self.status = QUEUED
        self.mgr.save_soon()
        return True

    def _place(self):
        """Move the torrent into its file-type folder (Videos, Music...) before data is written."""
        if self._placed or self.handle is None:
            return
        self._placed = True
        files = self.files()
        if not files:
            return
        biggest = max(files, key=lambda f: (f[3] > 0, f[1]))[0]     # biggest wanted file, else biggest file
        new_dir, cat = self.mgr.category_dir(self.save_dir, biggest)
        if cat and os.path.normcase(new_dir) != os.path.normcase(self.save_dir):
            try:
                os.makedirs(new_dir, exist_ok=True)
                self.handle.move_storage(new_dir)
                self.save_dir, self.category = new_dir, cat
                self._log(f"Saving to the {cat} folder (sorted by file type).")
            except Exception:
                pass

    def stream_file(self):
        """Index of the biggest wanted video/audio file, or None."""
        files = self.files()
        media = [(i, f) for i, f in enumerate(files) if f[3] and os.path.splitext(f[0])[1].lower() in MEDIA_EXT]
        return max(media, key=lambda x: x[1][1])[0] if media else None

    def set_stream(self, on):
        self.stream = bool(on)
        h = self.handle
        if h is None or not h.is_valid():
            return
        try:
            if on:
                h.set_flags(lt.torrent_flags.sequential_download)
            else:
                h.unset_flags(lt.torrent_flags.sequential_download)
        except Exception:
            pass
        idx = self.stream_file() if on else None
        if idx is not None:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                ti = h.torrent_file()
                fs = ti.files()
                first = ti.map_file(idx, 0, 0).piece
                last = ti.map_file(idx, max(0, fs.file_size(idx) - 1), 0).piece
            for i, pc in enumerate(list(range(first, min(first + 8, last + 1))) + [last]):
                try:
                    h.set_piece_deadline(pc, 500 + i * 300)   # start and end first: players need both
                except Exception:
                    pass
        self._log("Watch while downloading: ON - pieces now come in order, start and end of the video first."
                  if on else "Watch while downloading: OFF - pieces come in the fastest order again.")
        self.mgr.save_soon()

    def stream_status(self):
        """(file path, how much from the start is ready 0..1, can play now)."""
        h = self.handle
        idx = self.stream_file()
        if h is None or not h.is_valid() or idx is None:
            return None, 0.0, False
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            ti = h.torrent_file()
            fs = ti.files()
            size = fs.file_size(idx)
            first = ti.map_file(idx, 0, 0).piece
            last = ti.map_file(idx, max(0, size - 1), 0).piece
            plen = ti.piece_length()
            path = os.path.join(self.save_dir, fs.file_path(idx))
        bits = list(h.status(lt.torrent_handle.query_pieces).pieces)
        run = 0
        for pc in range(first, last + 1):
            if not bits[pc]:
                break
            run += 1
        frac = min(1.0, run * plen / max(size, 1))
        ready = bits[last] and (frac >= 0.05 or run * plen >= 40 * 1024 * 1024 or frac >= 1.0)
        return path, frac, bool(ready)

    def recheck(self):
        if self.handle is not None and self.handle.is_valid():
            self.handle.force_recheck()
            self._log("Re-checking every piece against the torrent's hashes...")

    def start(self):
        self.error = ""
        self.held = False
        if not self._ensure_handle():
            return
        self.want_paused = False
        try:
            self.handle.set_flags(lt.torrent_flags.auto_managed)
            self.handle.resume()
        except Exception:
            self.handle.resume()
        self.status = CONNECTING

    def pause(self):
        self.want_paused = True
        if self.handle is not None:
            try:
                self.handle.unset_flags(lt.torrent_flags.auto_managed)
            except Exception:
                pass
            self.handle.pause()
        self.status = PAUSED

    def remove(self, delete_file=False):
        if self.handle is not None and self.mgr.torrents.ses:
            try:
                opt = lt.session.delete_files if delete_file else 0
                self.mgr.torrents.ses.remove_torrent(self.handle, opt)
            except Exception:
                try:
                    self.mgr.torrents.ses.remove_torrent(self.handle)
                except Exception:
                    pass
        self.handle = None

    def poll(self):
        if self.handle is None or not self.handle.is_valid():
            return
        s = self.handle.status()
        if s.name:
            self.name = s.name
        self.total = s.total_wanted
        self.done = s.total_wanted_done
        self.peers, self.seeds = s.num_peers, s.num_seeds
        self.up_speed = s.upload_rate
        self.uploaded = s.all_time_upload
        if self.status == FAILED:
            return
        st = str(s.state).split(".")[-1]
        paused = bool(s.flags & lt.torrent_flags.paused) if hasattr(lt, "torrent_flags") else s.paused
        if self.need_choice and s.has_metadata:
            if not self._choice_sent:          # file list arrived: stop and let the user choose
                self._choice_sent = True
                try:
                    self.handle.prioritize_files([0] * self.handle.torrent_file().num_files())
                except Exception:
                    pass
                self._log("File list received. Choose which files to download.", "good")
                self.status = CHOOSE
                self.mgr.choose_files(self)
            if self.need_choice:
                self.status = CHOOSE
            return
        if self.want_paused or paused and self.status == PAUSED:
            self.status = QUEUED if self.held else PAUSED
        elif s.errc and s.errc.value():
            self.status, self.error = FAILED, s.errc.message()
        elif st in ("checking_files", "checking_resume_data"):
            self.status = CHECKING
        elif st == "downloading_metadata":
            self.status = METADATA
        elif st in ("finished", "seeding") or (self.total and self.done >= self.total):
            if self.status not in (DONE, SEEDING):
                self.path = os.path.join(self.save_dir, self.name)
                self.mgr.notify_done(self)
                if not self.mgr.settings.get("seed_after", False):
                    self.handle.unset_flags(lt.torrent_flags.auto_managed)
                    self.handle.pause()
            self.status = SEEDING if self.mgr.settings.get("seed_after", False) else DONE
        else:
            self.status = DOWNLOADING
        self.path = os.path.join(self.save_dir, self.name)
        if s.has_metadata and self.file_prios and not self._prios_applied:
            try:
                self.handle.prioritize_files(self.file_prios)
            except Exception:
                pass
            self._prios_applied = True
        if s.has_metadata and not self._placed:
            self._place()
        if s.has_metadata and self.status == DOWNLOADING and not self._disk_warned:
            free = free_space(self.save_dir)
            if free is not None and free < (self.total - self.done) + 20 * 1024 * 1024:
                self._disk_warned = True
                self.pause()
                self.error = (f"Not enough disk space: {((self.total - self.done) / 1e9):.2f} GB needed, "
                              f"{free / 1e9:.2f} GB free. Paused.")
                self._log(self.error, "bad")
        if self.status in (DONE, SEEDING) and not self.verify:
            self.verify = "torrent"
            self.finished = self.finished or time.time()
        if self.status != self._last_state:
            msg = {METADATA: ("Asking peers for the torrent's file list (metadata)...", "info"),
                   CHECKING: ("Checking pieces already on disk...", "info"),
                   DOWNLOADING: ("Downloading pieces from peers; each peer is reached through one of your connections.", "info"),
                   DONE: ("All pieces downloaded and verified.", "good"),
                   SEEDING: ("All pieces downloaded; now sharing with others (seeding).", "good")}.get(self.status)
            if msg:
                self._log(*msg)
            self._last_state = self.status

    def _ip_to_link(self):
        m = {}
        for l in self.mgr.links():
            if l.ipv4:
                m[l.ipv4] = l.key
            for a in l.ipv6:
                m[a] = l.key
        return m

    @staticmethod
    def _local_ip(p):
        ep = p.local_endpoint
        ep = ep() if callable(ep) else ep
        return ep[0] if ep else ""

    def sample(self, dt):
        self.poll()
        live = self.handle is not None and self.handle.is_valid() and self.status in ACTIVE_STATES + (SEEDING,)
        speeds, peers = {}, {}
        if live:
            self.speed = self.handle.status().download_rate if self.status in ACTIVE_STATES else 0.0
            ip2k = self._ip_to_link()
            try:
                pis = self.handle.get_peer_info()
            except Exception:
                pis = []
            self._peer_cache = pis
            for pi in pis:
                k = ip2k.get(self._local_ip(pi), "Other")
                speeds[k] = speeds.get(k, 0) + pi.payload_down_speed
                peers[k] = peers.get(k, 0) + 1
            for k in peers:
                if k not in self._seen_links and k in ip2k.values():
                    self._seen_links.add(k)
                    self._log(f"Peers are now connected through {self.mgr.nm(k)}.", "good")
        else:
            self.speed = 0.0
            self._peer_cache = []
        self.link_speed = speeds
        self.peers_by_link = peers
        for k, v in speeds.items():
            self.link_total[k] = self.link_total.get(k, 0) + v * dt
        self._last_done = self.done

    def notices(self):
        out = []
        if self.status == METADATA:
            since = getattr(self, "_meta_since", None) or time.time()
            self._meta_since = since
            waited = time.time() - since
            if waited > 180 and not self.peers:
                out.append(("bad", f"No one is sharing this torrent right now: no peers found in {int(waited // 60)} "
                                   "minutes. It may be dead (no seeders). It keeps trying, but if nothing changes, use "
                                   "a different source for this file."))
            else:
                out.append(("info", "Getting the file list from peers. Nothing can download until it arrives; "
                                    "this only needs one peer" + (f" ({self.peers} found)" if self.peers else "") +
                                    ", so extra connections don't speed this step up."))
        else:
            self._meta_since = None
        if self.status == CHOOSE:
            out.append(("warn", "Waiting for you: choose which files to download. Click the list icon on this "
                                "download (or right-click → Choose files…)."))
        po, _pn = self.mgr.torrents.port_state() if getattr(self.mgr, "torrents", None) else (None, "")
        if po is False and self.status in ACTIVE_STATES and self.peers < 15:
            out.append(("warn", "Your router does not let other people connect to you (port closed), so this torrent "
                                "finds fewer peers. Fix: open your router page and turn on UPnP. Settings > "
                                "Torrents shows the port."))
        if self.status == DOWNLOADING:
            if self.seeds == 0 and self.peers < 3:
                out.append(("warn", "Very few people are sharing this torrent. Speed is limited by them, "
                                    "not by your internet - combining connections can't help here."))
            elif self.peers < 8:
                out.append(("info", f"Only {self.peers} peers connected. Torrent speed depends on peers; "
                                    "more peers will arrive over time."))
            used = {l.key for l in self.mgr.active_links()}
            if len(used) > 1:
                idle = [k for k in used if not self.peers_by_link.get(k)]
                if idle:
                    out.append(("warn", f"No peers on {', '.join(self.mgr.nm(k) for k in idle)} yet. If it stays at zero, that network "
                                        "may block torrent traffic (some mobile carriers and offices do)."))
        caps = [l.name for l in self.mgr.active_links() if self.mgr.pref(l.key).get("speed_kbs")]
        if caps and self.status in ACTIVE_STATES:
            out.append(("info", f"Speed caps on {', '.join(caps)} apply to normal downloads only. Torrents follow "
                                "Slow mode (one limit for all networks)."))
        if self.status in ACTIVE_STATES and len(self.mgr.active_links()) > 1:
            out.append(("info", "Each peer uses one connection. Speed is combined by spreading peers "
                                "across your networks, so one single peer can never be faster than one network."))
        return out + self._common_notices()

    # ------------------------------------------------------------ details for the panel
    def files(self):
        h = self.handle
        if h is None or not h.is_valid() or not h.status().has_metadata:
            return []
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fs = h.torrent_file().files()
        prog = h.file_progress()
        prio = list(h.get_file_priorities())
        return [(fs.file_path(i), fs.file_size(i), prog[i] if i < len(prog) else 0, prio[i] if i < len(prio) else 4)
                for i in range(fs.num_files())]

    def set_file_wanted(self, idx, on):
        h = self.handle
        if h is None or not h.is_valid():
            return
        prio = list(h.get_file_priorities())
        if 0 <= idx < len(prio):
            prio[idx] = 4 if on else 0
            if not any(prio):
                return
            h.prioritize_files(prio)
            self.file_prios = prio
            self._log(("Selected " if on else "Skipped ") + os.path.basename(self.files()[idx][0]))
            self.mgr.save_soon()

    def set_file_prios(self, prio):
        """New priority for every file at once (0 skip, 1 low, 4 normal, 7 high)."""
        h = self.handle
        prio = [max(0, min(7, int(x))) for x in prio]
        if h is None or not h.is_valid() or not any(prio):
            return False
        old = list(h.get_file_priorities())
        if len(prio) != len(old):
            return False
        h.prioritize_files(prio)
        self.file_prios = prio
        on = sum(1 for a, b in zip(old, prio) if b and not a)
        off = sum(1 for a, b in zip(old, prio) if a and not b)
        if on or off:
            self._log(f"Files: {on} selected, {off} skipped ({sum(1 for x in prio if x)} of {len(prio)} wanted)")
        self.mgr.save_soon()
        return True

    def peer_rows(self, limit=40):
        ip2k = self._ip_to_link()
        rows = []
        for p in self._peer_cache:
            try:
                client = p.client.decode("utf-8", "replace") if isinstance(p.client, bytes) else str(p.client)
            except Exception:
                client = ""
            rows.append({"ip": p.ip[0], "client": client or "unknown", "link": ip2k.get(self._local_ip(p), "Other"),
                         "down": p.payload_down_speed, "up": p.payload_up_speed, "progress": p.progress,
                         "piece": p.downloading_piece_index, "seed": bool(p.flags & lt.peer_info.seed)})
        rows.sort(key=lambda r: (-r["down"], -r["up"]))
        return rows[:limit], len(rows)

    def piece_map(self, cells=600):
        """list of (done_fraction, link key downloading a piece in this cell or None)."""
        h = self.handle
        if h is None or not h.is_valid():
            return []
        st = h.status(lt.torrent_handle.query_pieces)
        bits = list(st.pieces)
        n = len(bits)
        self._npieces = n
        if not n:
            return []
        remote2local = {p.ip: self._local_ip(p) for p in self._peer_cache}
        ip2k = self._ip_to_link()
        busy = {}
        try:
            for q in h.get_download_queue():
                for b in q["blocks"]:
                    if b.get("state") in (1, 2) and b.get("peer"):
                        k = ip2k.get(remote2local.get(tuple(b["peer"]), ""), None)
                        if k:
                            busy[q["piece_index"]] = k
                            break
                busy.setdefault(q["piece_index"], "Other")
        except Exception:
            pass
        cells = min(cells, n)
        per = n / cells
        out = []
        for c in range(cells):
            a, b = int(c * per), max(int((c + 1) * per), int(c * per) + 1)
            seg = bits[a:b]
            who = next((busy[i] for i in range(a, b) if i in busy), None)
            out.append((sum(seg) / len(seg), who))
        return out

    def piece_rows(self):
        """Pieces being fetched right now: piece number, blocks done, which peers and which connection."""
        h = self.handle
        if h is None or not h.is_valid() or not h.status().has_metadata:
            return [], 0
        ip2k = self._ip_to_link()
        peers = {p.ip: p for p in self._peer_cache}
        rows = []
        try:
            q = h.get_download_queue()
        except Exception:
            q = []
        for item in q:
            blocks = item["blocks"]
            done = sum(1 for b in blocks if b.get("state") == 3)
            src = {}
            for b in blocks:
                if b.get("state") in (1, 2, 3) and b.get("peer"):
                    src[tuple(b["peer"])] = src.get(tuple(b["peer"]), 0) + 1
            who = max(src, key=src.get) if src else None
            p = peers.get(who) if who else None
            client = ""
            if p is not None:
                try:
                    client = p.client.decode("utf-8", "replace") if isinstance(p.client, bytes) else str(p.client)
                except Exception:
                    client = ""
            rows.append({"piece": item["piece_index"], "blocks": len(blocks), "done": done,
                         "peer": who[0] if who else "", "peers": len(src), "client": client,
                         "link": ip2k.get(self._local_ip(p), "Other") if p is not None else "Other"})
        rows.sort(key=lambda r: -r["done"] / max(r["blocks"], 1))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            n = h.torrent_file().num_pieces()
        return rows, n

    def piece_length(self):
        h = self.handle
        if h is None or not h.is_valid() or not h.status().has_metadata:
            return 0
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return h.torrent_file().piece_length()

    def cell_text(self, i, cells):
        n = getattr(self, "_npieces", 0)
        if not n and self.handle is not None and self.handle.is_valid():
            try:
                tf = self.handle.torrent_file()
                n = tf.num_pieces() if tf else 0
            except Exception:
                n = 0
        if not n or not cells:
            return ""
        per = n / cells
        a, b = int(i * per), max(int((i + 1) * per), int(i * per) + 1) - 1
        return f"Piece {a + 1:,}" if a == b else f"Pieces {a + 1:,} - {b + 1:,}"

    def piece_counts(self):
        h = self.handle
        if h is None or not h.is_valid():
            return 0, 0, 0
        st = h.status(lt.torrent_handle.query_pieces)
        try:
            inflight = len(h.get_download_queue())
        except Exception:
            inflight = 0
        return sum(st.pieces), len(st.pieces), inflight


def speed_test(link, seconds=7.0, stop=None):
    """Download from a public speed-test endpoint over one connection. Returns bytes/s."""
    s = session_for(link)
    got, t0 = 0, time.perf_counter()
    url = "https://speed.cloudflare.com/__down?bytes=200000000"
    with s.get(url, stream=True, timeout=(8, 15)) as r:
        r.raise_for_status()
        for chunk in r.iter_content(65536):
            got += len(chunk)
            if time.perf_counter() - t0 > seconds or (stop and stop.is_set()):
                break
    return got / max(time.perf_counter() - t0, 1e-3)
