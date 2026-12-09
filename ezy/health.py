"""Per-connection health: real measurements only.

Every ~2 s each usable connection opens a TCP connection (bound to that adapter) to a well-known
anycast address and times the handshake. From the last 30 probes we get:
  latency  - average TCP handshake time (ms)
  jitter   - average change between consecutive samples (ms)
  loss     - share of probes that failed or timed out (%)
A captive-portal check (HTTP 204 endpoint) runs every 60 s. Uptime counts from when the
connection last became usable. Nothing here is estimated or simulated.
"""

import socket
import threading
import time
from collections import deque

from . import netinfo

TARGETS = [("1.1.1.1", 443), ("8.8.8.8", 443), ("9.9.9.9", 443)]
PROBE_EVERY = 2.0
WINDOW = 30
PORTAL_URL = "http://connectivitycheck.gstatic.com/generate_204"

HEALTHY, DEGRADED, DOWN, UNKNOWN = "Healthy", "Degraded", "Down", "Measuring"


class LinkHealth:
    def __init__(self):
        self.samples = deque(maxlen=WINDOW)   # rtt in ms, or None for a failed probe
        self.up_since = None
        self.portal = False
        self.portal_checked = 0.0
        self.peak_down = 0.0
        self.peak_up = 0.0
        self.rx_hist = deque(maxlen=120)      # (time, bytes/s) for average throughput

    # ---- derived numbers
    @property
    def latency(self):
        ok = [s for s in self.samples if s is not None]
        return sum(ok) / len(ok) if ok else None

    @property
    def jitter(self):
        ok = [s for s in self.samples if s is not None]
        if len(ok) < 3:
            return None
        return sum(abs(a - b) for a, b in zip(ok, ok[1:])) / (len(ok) - 1)

    @property
    def loss(self):
        if len(self.samples) < 5:
            return None
        return 100.0 * sum(1 for s in self.samples if s is None) / len(self.samples)

    @property
    def uptime(self):
        return time.time() - self.up_since if self.up_since else 0.0

    @property
    def avg_down(self):
        if not self.rx_hist:
            return 0.0
        return sum(v for _, v in self.rx_hist) / len(self.rx_hist)

    @property
    def state(self):
        if self.up_since is None:
            return DOWN
        if self.portal:
            return DEGRADED
        loss, jit, lat = self.loss, self.jitter, self.latency
        if loss is None:
            return UNKNOWN
        if loss >= 50:
            return DOWN
        # hysteresis: easy to enter "degraded", a clear improvement is needed to leave it,
        # so a link hovering near a limit does not flip state every few seconds
        was = getattr(self, "_deg", False)
        f = 0.75 if was else 1.0
        self._deg = loss > 5 * f or (jit or 0) > 60 * f or (lat or 0) > 400 * f
        return DEGRADED if self._deg else HEALTHY

    @property
    def score(self):
        """0-100 health score from the measured numbers (shown with its inputs, never alone)."""
        if self.up_since is None:
            return 0
        loss, jit, lat = self.loss, self.jitter, self.latency
        if loss is None:
            return None
        s = 100.0
        s -= min(60, loss * 3)
        s -= min(20, max(0, (lat or 0) - 40) / 10)
        s -= min(20, max(0, (jit or 0) - 5) / 3)
        if self.portal:
            s = min(s, 30)
        return max(0, int(round(s)))

    def reasons(self):
        out = []
        if self.portal:
            out.append("a login page (captive portal) is blocking the internet")
        if (self.loss or 0) > 5:
            out.append(f"{self.loss:.0f}% of test connections failed")
        if (self.jitter or 0) > 60:
            out.append(f"latency jumps around a lot ({self.jitter:.0f} ms jitter)")
        if (self.latency or 0) > 400:
            out.append(f"very slow to respond ({self.latency:.0f} ms)")
        return out


def tcp_rtt(link, target, timeout=2.0):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        netinfo.bind_socket(s, link)
        t0 = time.perf_counter()
        s.connect(target)
        return (time.perf_counter() - t0) * 1000.0
    except OSError:
        return None
    finally:
        s.close()


def captive_portal(link):
    """True if plain HTTP is intercepted (hotel / airport login page)."""
    import requests
    from .engine import session_for
    try:
        r = session_for(link).get(PORTAL_URL, timeout=5, allow_redirects=False)
        return r.status_code != 204
    except requests.RequestException:
        return False


class HealthMonitor:
    def __init__(self, links_fn, on_event=None):
        self.links_fn = links_fn             # returns current Link list
        self.on_event = on_event             # callback(level, text)
        self._cand = {}                      # link -> [state seen, rounds in a row]
        self.data = {}                       # key -> LinkHealth
        self._state = {}
        self._lock = threading.Lock()
        self._i = 0
        threading.Thread(target=self._loop, daemon=True).start()

    def get(self, key):
        with self._lock:
            return self.data.setdefault(key, LinkHealth())

    def feed_rates(self, rates):
        """Called by the UI tick with per-adapter (down, up) bytes/s from the NIC meter."""
        now = time.time()
        for k, (d, u) in rates.items():
            h = self.get(k)
            h.peak_down = max(h.peak_down, d)
            h.peak_up = max(h.peak_up, u)
            h.rx_hist.append((now, d))

    def reset(self, key):
        with self._lock:
            self.data[key] = LinkHealth()

    def _event(self, level, text):
        if self.on_event:
            try:
                self.on_event(level, text)
            except Exception:
                pass

    def _loop(self):
        while True:
            t0 = time.time()
            try:
                self._round()
            except Exception:
                pass
            time.sleep(max(0.2, PROBE_EVERY - (time.time() - t0)))

    def _round(self):
        links = self.links_fn()
        target = TARGETS[self._i % len(TARGETS)]
        self._i += 1
        results = {}

        def probe(l):
            results[l.key] = tcp_rtt(l, target)
        ths = []
        for l in links:
            h = self.get(l.key)
            if not l.usable:
                if h.up_since is not None:
                    h.up_since = None
                    h.samples.clear()
                continue
            if h.up_since is None:
                h.up_since = time.time()
            th = threading.Thread(target=probe, args=(l,), daemon=True)
            th.start()
            ths.append(th)
        for th in ths:
            th.join(3)
        for k, rtt in results.items():
            self.get(k).samples.append(rtt)
        now = time.time()
        for l in links:
            if l.usable and now - self.get(l.key).portal_checked > 60:
                h = self.get(l.key)
                h.portal_checked = now
                was = h.portal
                h.portal = captive_portal(l)
                if h.portal and not was:
                    self._event("warn", f"{l.name}: a login page (captive portal) is blocking the internet. "
                                        "Open a browser on this network and sign in.")
        for l in links:
            st = self.get(l.key).state if l.usable else DOWN
            # announce a change only when it lasted 3 rounds (about 6 s); going down is reported at once
            cand = self._cand.get(l.key)
            if cand is None or cand[0] != st:
                cand = self._cand[l.key] = [st, 0]
            cand[1] += 1
            if st != DOWN and cand[1] < 3 and self._state.get(l.key) is not None:
                continue
            old = self._state.get(l.key)
            if old is not None and st != old and st != UNKNOWN and old != UNKNOWN:
                why = self.get(l.key).reasons()
                lvl = "good" if st == HEALTHY else "bad" if st == DOWN else "warn"
                self._event(lvl, f"{l.name} is now {st.lower()}" + (": " + ", ".join(why) if why else "") + ".")
            self._state[l.key] = st
