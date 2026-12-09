"""Unit tests for logic that does not need a real network. Run:  python -m pytest -q tests"""

import hashlib
import json
import os
import sys
import threading
import time
import types
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ezy import api, engine, health, netinfo, store, updater  # noqa: E402
from ezy.manager import CATEGORIES, Manager, classify_input  # noqa: E402
from ezy.pages import classify_found  # noqa: E402


# ---------------------------------------------------------------- helpers
def fake_manager(**settings):
    m = Manager.__new__(Manager)
    m.settings = {"download_dir": "C:/dl", "categories_on": True, "strategy": "max", "disabled_links": [],
                  "link_prefs": {}, "schedule_on": False}
    m.settings.update(settings)
    m.tasks = []
    m.save_soon = lambda: None
    m.save_settings = lambda: None
    m._active_t = 0
    m.route_reasons = []
    return m


def link(key, kind=netinfo.WIFI, usable=True):
    return netinfo.Link(key=key, name=key, kind=kind, ipv4="10.0.0.%d" % (hash(key) % 200 + 1),
                        up=usable, has_route=usable, online=usable)


# ---------------------------------------------------------------- input parsing
def test_classify_input():
    assert classify_input("magnet:?xt=urn:btih:abc")[0] == "magnet"
    assert classify_input("https://x.org/a.iso")[0] == "http"
    assert classify_input("https://x.org/a.torrent")[0] == "torrent-url"
    assert classify_input("hello")[0] is None


def test_classify_found_many_links():
    text = "get https://a.com/1.zip, and (https://b.com/2.iso)\nmagnet:?xt=urn:btih:abc\nhttps://a.com/1.zip"
    assert classify_found(text) == ["https://a.com/1.zip", "https://b.com/2.iso", "magnet:?xt=urn:btih:abc"]


# ---------------------------------------------------------------- limits / schedule / queue
def test_token_bucket_rate():
    b = engine.TokenBucket(200_000)
    t0 = time.monotonic()
    for _ in range(40):
        b.take(10_000)                 # 400 KB at 200 KB/s ~ 2 s minus the initial burst
    took = time.monotonic() - t0
    assert 1.2 < took < 2.6


def test_schedule_window():
    now = time.localtime()
    h = now.tm_hour
    m = fake_manager(schedule_on=True, schedule_start=f"{h:02d}:00", schedule_end=f"{(h + 1) % 24:02d}:00")
    assert m.schedule_allows()
    m.settings.update(schedule_start=f"{(h + 2) % 24:02d}:00", schedule_end=f"{(h + 3) % 24:02d}:00")
    assert not m.schedule_allows()
    m.settings.update(schedule_start=f"{(h - 1) % 24:02d}:00", schedule_end=f"{(h - 2) % 24:02d}:00")  # wraps midnight
    assert m.schedule_allows()


def test_category_dir():
    m = fake_manager()
    assert m.category_dir("C:/dl", "movie.MKV") == (os.path.join("C:/dl", "Videos"), "Videos")
    assert m.category_dir("C:/dl", "setup.exe")[1] == "Programs"
    assert m.category_dir("C:/dl", "notes.xyz") == ("C:/dl", "")
    assert m.category_dir("D:/other", "movie.mkv") == ("D:/other", "")      # user's own folder: untouched
    m.settings["categories_on"] = False
    assert m.category_dir("C:/dl", "movie.mkv") == ("C:/dl", "")
    assert all(e.startswith(".") for exts in CATEGORIES.values() for e in exts)


def test_queue_priority_and_move():
    m = fake_manager()
    ts = []
    for i, p in enumerate(("normal", "low", "high", "normal")):
        t = types.SimpleNamespace(status=engine.QUEUED, priority=p, order=float(i), name=str(i), active=False)
        ts.append(t)
    m.tasks = ts
    assert [t.name for t in m.queue()] == ["2", "0", "3", "1"]
    m.move(ts[3], "top")
    assert [t.name for t in m.queue()] == ["2", "3", "0", "1"]
    m.move(ts[0], "bottom")
    m.move(ts[1], "up")
    assert ts[1].order < ts[0].order


# ---------------------------------------------------------------- routing strategies
def test_strategies_backup_and_mobile():
    m = fake_manager()
    wifi, phone, eth = link("WiFi"), link("Phone", netinfo.USB), link("Eth", netinfo.ETHERNET)
    hm = types.SimpleNamespace(data={})
    hm.get = lambda k: hm.data.setdefault(k, health.LinkHealth())
    m.health = hm
    m.links = lambda: [wifi, phone, eth]
    m.over_limit = lambda k: ""
    assert {l.key for l in m._compute_active()} == {"WiFi", "Phone", "Eth"}
    m.settings["strategy"] = "save_mobile"
    assert {l.key for l in m._compute_active()} == {"WiFi", "Eth"}
    m.settings["strategy"] = "max"
    m.settings["link_prefs"] = {"Eth": {"role": "backup"}}
    assert {l.key for l in m._compute_active()} == {"WiFi", "Phone"}
    wifi.online = phone.online = False                       # main connections fail -> backup takes over
    assert [l.key for l in m._compute_active()] == ["Eth"]
    assert any("backup took over" in r for _, r in m.route_reasons)


def test_strategy_reliable_leaves_out_lossy_link():
    m = fake_manager(strategy="reliable")
    a, b = link("A"), link("B")
    hm = types.SimpleNamespace(data={"A": health.LinkHealth(), "B": health.LinkHealth()})
    hm.get = lambda k: hm.data[k]
    for h in hm.data.values():
        h.up_since = time.time()
    hm.data["A"].samples.extend([20.0] * 20)
    hm.data["B"].samples.extend([20.0, None] * 10)          # 50% loss
    m.health, m.links, m.over_limit = hm, (lambda: [a, b]), (lambda k: "")
    assert [l.key for l in m._compute_active()] == ["A"]


# ---------------------------------------------------------------- health maths
def test_health_numbers():
    h = health.LinkHealth()
    assert h.state == health.DOWN
    h.up_since = time.time()
    h.samples.extend([10, 20, 10, 20, None, 10, 20, 10, 20, 10])
    assert h.latency == pytest.approx(130 / 9)
    assert h.loss == pytest.approx(10.0)
    assert h.jitter == pytest.approx(10.0)
    assert h.state == health.DEGRADED
    assert 0 <= h.score < 100


# ---------------------------------------------------------------- files
def test_sha256_and_free_space(tmp_path):
    p = tmp_path / "f.bin"
    p.write_bytes(os.urandom(5_000_000))
    assert engine.sha256_file(str(p)) == hashlib.sha256(p.read_bytes()).hexdigest()
    assert engine.free_space(str(tmp_path / "missing" / "deeper")) > 0


def test_store_history_and_events(tmp_path):
    s = store.Store(tmp_path / "h.db")
    t = types.SimpleNamespace(id="x1", kind="http", name="a.iso", url="https://a/a.iso", path="C:/a.iso",
                              total=10, added=1.0, finished=2.0, avg_speed=5.0, link_total={"WiFi": 10},
                              sha256="", verify="")
    s.record_download(t)
    t.sha256, t.verify = "ab" * 32, "ok"
    s.update_hash(t)
    h = s.history()
    assert h[0]["name"] == "a.iso" and h[0]["links"] == {"WiFi": 10} and h[0]["verify"] == "ok"
    s.add_event("warn", "WiFi is now degraded")
    assert s.events()[0][2] == "WiFi is now degraded"
    s2 = store.Store(tmp_path / "h.db")          # reopening keeps data, migrations are idempotent
    assert len(s2.history()) == 1


# ---------------------------------------------------------------- updater
@pytest.fixture
def web(tmp_path):
    class H(SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(tmp_path), **k)

        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield tmp_path, f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def test_updater_check_and_verify(web, tmp_path):
    root, base = web
    payload = os.urandom(300_000)
    (root / "setup.exe").write_bytes(payload)
    good = hashlib.sha256(payload).hexdigest()
    man = {"version": "99.0.0", "windows": {"url": f"{base}/setup.exe", "sha256": good},
           "linux": {"url": f"{base}/setup.exe", "sha256": good}}
    (root / "u.json").write_text(json.dumps(man))
    info, msg = updater.check(f"{base}/u.json")
    assert info and info["version"] == "99.0.0"
    path = updater.download(info, folder=str(tmp_path))
    assert open(path, "rb").read() == payload
    info["sha256"] = "0" * 64                                # tampered file must be refused and deleted
    with pytest.raises(ValueError):
        updater.download(info, folder=str(tmp_path / "x") if os.makedirs(tmp_path / "x") is None else None)
    man["version"] = "0.0.1"
    (root / "u.json").write_text(json.dumps(man))
    assert updater.check(f"{base}/u.json")[0] is None        # older: no update
    assert updater.check("http://example.com/u.json")[0] is None   # plain http refused
    assert updater.is_newer("1.10.0", "1.9.9") and not updater.is_newer("1.2.0", "1.2.0")


# ---------------------------------------------------------------- local API security
def test_api_token_and_origin():
    m = fake_manager()
    srv = api.start(0, lambda u, h: None, lambda: None, mgr=m, token="secret-token")
    port = srv.server_address[1]

    def get(path, headers):
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=3) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code
    assert get("/api/status", {}) == 401
    assert get("/api/status", {"Authorization": "Bearer wrong"}) == 401
    assert get("/api/status", {"Authorization": "Bearer secret-token", "Origin": "chrome-extension://x"}) == 401
    assert get("/api/status", {"Authorization": "Bearer secret-token", "Host": "evil.com"}) == 403
    assert get("/ping", {"Origin": "https://evil.com"}) == 403
    assert get("/ping", {}) == 200
    srv.shutdown()


# ---------------------------------------------------------------- end-game: slow pieces move to the fast link
def _endgame_task():
    t = engine.HttpTask.__new__(engine.HttpTask)
    t._lock = threading.Lock()
    t.pending, t._active, t._active_link, t._seg_start, t._wstat = [], {}, {}, {}, {}
    t._running, t.link_speed, t._steal_logged = {"fast": 3, "slow": 2}, {"fast": 6e6, "slow": 1e5}, True
    t._lrate = {"fast": 2e6, "slow": 2e4}
    t._resp, t._refresh, t._wwin, t._slow_since, t._refreshed, t._avoid, t._wd_t = {}, set(), {}, {}, {}, {}, 0.0
    t._lhist, t._answered, t._ctl = {}, set(), {}
    t._links = lambda: []
    from types import SimpleNamespace
    t.mgr = SimpleNamespace(nm=lambda k: k)
    return t


def test_endgame_takeover_from_slow_link():
    t = _endgame_task()
    now = time.time()
    t._active = {1: [0, 999_999], 2: [1_000_000, 1_099_999]}          # 1 MB left on slow, 100 KB on slow
    t._active_link = {1: "slow", 2: "slow"}
    t._wstat = {1: [200_000, now - 10], 2: [50_000, now - 10]}       # both crawl at 20 KB/s / 5 KB/s
    assert t._stealable()
    seg = t._take(9, "fast")
    assert seg == [0, 999_999] and t._active[1][1] < t._active[1][0]   # whole rest taken, slow stream stops
    seg2 = t._take(10, "fast")
    assert seg2 == [1_000_000, 1_099_999]


def test_endgame_split_between_equal_links():
    t = _endgame_task()
    t._lrate = {"a": 1e6, "b": 1e6}
    t._active = {1: [0, 9_999_999]}
    t._active_link = {1: "a"}
    t._wstat = {1: [1_000_000, time.time() - 1]}
    seg = t._take(2, "b")
    assert 4_000_000 < seg[0] < 6_000_000 and t._active[1][1] == seg[0] - 1   # roughly half each


def test_endgame_leaves_nearly_done_piece_alone():
    t = _endgame_task()
    t._active = {1: [0, 99_999]}                                          # 100 KB at 2 MB/s = 0.05 s
    t._active_link = {1: "fast"}
    t._wstat = {1: [4_000_000, time.time() - 2]}
    assert t._take(2, "fast") is None and not t._stealable()


def test_torrent_file_tree_folders_and_priorities():
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import Qt
    app = QApplication.instance() or QApplication([])
    from ezy.pages import TorrentFileTree, is_pad_file
    assert is_pad_file("Course/.pad/28672") and is_pad_file("x/_____padding_file_0") and not is_pad_file("a/b.mp4")
    t = TorrentFileTree()
    files = [("C/a/x.mp4", 100, 0, 7), ("C/.pad/1", 5, 0, 0), ("C/a/y.srt", 10, 0, 4), ("C/b/sub/z.mp4", 100, 0, 0)]
    t.set_files(files)
    assert t.real_count() == 3                                  # padding file hidden
    names = {it.text(0): it for it in t._folders}
    assert set(names) == {"C", "a", "b", "sub"}                 # nested folders shown
    assert names["C"].checkState(0) == Qt.PartiallyChecked
    assert names["b"].checkState(0) == Qt.Unchecked
    names["b"].setCheckState(0, Qt.Checked)                     # ticking a folder ticks everything inside
    assert t.prios() == [7, 0, 4, 4]                            # keeps High, pad untouched, new file Normal
    names["a"].setCheckState(0, Qt.Unchecked)
    assert t.prios() == [0, 0, 0, 4]


def test_download_file_names():
    from ezy.engine import name_from_response

    class R:
        def __init__(self, url, ctype, cd=""):
            self.url, self.headers = url, {"Content-Type": ctype, "Content-Disposition": cd}
    cases = [("https://smrutiranjan30.github.io/ezy-internet/", "text/html; charset=utf-8", "", "ezy-internet.html"),
             ("https://example.com/", "text/html", "", "example.html"),
             ("https://x.org/rfc/rfc9110.pdf", "application/pdf", "", "rfc9110.pdf"),
             ("https://x.com/get?id=5", "application/zip", "", "get.zip"),
             ("https://x.com/file", "application/octet-stream", "", "file"),
             ("https://x.com/dl", "application/zip", 'attachment; filename="Report 2026.zip"', "Report 2026.zip")]
    for url, ct, cd, want in cases:
        assert name_from_response(R(url, ct, cd), url) == want, (url, want)


def test_shared_line_by_router_or_public_ip():
    from types import SimpleNamespace as NS
    from ezy.manager import Manager
    L = lambda k, gw: NS(key=k, gateway=gw, usable=True)
    m = NS(public_ip={"eth": "203.0.113.10", "wifi": "203.0.113.77", "phone": "198.51.100.5"},
           links=lambda: [L("eth", "192.168.1.1"), L("wifi", "192.168.1.1"), L("phone", "10.20.30.1")])
    assert Manager.shared_groups(m) == [["eth", "wifi"]]          # same router, different carrier-NAT IPs
    m.public_ip = {"a": "1.2.3.4", "b": "1.2.3.4"}
    m.links = lambda: [L("a", "192.168.1.1"), L("b", "10.0.0.1")]
    assert Manager.shared_groups(m) == [["a", "b"]]                # same public IP


class _Resp:
    closed = False

    def close(self):
        self.closed = True


def _watch(t, wids, speeds, secs, monkeypatch, link_of):
    """Run the watchdog for `secs` simulated seconds; each worker receives speeds[wid] bytes per second."""
    clock = [1000.0]
    monkeypatch.setattr(engine.time, "time", lambda: clock[0])
    t._active = {w: [w * 10_000_000, w * 10_000_000 + 9_999_999] for w in wids}
    t._active_link = {w: link_of[w] for w in wids}
    t._wstat = {w: [0, clock[0]] for w in wids}
    t._resp = {w: _Resp() for w in wids}
    t._log = lambda *a, **k: None
    for _ in range(secs):
        clock[0] += 1.0
        for w in wids:
            t._wstat[w][0] += speeds[w]
        t._watchdog()
    return {w: t._resp[w].closed for w in wids}


def test_watchdog_reconnects_a_stuck_stream_only(monkeypatch):
    t = _endgame_task()
    closed = _watch(t, [1, 2, 3], {1: 2_000_000, 2: 2_000_000, 3: 20_000}, 14, monkeypatch,
                    {1: "wifi", 2: "wifi", 3: "wifi"})
    assert closed == {1: False, 2: False, 3: True}               # 1% of its siblings: fresh connection


def test_watchdog_never_compares_slow_link_with_fast_one(monkeypatch):
    t = _endgame_task()
    closed = _watch(t, [1, 2, 3], {1: 3_000_000, 2: 40_000, 3: 38_000}, 14, monkeypatch,
                    {1: "wifi", 2: "phone", 3: "phone"})
    assert not any(closed.values())                              # the phone is slow, but evenly: leave it


def test_failed_piece_goes_to_another_network(monkeypatch):
    t = _endgame_task()
    monkeypatch.setattr(t, "_links", lambda: [1, 2])
    t.pending = [[0, 99], [100, 199]]
    t._avoid = {99: "phone"}
    assert t._take(5, "phone") == [100, 199]                     # the phone skips the piece it failed on
    assert t._take(6, "wifi") == [0, 99]


def test_watchdog_uses_finished_piece_speed_as_reference(monkeypatch):
    t = _endgame_task()
    t._lrate = {"wifi": 3_000_000}                               # its streams usually do 3 MB/s per piece
    closed = _watch(t, [1], {1: 8_000}, 14, monkeypatch, {1: "wifi"})
    assert closed == {1: True}                                   # alone, but at 0.3% of normal: reconnect


def test_watchdog_reference_ignores_a_few_stuck_pieces(monkeypatch):
    t = _endgame_task()
    t._lrate = {"wifi": 50_000}                                  # average dragged down by stuck pieces
    t._lhist = {"wifi": [1e6] * 12 + [8e3] * 4}                  # but most pieces ran at 1 MB/s
    closed = _watch(t, [1], {1: 8_000}, 14, monkeypatch, {1: "wifi"})
    assert closed == {1: True}


def test_stream_count_doubles_only_when_all_receive_and_backs_off(monkeypatch):
    from types import SimpleNamespace
    t = _endgame_task()
    clock = [100.0]
    monkeypatch.setattr(engine.time, "time", lambda: clock[0])
    t.link_speed = {"wifi": 5e6}
    t.mgr = SimpleNamespace(nm=lambda k: k, pref=lambda k: {}, settings={})
    t._log = lambda *a, **k: None
    assert t._auto_tune("wifi") == 4
    t._active_link = {w: "wifi" for w in range(1, 5)}
    t._wstat = {w: [0, 99.0] for w in range(1, 5)}
    clock[0] += 3
    assert t._auto_tune("wifi") == 4                             # streams not answered yet: stay
    t._answered = {1, 2, 3, 4}
    clock[0] += 3
    assert t._auto_tune("wifi") == 8                             # all receiving: double
    t._refused("wifi")
    assert t._ctl["wifi"]["n"] == 4 and t._ctl["wifi"]["cap"] == 4   # server refused: halve the ceiling
    clock[0] += 61
    t._auto_tune("wifi")
    assert t._ctl["wifi"]["cap"] == 5                            # one more after a quiet minute
