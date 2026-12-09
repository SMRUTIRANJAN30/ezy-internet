import dataclasses
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

from . import engine, health, netinfo
from . import theme as T
from .engine import (CHOOSE, DONE, FAILED, PAUSED, QUEUED, SEEDING, HttpTask, TokenBucket, TorrentEngine,
                     TorrentTask)
from .store import Store

CONFIG_DIR = Path(os.environ.get("APPDATA") or Path.home() / ".config") / "EzyInternet"


def default_download_dir():
    d = Path.home() / "Downloads"
    return str(d if d.exists() else Path.home())


DEFAULTS = {
    "download_dir": default_download_dir(),
    "connections_per_link": 4,
    "auto_streams": True,
    "max_active": 3,
    "torrent_port": 6881,
    "seed_after": False,
    "watch_clipboard": True,
    "disabled_links": [],
    "notify": True,
    # per network: {key: {"name", "color", "daily_mb", "monthly_mb", "speed_kbs"}}
    "link_prefs": {},
    "slow_mode": False,
    "slow_kbs": 500,
    "schedule_on": False,
    "schedule_start": "01:00",
    "schedule_end": "07:00",
    "api_port": 17780,
    "api_token": "",               # created on first start; the CLI reads it from settings.json
    "verify_after": True,          # SHA-256 every finished download
    "ask_files": True,             # torrents: choose files before downloading
    "categories_on": True,         # sort into Videos / Music / Programs ... folders
    "when_done": "nothing",        # nothing / sleep / shutdown (one-time, after all downloads finish)
    "strategy": "max",             # max / reliable / save_mobile
    "theme": "dark",
    "language": "en",
    "tour_done": False,
    "update_url": "https://smrutiranjan30.github.io/ezy-internet/update.json",            # JSON manifest for auto-update (see tools/make_update_manifest.py)
    "update_check": True,
}

CATEGORIES = {
    "Videos": {".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v", ".wmv", ".flv", ".ts", ".mpg", ".mpeg", ".3gp"},
    "Music": {".mp3", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wav", ".wma"},
    "Pictures": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".svg"},
    "Documents": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".epub", ".odt", ".csv"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz", ".xz", ".bz2", ".zst", ".tgz"},
    "Programs": {".exe", ".msi", ".msix", ".appx", ".deb", ".rpm", ".appimage", ".apk", ".dmg", ".pkg", ".flatpak"},
    "Disk images": {".iso", ".img", ".vhd", ".vhdx", ".qcow2"},
}
MOBILE_KINDS = (netinfo.HOTSPOT, netinfo.USB, netinfo.WWAN, netinfo.BLUETOOTH)
STRATEGIES = {
    "max": ("Maximum speed", "Use every working connection together."),
    "reliable": ("Reliability first", "Leave out connections that are losing packets or very unstable while a "
                                      "healthy one is available."),
    "save_mobile": ("Save mobile data", "Use phone / mobile connections only when no other connection works."),
}

# colours a user can give a network (warm/earthy, no blue or purple)
PALETTE = ["#E8A23A", "#6CC2A4", "#E6795E", "#B7CB5C", "#D9C4A0", "#C89A86", "#E35D6A", "#F0D05A", "#8FB573", "#D98C4A"]

MAGNET_RE = re.compile(r"^magnet:\?", re.I)
URL_RE = re.compile(r"^(https?|ftp)://\S+$", re.I)


def classify_input(text):
    t = text.strip().strip('"')
    if MAGNET_RE.match(t):
        return "magnet", t
    if URL_RE.match(t):
        if re.search(r"\.torrent(\?|$)", t, re.I):
            return "torrent-url", t
        return "http", t
    if t.lower().endswith(".torrent") and os.path.isfile(t):
        return "torrent-file", t
    return None, t


def _hm(s, default):
    try:
        h, m = (int(x) for x in str(s).split(":"))
        return h * 60 + m
    except Exception:
        return default


class Manager:
    def __init__(self):
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        self.settings = dict(DEFAULTS)
        self._load_settings()
        self.monitor = netinfo.LinkMonitor()
        self.meter = netinfo.NicMeter()
        self.torrents = TorrentEngine(self.settings)
        self.tasks = []
        self._lock = threading.RLock()
        self._save_flag = False
        self.on_done = None          # callback(task) set by UI
        self.on_message = None       # callback(text, error) set by UI
        self.public_ip = {}          # link key -> public IP seen by the internet
        self.buckets = {}            # link key -> TokenBucket (per-network speed cap)
        self.global_bucket = TokenBucket()   # slow mode
        self.usage = {"day": "", "month": "", "daily": {}, "monthly": {}}
        self._usage_lock = threading.Lock()
        self._usage_dirty = False
        self._limited_seen = set()
        self.on_choose = None        # callback(task): a torrent's file list is ready to choose from
        self.on_event = None         # callback(level, text): new connection / download event
        self.events = deque(maxlen=300)
        self.route_reasons = []      # (link key, why it is / isn't used) - shown in Insights
        self._active = []
        self._active_t = 0.0
        self._prev_active = None
        self._had_work = False
        self.when_done_due = None    # time the "when finished" action will run (UI shows a countdown)
        if not self.settings.get("api_token"):
            self.settings["api_token"] = secrets.token_urlsafe(24)
            self.save_settings()
        try:
            self.store = Store(CONFIG_DIR / "history.db")
        except Exception:
            self.store = None
        self._load_usage()
        self._load_tasks()
        self._apply_limits()
        self.health = health.HealthMonitor(self.links, self.event)
        threading.Thread(target=self._public_ip_loop, daemon=True).start()

    # ------------------------------------------------------------ events
    def event(self, level, text):
        self.events.appendleft((time.time(), level, text))
        if self.store:
            try:
                self.store.add_event(level, text)
            except Exception:
                pass
        if self.on_event:
            self.on_event(level, text)

    # ------------------------------------------------------------ categories / queue
    def category_dir(self, folder, filename):
        """(folder to save into, category name or ''). Only sorts files going to the default download folder."""
        if not self.settings.get("categories_on", True):
            return folder, ""
        if os.path.normcase(os.path.abspath(folder)) != os.path.normcase(os.path.abspath(self.settings["download_dir"])):
            return folder, ""
        ext = os.path.splitext(filename)[1].lower()
        for cat, exts in CATEGORIES.items():
            if ext in exts:
                return os.path.join(folder, cat), cat
        return folder, ""

    @staticmethod
    def _rank(t):
        return (engine.PRIORITIES.index(t.priority) if t.priority in engine.PRIORITIES else 1, t.order)

    def queue(self):
        """Waiting downloads in the order they will start."""
        return sorted((t for t in self.tasks if t.status == QUEUED), key=self._rank)

    def move(self, task, where):
        """where: top / up / down / bottom (within the waiting queue)."""
        q = sorted((t for t in self.tasks if t.status not in (DONE, SEEDING)), key=lambda t: t.order)
        if task not in q:
            return
        i = q.index(task)
        if where == "top":
            task.order = q[0].order - 1
        elif where == "bottom":
            task.order = q[-1].order + 1
        elif where == "up" and i > 0:
            task.order, q[i - 1].order = q[i - 1].order, task.order
        elif where == "down" and i < len(q) - 1:
            task.order, q[i + 1].order = q[i + 1].order, task.order
        self.save_soon()

    def set_priority(self, task, prio):
        task.priority = prio
        self.save_soon()

    def busy_with_higher(self, task):
        r = self._rank(task)[0]
        return any(t is not task and t.active and self._rank(t)[0] < r for t in self.tasks)

    # ------------------------------------------------------------ when everything is finished
    def _check_when_done(self):
        mode = self.settings.get("when_done", "nothing")
        busy = any(t.active or t.status in (QUEUED, CHOOSE) for t in self.tasks)
        if busy:
            self._had_work = True
            self.when_done_due = None
            return
        if mode == "nothing" or not self._had_work:
            return
        if self.when_done_due is None:
            self.when_done_due = time.time() + 60
            self.event("warn", f"All downloads finished. The computer will {mode.replace('shutdown', 'shut down')} "
                               "in 60 seconds (press Cancel to stop it).")
        elif time.time() >= self.when_done_due:
            self.when_done_due = None
            self._had_work = False
            self.settings["when_done"] = "nothing"
            self.save_settings()
            self.shutdown()
            power_action(mode)

    def cancel_when_done(self):
        self.when_done_due = None
        self._had_work = False
        self.settings["when_done"] = "nothing"
        self.save_settings()

    # ------------------------------------------------------------ same-line detection
    def _public_ip_loop(self):
        """Ask a public echo service which IP each connection reaches the internet from.
        Two adapters with the same public IP share one internet line, so combining them can't add speed."""
        self.monitor.ready.wait(20)
        last_ver, last_t = None, 0
        while True:
            if self.monitor.version != last_ver or time.time() - last_t > 180:
                last_ver, last_t = self.monitor.version, time.time()
                res = {}
                for l in [l for l in self.monitor.links() if l.usable]:
                    try:
                        r = engine.session_for(l).get("https://cloudflare.com/cdn-cgi/trace", timeout=6)
                        m = re.search(r"^ip=(.+)$", r.text, re.M)
                        if m:
                            res[l.key] = m.group(1).strip()
                    except Exception:
                        pass
                self.public_ip = res
            time.sleep(4)

    def shared_groups(self):
        """Connections that use one internet line: same public IP, or the same home router (same gateway).
        Providers with carrier NAT can show different public IPs for one line, so the router check matters."""
        keys = [l.key for l in self.links() if l.usable]
        parent = {k: k for k in keys}

        def root(k):
            while parent[k] != k:
                k = parent[k]
            return k
        by_ip, by_gw = {}, {}
        for l in self.links():
            if l.key not in parent:
                continue
            if self.public_ip.get(l.key):
                by_ip.setdefault(self.public_ip[l.key], []).append(l.key)
            if l.gateway:
                by_gw.setdefault(l.gateway, []).append(l.key)
        for grp in list(by_ip.values()) + list(by_gw.values()):
            for k in grp[1:]:
                parent[root(k)] = root(grp[0])
        out = {}
        for k in keys:
            out.setdefault(root(k), []).append(k)
        return [sorted(v) for v in out.values() if len(v) > 1]

    # ------------------------------------------------------------ per-network preferences
    def pref(self, key):
        return self.settings.setdefault("link_prefs", {}).get(key, {})

    def set_pref(self, key, **vals):
        p = dict(self.pref(key))
        for k, v in vals.items():
            if v in (None, "", 0):
                p.pop(k, None)
            else:
                p[k] = v
        prefs = self.settings.setdefault("link_prefs", {})
        if p:
            prefs[key] = p
        else:
            prefs.pop(key, None)
        self._limited_seen.discard(key)
        self.save_settings()
        self._apply_limits()

    def nm(self, key):
        """Name the user sees for a connection key."""
        n = self.pref(key).get("name")
        if n:
            return n
        for l in self.monitor.links():
            if l.key == key:
                return l.name
        return key

    def color_of(self, key, kind=None):
        c = self.pref(key).get("color")
        if c:
            return c
        if kind is None:
            kind = next((l.kind for l in self.monitor.links() if l.key == key), None)
        return T.KIND_COLORS.get(kind, T.MUTED if key == "Other" else T.ACCENT)

    # ------------------------------------------------------------ data limits
    def _roll_usage(self):
        day, month = time.strftime("%Y-%m-%d"), time.strftime("%Y-%m")
        if self.usage.get("day") != day:
            self.usage["day"], self.usage["daily"] = day, {}
            self._limited_seen = {k for k in self._limited_seen if self._over_month(k)}
            self._usage_dirty = True
        if self.usage.get("month") != month:
            self.usage["month"], self.usage["monthly"] = month, {}
            self._usage_dirty = True

    def add_usage(self, key, n):
        if n <= 0:
            return
        with self._usage_lock:
            self._roll_usage()
            for b in ("daily", "monthly"):
                self.usage[b][key] = self.usage[b].get(key, 0) + n
            self._usage_dirty = True

    def used(self, key):
        self._roll_usage()
        return self.usage["daily"].get(key, 0), self.usage["monthly"].get(key, 0)

    def reset_usage(self, key):
        with self._usage_lock:
            self.usage["daily"].pop(key, None)
            self.usage["monthly"].pop(key, None)
            self._limited_seen.discard(key)
            self._usage_dirty = True

    def _over_month(self, key):
        lim = self.pref(key).get("monthly_mb", 0)
        return bool(lim) and self.usage["monthly"].get(key, 0) >= lim * 1024 * 1024

    def over_limit(self, key):
        """Text explaining why a connection's data limit stops it, or ''."""
        p = self.pref(key)
        d, m = self.used(key)
        if p.get("daily_mb") and d >= p["daily_mb"] * 1024 * 1024:
            return f"daily limit of {fmt_mb(p['daily_mb'])} reached - back tomorrow"
        if p.get("monthly_mb") and m >= p["monthly_mb"] * 1024 * 1024:
            return f"monthly limit of {fmt_mb(p['monthly_mb'])} reached"
        return ""

    def _apply_limits(self):
        for key, p in self.settings.get("link_prefs", {}).items():
            self.buckets.setdefault(key, TokenBucket()).set_rate(p.get("speed_kbs", 0) * 1024)
        for key, b in self.buckets.items():
            if key not in self.settings.get("link_prefs", {}):
                b.set_rate(0)
        slow = self.settings.get("slow_kbs", 500) * 1024 if self.settings.get("slow_mode") else 0
        self.global_bucket.set_rate(slow)
        self.torrents.set_rate_limit(slow)

    def throttle(self, key, n, stop=None, task=None):
        """Called by download workers for every chunk: applies the network's speed cap, the
        download's own limit and slow mode."""
        if task is not None and task.bucket.rate:
            task.bucket.take(n, stop)
        b = self.buckets.get(key)
        if b is not None and b.rate:
            b.take(n, stop)
        if self.global_bucket.rate:
            self.global_bucket.take(n, stop)

    def set_slow_mode(self, on):
        self.settings["slow_mode"] = bool(on)
        self.save_settings()
        self._apply_limits()

    # ------------------------------------------------------------ schedule
    def schedule_allows(self):
        if not self.settings.get("schedule_on"):
            return True
        a = _hm(self.settings.get("schedule_start"), 60)
        b = _hm(self.settings.get("schedule_end"), 420)
        t = time.localtime()
        now = t.tm_hour * 60 + t.tm_min
        if a == b:
            return True
        return a <= now < b if a < b else (now >= a or now < b)

    def schedule_text(self):
        return f"{self.settings.get('schedule_start', '01:00')} - {self.settings.get('schedule_end', '07:00')}"

    # ------------------------------------------------------------ links
    def _decorate(self, l):
        p = self.pref(l.key)
        return dataclasses.replace(l, name=p.get("name") or l.name, color=self.color_of(l.key, l.kind),
                                   limited=self.over_limit(l.key) if p else "")

    def links(self):
        return [self._decorate(l) for l in self.monitor.links()]

    def active_links(self):
        if time.time() - self._active_t > 0.5:
            self._compute_active()
        return list(self._active)

    def _compute_active(self):
        """Pick the connections downloads may use, and record why (shown in Insights)."""
        dis = set(self.settings.get("disabled_links", []))
        strategy = self.settings.get("strategy", "max")
        reasons = []
        cand = []
        for l in self.links():
            if not l.usable:
                reasons.append((l.key, f"not used: {l.status.lower()}"))
            elif l.key in dis:
                reasons.append((l.key, "not used: switched off by you"))
            elif l.limited:
                reasons.append((l.key, f"not used: {l.limited}"))
            elif self.health.get(l.key).portal if hasattr(self, "health") else False:
                reasons.append((l.key, "not used: a login page (captive portal) blocks it"))
            else:
                cand.append(l)
        main = [l for l in cand if self.pref(l.key).get("role") != "backup"]
        backup = [l for l in cand if self.pref(l.key).get("role") == "backup"]
        if strategy == "save_mobile":
            fixed = [l for l in main if l.kind not in MOBILE_KINDS]
            if fixed:
                backup += [l for l in main if l.kind in MOBILE_KINDS]
                for l in main:
                    if l.kind in MOBILE_KINDS:
                        reasons.append((l.key, "kept as backup: 'Save mobile data' is on and another connection works"))
                main = fixed
        if strategy == "reliable" and hasattr(self, "health"):
            good = [l for l in main if self.health.get(l.key).state in (health.HEALTHY, health.UNKNOWN)]
            if good:
                for l in main:
                    if l not in good:
                        why = ", ".join(self.health.get(l.key).reasons()) or "unstable"
                        reasons.append((l.key, f"left out: 'Reliability first' and it is {why}"))
                main = good
        if main:
            for l in backup:
                if not any(k == l.key for k, _ in reasons):
                    reasons.append((l.key, "standby: backup connection, used only if the others fail"))
            use = main
        else:
            use = backup
            for l in backup:
                reasons.append((l.key, "in use: main connections are down, backup took over"))
        for l in use:
            if not any(k == l.key for k, _ in reasons):
                reasons.append((l.key, "in use"))
        self._active = use
        self._active_t = time.time()
        self.route_reasons = reasons
        return use

    def set_link_enabled(self, key, on):
        dis = set(self.settings.get("disabled_links", []))
        dis.discard(key) if on else dis.add(key)
        self.settings["disabled_links"] = sorted(dis)
        self.save_settings()

    # ------------------------------------------------------------ tasks
    def add(self, text, save_dir=None, headers=None):
        kind, val = classify_input(text)
        save_dir = save_dir or self.settings["download_dir"]
        if kind is None:
            raise ValueError("That doesn't look like a download link, magnet link or .torrent file.")
        if kind == "torrent-url":
            return self._add_torrent_url(val, save_dir)
        with self._lock:
            for t in self.tasks:
                if (getattr(t, "url", None) == val or getattr(t, "source", None) == val) and t.status not in (DONE, FAILED):
                    raise ValueError("This link is already in your downloads.")
            if kind == "http":
                task = HttpTask(self, val, save_dir, headers=headers)
                for t in self.tasks:
                    if t.kind == "http" and t.status == DONE and t.url == task.url and t.path and os.path.exists(t.path):
                        task._log(f"Note: you downloaded this link before ({t.path}).", "warn")
            else:
                if kind == "torrent-file":
                    val = self._keep_torrent(val)
                task = TorrentTask(self, val, save_dir)
            self.tasks.insert(0, task)
        self.save_soon()
        return task

    def _keep_torrent(self, path):
        dst = CONFIG_DIR / "torrents"
        dst.mkdir(exist_ok=True)
        target = dst / (str(int(time.time() * 1000)) + "_" + os.path.basename(path))
        with open(path, "rb") as a, open(target, "wb") as b:
            b.write(a.read())
        return str(target)

    def _add_torrent_url(self, url, save_dir):
        links = self.active_links()
        if not links:
            raise ValueError("No internet connection available.")
        r = engine.session_for(links[0]).get(url, timeout=20)
        r.raise_for_status()
        dst = CONFIG_DIR / "torrents"
        dst.mkdir(exist_ok=True)
        target = dst / (str(int(time.time() * 1000)) + ".torrent")
        target.write_bytes(r.content)
        task = TorrentTask(self, str(target), save_dir)
        with self._lock:
            self.tasks.insert(0, task)
        self.save_soon()
        return task

    def remove(self, task, delete_file=False):
        with self._lock:
            if task in self.tasks:
                self.tasks.remove(task)
        threading.Thread(target=task.remove, args=(delete_file,), daemon=True).start()
        self.save_soon()

    def pause(self, task):
        task.force = False
        task.pause()
        self.save_soon()

    def resume(self, task, force=False):
        if task.status in (PAUSED, FAILED):
            task.status = QUEUED
            task.error = ""
        if force:
            task.force = True
        self.save_soon()

    def notify_done(self, task):
        task.finished = task.finished or time.time()
        if self.store:
            try:
                self.store.record_download(task)
            except Exception:
                pass
        self.event("good", f"Download finished: {task.name}")
        if self.on_done:
            self.on_done(task)

    def choose_files(self, task):
        """A torrent's file list arrived: ask the UI, or (no UI) take every file."""
        if self.on_choose:
            self.on_choose(task)
        else:
            task.apply_choice([4] * len(task.files()))

    def on_hash(self, task):
        if self.store:
            try:
                self.store.update_hash(task)
            except Exception:
                pass
        if task.verify == "mismatch":
            self.event("bad", f"File check failed for {task.name}: SHA-256 does not match.")
            self._message(f"File check FAILED: {task.name}", True)

    def _message(self, text, error=False):
        if self.on_message:
            self.on_message(text, error)

    # ------------------------------------------------------------ tick (called by UI every 500 ms)
    def tick(self, dt):
        active = self._compute_active()
        keys = sorted(l.key for l in active)
        if self._prev_active is not None and keys != self._prev_active:
            gone = set(self._prev_active) - set(keys)
            new = set(keys) - set(self._prev_active)
            for k in gone:
                why = next((r for kk, r in self.route_reasons if kk == k), "")
                self.event("warn", f"{self.nm(k)} stopped being used ({why.replace('not used: ', '')}).")
            for k in new:
                why = next((r for kk, r in self.route_reasons if kk == k), "")
                self.event("good" if "backup took over" not in why else "warn",
                           f"{self.nm(k)} is now used for downloads" + (" - backup took over (failover)."
                                                                         if "backup took over" in why else "."))
        self._prev_active = keys
        self.torrents.set_links(active)
        with self._lock:
            tasks = list(self.tasks)
        allowed = self.schedule_allows()
        # outside the download window: hold running downloads (they go back to the queue)
        if not allowed:
            for t in tasks:
                if t.active and not t.force:
                    t.hold()
                    t._log(f"Waiting for the scheduled time ({self.schedule_text()}).")
        running = sum(1 for t in tasks if t.active)
        for t in sorted(tasks, key=self._rank):
            if t.status == QUEUED and running < int(self.settings.get("max_active", 3)) and (allowed or t.force):
                t.start()
                running += 1
        self._check_when_done()
        for t in tasks:
            try:
                t.sample(dt)
            except Exception:
                pass
            # count data used per connection (for the daily / monthly limits)
            seen = t._usage_seen
            for k, v in list(t.link_total.items()):
                d = v - seen.get(k, 0)
                if d > 0:
                    self.add_usage(k, d)
                seen[k] = v
        for l in self.links():
            if l.limited and l.key not in self._limited_seen:
                self._limited_seen.add(l.key)
                self._message(f"{l.name}: {l.limited}. It is no longer used for downloads.", True)
                self.event("warn", f"{l.name}: {l.limited}. It is no longer used for downloads.")
        if self._save_flag:
            self._save_flag = False
            self.save_tasks()
        if self._usage_dirty:
            self._usage_t = getattr(self, "_usage_t", 0) + dt
            if self._usage_t > 5:
                self._usage_t = 0
                self.save_usage()

    def total_speed(self):
        return sum(t.speed for t in self.tasks)

    # ------------------------------------------------------------ persistence
    def save_soon(self):
        self._save_flag = True

    def _load_settings(self):
        try:
            self.settings.update(json.loads((CONFIG_DIR / "settings.json").read_text("utf-8")))
        except Exception:
            pass

    def save_settings(self):
        try:
            (CONFIG_DIR / "settings.json").write_text(json.dumps(self.settings, indent=2), "utf-8")
        except Exception:
            pass

    def _load_usage(self):
        try:
            self.usage.update(json.loads((CONFIG_DIR / "usage.json").read_text("utf-8")))
        except Exception:
            pass
        self._roll_usage()

    def save_usage(self):
        with self._usage_lock:
            data = json.dumps(self.usage)
            self._usage_dirty = False
        try:
            (CONFIG_DIR / "usage.json").write_text(data, "utf-8")
        except Exception:
            pass

    def _load_tasks(self):
        try:
            data = json.loads((CONFIG_DIR / "downloads.json").read_text("utf-8"))
        except Exception:
            return
        for d in data:
            try:
                t = HttpTask.from_dict(self, d) if d.get("kind") == "http" else TorrentTask.from_dict(self, d)
                self.tasks.append(t)
            except Exception:
                continue

    def save_tasks(self):
        with self._lock:
            data = [t.to_dict() for t in self.tasks]
        try:
            tmp = CONFIG_DIR / "downloads.json.tmp"
            tmp.write_text(json.dumps(data), "utf-8")
            os.replace(tmp, CONFIG_DIR / "downloads.json")
        except Exception:
            pass

    def shutdown(self):
        for t in self.tasks:
            if t.active and t.kind == "http":
                t._stop.set()
        time.sleep(0.3)
        self.save_tasks()
        self.save_settings()
        self.save_usage()


def power_action(mode):
    """Sleep or shut down the computer (used by 'When all downloads finish')."""
    if os.environ.get("EZY_DRY_POWER"):
        print("POWER ACTION:", mode)
        return
    try:
        if sys.platform.startswith("win"):
            if mode == "shutdown":
                subprocess.Popen(["shutdown", "/s", "/t", "0"])
            else:
                import ctypes
                ctypes.windll.powrprof.SetSuspendState(0, 1, 0)
        else:
            subprocess.Popen(["systemctl", "poweroff" if mode == "shutdown" else "suspend"])
    except Exception:
        pass


def fmt_mb(mb):
    return f"{mb / 1024:g} GB" if mb >= 1024 else f"{mb:g} MB"
