import os
import subprocess
import sys
import threading

from PySide6.QtCore import QObject, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFontMetrics, QGuiApplication
from PySide6.QtCore import Property, QEasingCurve, QPropertyAnimation
from PySide6.QtCore import QTime
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QMenu, QMessageBox,
                               QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QTimeEdit, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from . import engine, netinfo
from . import theme as T
from .icons import icon, pixmap
from . import integration
from . import health as H
from .i18n import tr
from .manager import PALETTE, STRATEGIES, classify_input, fmt_mb
from .widgets import (CountLabel, Dot, PieceMap, PieceStrip, ShareBar, SmoothProgress, Sparkline, SpeedGraph, Toggle, fade_in,
                      fmt_bytes, fmt_eta, fmt_mbps, fmt_speed)


def label(text="", name=None, wrap=False):
    l = QLabel(text)
    if name:
        l.setObjectName(name)
    l.setWordWrap(wrap)
    return l


def card():
    f = QFrame()
    f.setObjectName("Card")
    return f


def btn(text="", ico=None, name=None, tip=None, color=None):
    b = QPushButton(text)
    if name:
        b.setObjectName(name)
    if ico:
        b.setIcon(icon(ico, color, 18))
        b.setIconSize(QSize(18, 18))
    if tip:
        b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    return b


def icon_label(name, color, size=20):
    l = QLabel()
    l.setPixmap(pixmap(name, color, size))
    l.setFixedSize(size, size)
    return l


def open_path(path):
    QDesktopServices.openUrl(QUrl.fromLocalFile(path))


def reveal(path):
    if sys.platform.startswith("win") and os.path.exists(path):
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    else:
        open_path(os.path.dirname(path) if os.path.exists(path) and not os.path.isdir(path) else path)


class ElideLabel(QLabel):
    def __init__(self, text="", name=None):
        super().__init__()
        if name:
            self.setObjectName(name)
        self._full = text
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(40)
        self.setText2(text)

    def setText2(self, t):
        if t != self._full or not self.text():
            self._full = t
            self._elide()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._elide()

    def _elide(self):
        self.setText(QFontMetrics(self.font()).elidedText(self._full, Qt.ElideMiddle, max(self.width(), 40)))
        self.setToolTip(self._full)


def link_colors(links):
    return {l.key: l.color or T.KIND_COLORS.get(l.kind, T.ACCENT) for l in links}


# =====================================================================  Downloads
class DownloadRow(QFrame):
    def __init__(self, page, task):
        super().__init__()
        self.page, self.task = page, task
        self.setObjectName("Row")
        self.setAttribute(Qt.WA_Hover)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 12, 10, 12)
        lay.setSpacing(14)

        self.badge = QLabel()
        self.badge.setFixedSize(44, 44)
        self.badge.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.badge)

        mid = QVBoxLayout()
        mid.setSpacing(6)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.name = ElideLabel(task.name)
        self.name.setStyleSheet("font-size: 14px; font-weight: 600;")
        top.addWidget(self.name, 1)
        self.state = QLabel()
        self.state.setFixedHeight(22)
        top.addWidget(self.state, 0, Qt.AlignVCenter)
        mid.addLayout(top)
        self.bar = SmoothProgress(height=6)
        mid.addWidget(self.bar)
        strip = QHBoxLayout()
        strip.setSpacing(10)
        self.strip = PieceStrip()
        strip.addWidget(self.strip, 1)
        self.strip_leg = QLabel()
        self.strip_leg.setTextFormat(Qt.RichText)
        self.strip_leg.setStyleSheet("font-size:11px;")
        strip.addWidget(self.strip_leg)
        self.strip_box = QWidget()
        self.strip_box.setLayout(strip)
        strip.setContentsMargins(0, 0, 0, 0)
        self.strip_box.hide()
        mid.addWidget(self.strip_box)
        self.meta = ElideLabel("", "Faint")
        mid.addWidget(self.meta)
        self.note = ElideLabel("")
        self.note.hide()
        mid.addWidget(self.note)
        lay.addLayout(mid, 1)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Click to see pieces, connections and live details")

        right = QVBoxLayout()
        right.setSpacing(0)
        self.speed = QLabel()
        self.speed.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.speed.setStyleSheet("font-size: 14px; font-weight: 600;")
        self.speed.setMinimumWidth(110)
        self.sub = label("", "Faint")
        self.sub.setAlignment(Qt.AlignRight)
        right.addStretch()
        right.addWidget(self.speed)
        right.addWidget(self.sub)
        right.addStretch()
        lay.addLayout(right)

        self.b_toggle = btn(ico="pause", name="Icon", tip="Pause")
        self.b_folder = btn(ico="folder", name="Icon", tip="Show in folder", color=T.MUTED)
        self.b_remove = btn(ico="close", name="Icon", tip="Remove", color=T.MUTED)
        for b in (self.b_toggle, self.b_folder, self.b_remove):
            lay.addWidget(b)
        self.b_toggle.clicked.connect(self._toggle)
        self.b_folder.clicked.connect(self._folder)
        self.b_remove.clicked.connect(lambda: page.remove_task(task))
        self._last_icon = None
        self.refresh(link_colors(page.mgr.links()))

    def resizeEvent(self, e):
        # narrow (details panel open): give the file name the room; folder and Mbps are in the panel
        compact = self.width() < 800
        if compact != getattr(self, "_compact", None):
            self._compact = compact
            self.sub.setVisible(not compact)
            self.b_folder.setVisible(not compact)
            self.speed.setMinimumWidth(72 if compact else 110)
        super().resizeEvent(e)

    def enterEvent(self, e):
        self.setProperty("hover", True)
        self.style().polish(self)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.setProperty("hover", False)
        self.style().polish(self)
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.page.show_detail(self.task)
        super().mousePressEvent(e)

    def set_selected(self, on):
        self.setStyleSheet(f"#Row {{ border: 1px solid {T.ACCENT_DK}; background: {T.SURFACE2}; }}" if on else "")

    def mouseDoubleClickEvent(self, e):
        if self.task.status in (engine.DONE, engine.SEEDING) and self.task.path and os.path.exists(self.task.path):
            open_path(self.task.path)

    def contextMenuEvent(self, e):
        t = self.task
        mgr = self.page.mgr
        m = QMenu(self)
        if t.status in (engine.DONE, engine.SEEDING):
            m.addAction(icon("file", T.TEXT, 16), tr("Open"), lambda: open_path(t.path))
        m.addAction(icon("folder", T.TEXT, 16), tr("Show in folder"), self._folder)
        src = getattr(t, "url", None) or getattr(t, "source", "")
        m.addAction(icon("copy", T.TEXT, 16), tr("Copy link"), lambda: QGuiApplication.clipboard().setText(src))
        if t.kind == "http" and t.status not in (engine.DONE,):
            m.addAction(icon("link", T.ACCENT if getattr(t, "expired", False) else T.TEXT, 16), tr("Replace link…"),
                        lambda: self.page.replace_link(t))
        if t.status in (engine.QUEUED, engine.PAUSED) and not mgr.schedule_allows():
            m.addAction(icon("bolt", T.ACCENT, 16), tr("Start now (ignore schedule)"), lambda: mgr.resume(t, force=True))
        if t.status not in (engine.DONE, engine.SEEDING):
            m.addSeparator()
            pm = m.addMenu(icon("list", T.TEXT, 16), tr("Priority"))
            for key, txt in (("high", "High"), ("normal", "Normal"), ("low", "Low")):
                a = pm.addAction(tr(txt), lambda k=key: mgr.set_priority(t, k))
                a.setCheckable(True)
                a.setChecked(t.priority == key)
            qm = m.addMenu(icon("up", T.TEXT, 16), tr("Move up") + " / " + tr("Move down"))
            for key, txt, ic in (("top", "Move to top", "up"), ("up", "Move up", "up"), ("down", "Move down", "down"),
                                 ("bottom", "Move to bottom", "down")):
                qm.addAction(icon(ic, T.TEXT, 16), tr(txt), lambda k=key: mgr.move(t, k))
            m.addAction(icon("gauge", T.TEXT, 16), tr("Speed limit…") + (f"  ({t.limit_kbs} KB/s)" if t.limit_kbs else ""),
                        lambda: self.page.set_task_limit(t))
        if t.kind == "torrent":
            if t.status == engine.CHOOSE or (t.handle is not None and t.files()):
                m.addAction(icon("list", T.TEXT, 16), tr("Choose files…"), lambda: self.page.choose_files(t))
            if t.status not in (engine.DONE, engine.SEEDING):
                a = m.addAction(icon("play", T.TEXT, 16), tr("Watch while downloading"), lambda: t.set_stream(not t.stream))
                a.setCheckable(True)
                a.setChecked(t.stream)
            if t.handle is not None:
                m.addAction(icon("check", T.TEXT, 16), tr("Re-check pieces"), t.recheck)
        elif t.status == engine.DONE:
            m.addAction(icon("shield", T.TEXT, 16), tr("Verify file (SHA-256)…"), lambda: self.page.verify_task(t))
        m.addSeparator()
        m.addAction(icon("close", T.TEXT, 16), tr("Remove from list"), lambda: self.page.remove_task(t))
        m.addAction(icon("trash", T.BAD, 16), tr("Remove and delete file"), lambda: self.page.remove_task(t, True))
        m.exec(e.globalPos())

    def _toggle(self):
        t = self.task
        if t.status == engine.CHOOSE:
            self.page.choose_files(t)
        elif t.status in (engine.PAUSED, engine.FAILED):
            self.page.mgr.resume(t)
        elif t.status in (engine.DONE, engine.SEEDING):
            if t.path and os.path.exists(t.path):
                open_path(t.path)
        else:
            self.page.mgr.pause(t)

    def _folder(self):
        t = self.task
        p = t.path if t.path and os.path.exists(t.path) else (t.path + ".ezpart" if t.path and os.path.exists(t.path + ".ezpart") else t.save_dir)
        reveal(p)

    def _badge(self):
        t = self.task
        if t.kind == "torrent":
            txt, col = "TOR", T.ACCENT
        else:
            ext = os.path.splitext(t.name)[1][1:].upper()[:4] or "FILE"
            txt, col = ext, T.MUTED
        return txt, col

    def refresh(self, colors):
        t = self.task
        txt, col = self._badge()
        self.badge.setText(txt)
        self.badge.setStyleSheet(f"background:{T.SURFACE3}; border:1px solid {T.BORDER2}; border-radius:10px;"
                                 f"color:{col}; font-weight:700; font-size:11px; letter-spacing:0.5px;")
        self.name.setText2(t.name)
        status = t.status
        if status == engine.QUEUED and not t.force and not self.page.mgr.schedule_allows():
            status = "Scheduled"
        sc = T.STATUS_COLORS.get(status, T.MUTED)
        extra = ""
        if t.priority != "normal" and t.status not in (engine.DONE, engine.SEEDING):
            extra = "  ·  " + ("▲ " + tr("High") if t.priority == "high" else "▼ " + tr("Low"))
        if t.verify == "ok":
            extra += "  ·  ✓ " + tr("Verified")
        elif t.verify == "mismatch":
            extra += "  ·  ⚠ SHA-256"
            sc = T.BAD
        elif t.verify == "computing":
            extra += f"  ·  SHA-256 {t.verify_progress * 100:.0f}%"
        self.state.setText(tr(status) + extra)
        self.state.setStyleSheet(f"color:{sc}; font-size:11px; font-weight:600; padding:0 9px; border-radius:11px;"
                                 f"background:{T.SURFACE2}; border:1px solid {T.BORDER};")
        segs = None
        if t.link_total:
            segs = [(v, colors.get(k, T.MUTED)) for k, v in sorted(t.link_total.items()) if v > 0]
        bar_col = T.GOOD if t.status in (engine.DONE, engine.SEEDING) else T.BAD if t.status == engine.FAILED else T.ACCENT
        if t.status in (engine.DONE, engine.SEEDING, engine.FAILED, engine.PAUSED):
            segs = segs if t.status == engine.PAUSED else [(1, bar_col)]
        self.bar.setValue(t.progress, segs, active=t.active and t.speed > 0, color=bar_col)
        # live pieces: which connection is downloading which part of the file
        live = t.status in (engine.DOWNLOADING, engine.CONNECTING)
        cells = []
        if live:
            try:
                cells = t.piece_map(max(40, min(240, self.strip.width() // 3)))
            except Exception:
                cells = []
        self.strip_box.setVisible(bool(cells))
        if cells:
            self.strip.set_cells(cells, colors)
            busy = {}
            for _, k in cells:
                if k:
                    busy[k] = busy.get(k, 0) + 1
            self.strip_leg.setText("&nbsp;&nbsp;".join(
                f"<span style='color:{colors.get(k, T.MUTED)};'>■</span> "
                f"<span style='color:{T.MUTED};'>{_html_esc(self.page.mgr.nm(k))}</span>" for k, v in sorted(busy.items()))
                or f"<span style='color:{T.FAINT};'>waiting for data</span>")
            self.strip_leg.setToolTip("Coloured squares in the strip = parts being downloaded now by that connection")

        size = f"{fmt_bytes(t.done)} of {fmt_bytes(t.total)}" if t.total else fmt_bytes(t.done)
        parts = []
        if t.status == engine.FAILED:
            parts = [t.error or "Failed"]
        elif t.status == engine.CHOOSE:
            parts = [f"{len(t.files())} files in this torrent - click 'Choose files' to start"]
        elif t.status in (engine.DONE, engine.SEEDING):
            parts = [fmt_bytes(t.total), os.path.dirname(t.path) if t.path else t.save_dir]
            if t.avg_speed:
                parts.append(f"average {fmt_speed(t.avg_speed)}")
        else:
            parts.append(size)
            if t.total:
                parts.append(f"{t.progress * 100:.1f}%")
            if t.kind == "torrent":
                parts.append(f"{t.peers} peers · {t.seeds} seeds")
            live = [k for k, v in sorted(t.link_speed.items(), key=lambda x: -x[1]) if v > 1024]
            if live:
                parts.append(f"via {len(live)} connection{'s' if len(live) != 1 else ''}: "
                             + ", ".join(self.page.mgr.nm(k) for k in live))
            if t.active:
                parts.append("ETA " + fmt_eta(t.eta))
        self.meta.setText2("  ·  ".join(parts))
        notes = [n for n in t.notices() if n[0] in ("warn", "bad")] or t.notices()
        if notes and t.active:
            lvl, txt = notes[0]
            c = {"warn": T.ACCENT, "bad": T.BAD, "good": T.GOOD}.get(lvl, T.MUTED)
            self.note.setText2(("⚠  " if lvl in ("warn", "bad") else "ℹ  ") + txt)
            self.note.setStyleSheet(f"color:{c}; font-size:12px;")
            self.note.show()
        else:
            self.note.hide()

        if t.active:
            self.speed.setText(fmt_speed(t.speed))
            self.speed.setStyleSheet(f"font-size:14px; font-weight:600; color:{T.TEXT};")
            self.sub.setText(fmt_mbps(t.speed) + (f"  ↑ {fmt_speed(t.up_speed)}" if t.kind == "torrent" and t.up_speed > 1024 else ""))
        else:
            self.speed.setText("")
            self.sub.setText("")
        want = ("list" if t.status == engine.CHOOSE else "play" if t.status in (engine.PAUSED, engine.FAILED) else
                "file" if t.status in (engine.DONE, engine.SEEDING) else "pause")
        if want != self._last_icon:
            self._last_icon = want
            self.b_toggle.setIcon(icon(want, T.ACCENT if want in ("play", "list") else T.TEXT, 18))
            self.b_toggle.setToolTip({"play": "Resume", "pause": "Pause", "file": "Open file",
                                      "list": tr("Choose files…")}[want])


class DownloadsPage(QWidget):
    def __init__(self, mgr, window):
        super().__init__()
        self.mgr, self.win = mgr, window
        self.rows = {}
        self.filter = "all"
        self._clip_seen = set()
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 20)
        root.setSpacing(16)

        head = QHBoxLayout()
        tt = QVBoxLayout()
        tt.setSpacing(2)
        tt.addWidget(label(tr("Downloads"), "H1"))
        self.subtitle = label("", "Muted")
        tt.addWidget(self.subtitle)
        head.addLayout(tt)
        head.addStretch()
        slow = QFrame()
        slow.setObjectName("SegBox")
        sl0 = QHBoxLayout(slow)
        sl0.setContentsMargins(12, 6, 10, 6)
        sl0.setSpacing(10)
        sl0.addWidget(icon_label("gauge", T.MUTED, 16))
        sv0 = QVBoxLayout()
        sv0.setSpacing(0)
        sv0.addWidget(label(tr("Slow mode")))
        self.slow_info = label("", "Faint")
        sv0.addWidget(self.slow_info)
        sl0.addLayout(sv0)
        self.slow_toggle = Toggle(bool(mgr.settings.get("slow_mode")))
        self.slow_toggle.setToolTip("Cap all downloads so video calls and browsing stay smooth")
        self.slow_toggle.toggled.connect(self.set_slow)
        sl0.addWidget(self.slow_toggle)
        head.addWidget(slow)
        self.b_when = btn("", "power", "Ghost", tip=tr("When finished"))
        self.b_when.setMinimumHeight(44)
        wm = QMenu(self.b_when)
        for key, txt in (("nothing", "Do nothing"), ("sleep", "Sleep"), ("shutdown", "Shut down")):
            wm.addAction(tr(txt), lambda k=key: self.set_when_done(k))
        self.b_when.setMenu(wm)
        head.addWidget(self.b_when)
        root.addLayout(head)

        # "computer will shut down" countdown
        self.when_bar = QFrame()
        self.when_bar.setObjectName("Clip")
        wbl = QHBoxLayout(self.when_bar)
        wbl.setContentsMargins(12, 8, 8, 8)
        wbl.addWidget(icon_label("power", T.ACCENT, 16))
        self.when_text = label("", wrap=True)
        wbl.addWidget(self.when_text, 1)
        wc = btn(tr("Cancel"), "close", "Primary", color=T.ON_ACCENT)
        wc.clicked.connect(lambda: (self.mgr.cancel_when_done(), self.win.toast("Cancelled. The computer stays on.")))
        wbl.addWidget(wc)
        self.when_bar.hide()
        root.addWidget(self.when_bar)

        # magnet links open in another app
        self.mag = QFrame()
        self.mag.setObjectName("Clip")
        mgl = QHBoxLayout(self.mag)
        mgl.setContentsMargins(12, 8, 8, 8)
        mgl.addWidget(icon_label("magnet", T.ACCENT, 16))
        self.mag_text = label("", wrap=True)
        mgl.addWidget(self.mag_text, 1)
        mb = btn("Use Ezy for magnet links", "magnet", "Primary", color=T.ON_ACCENT)
        mb.clicked.connect(self._take_magnets)
        mgl.addWidget(mb)
        mn = btn("Not now", name="Ghost")
        mn.clicked.connect(lambda: (self.mgr.settings.__setitem__("magnet_prompt_off", True),
                                    self.mgr.save_settings(), self.mag.hide()))
        mgl.addWidget(mn)
        self.mag.hide()
        root.addWidget(self.mag)
        QTimer.singleShot(1500, self._check_magnets)

        # schedule banner
        self.sched = QFrame()
        self.sched.setObjectName("Clip")
        shl = QHBoxLayout(self.sched)
        shl.setContentsMargins(12, 8, 8, 8)
        shl.addWidget(icon_label("info", T.ACCENT, 16))
        self.sched_text = label("", wrap=True)
        shl.addWidget(self.sched_text, 1)
        sb = btn("Start all now", "play", "Ghost")
        sb.clicked.connect(lambda: [self.mgr.resume(t, force=True) for t in self.mgr.tasks
                                    if t.status in (engine.QUEUED, engine.PAUSED)])
        shl.addWidget(sb)
        self.sched.hide()
        root.addWidget(self.sched)

        # address bar
        addr = QHBoxLayout()
        addr.setSpacing(10)
        wrap = QWidget()
        wl = QHBoxLayout(wrap)
        wl.setContentsMargins(0, 0, 0, 0)
        self.addr = QLineEdit()
        self.addr.setObjectName("Address")
        self.addr.setPlaceholderText(tr("Paste a download link, magnet link or .torrent address, then press Enter"))
        self.addr.returnPressed.connect(self.add_from_bar)
        wl.addWidget(self.addr)
        ic = icon_label("link", T.FAINT, 18)
        ic.setParent(self.addr)
        ic.move(14, 14)
        addr.addWidget(wrap, 1)
        b_paste = btn(tr("Paste"), "copy", tip="Paste from clipboard")
        b_paste.setMinimumHeight(46)
        b_paste.clicked.connect(self.paste)
        addr.addWidget(b_paste)
        b_tor = btn(tr("Open .torrent"), "magnet")
        b_tor.setMinimumHeight(46)
        b_tor.clicked.connect(self.open_torrent)
        addr.addWidget(b_tor)
        b_many = btn(tr("Add many"), "list", tip="Paste a list of links, one per line")
        b_many.setMinimumHeight(46)
        b_many.clicked.connect(lambda: self.add_many())
        addr.addWidget(b_many)
        b_go = btn(tr("Download"), "download", "Primary", color=T.ON_ACCENT)
        b_go.setMinimumHeight(46)
        b_go.setMinimumWidth(130)
        b_go.clicked.connect(self.add_from_bar)
        addr.addWidget(b_go)
        root.addLayout(addr)

        # clipboard suggestion
        self.clip = QFrame()
        self.clip.setObjectName("Clip")
        cl = QHBoxLayout(self.clip)
        cl.setContentsMargins(12, 8, 8, 8)
        cl.addWidget(icon_label("copy", T.ACCENT, 16))
        self.clip_text = ElideLabel("")
        cl.addWidget(self.clip_text, 1)
        cb = btn("Download it", "download", "Primary", color=T.ON_ACCENT)
        cb.setMinimumHeight(30)
        cb.clicked.connect(self._clip_accept)
        cl.addWidget(cb)
        cx = btn(ico="close", name="Icon", color=T.MUTED)
        cx.clicked.connect(self._clip_dismiss)
        cl.addWidget(cx)
        self.clip.hide()
        root.addWidget(self.clip)

        # overview
        ov = card()
        ol = QHBoxLayout(ov)
        ol.setContentsMargins(20, 16, 20, 16)
        ol.setSpacing(24)
        left = QVBoxLayout()
        left.setSpacing(4)
        left.addWidget(label(tr("COMBINED SPEED"), "Faint"))
        self.big = CountLabel(fmt_speed)
        self.big.setObjectName("Big")
        left.addWidget(self.big)
        self.big_mbps = CountLabel(fmt_mbps)
        self.big_mbps.setObjectName("Muted")
        left.addWidget(self.big_mbps)
        self.idle_note = label("Nothing is downloading in Ezy right now. This is the normal traffic of your "
                               "computer (browser, Windows, other apps).", "Faint", wrap=True)
        self.idle_note.hide()
        left.addWidget(self.idle_note)
        left.addSpacing(8)
        self.chips = QVBoxLayout()
        self.chips.setSpacing(6)
        left.addLayout(self.chips)
        left.addStretch()
        lw = QWidget()
        lw.setLayout(left)
        lw.setFixedWidth(270)
        ol.addWidget(lw)
        self.graph = SpeedGraph()
        self.graph.setMinimumHeight(150)
        ol.addWidget(self.graph, 1)
        root.addWidget(ov)

        # filter
        fl = QHBoxLayout()
        seg = QFrame()
        seg.setObjectName("SegBox")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(3, 3, 3, 3)
        sl.setSpacing(2)
        self.seg_btns = {}
        for key, txt in (("all", "All"), ("active", "Active"), ("paused", "Paused"), ("done", "Completed"),
                         ("failed", "Failed"), ("scheduled", "Scheduled")):
            b = QPushButton(tr(txt))
            b.setObjectName("Seg")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.set_filter(k))
            sl.addWidget(b)
            self.seg_btns[key] = b
        self.seg_btns["all"].setChecked(True)
        fl.addWidget(seg)
        fl.addStretch()
        self.b_pause_all = btn(tr("Pause all"), "pause", "Ghost")
        self.b_pause_all.clicked.connect(lambda: [self.mgr.pause(t) for t in self.mgr.tasks if t.active or t.status == engine.QUEUED])
        self.b_resume_all = btn(tr("Resume all"), "play", "Ghost")
        self.b_resume_all.clicked.connect(lambda: [self.mgr.resume(t) for t in self.mgr.tasks if t.status == engine.PAUSED])
        self.b_clear = btn(tr("Clear completed"), "check", "Ghost")
        self.b_clear.clicked.connect(lambda: [self.mgr.remove(t) for t in list(self.mgr.tasks) if t.status == engine.DONE])
        for b in (self.b_pause_all, self.b_resume_all, self.b_clear):
            fl.addWidget(b)
        root.addLayout(fl)

        # list
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        self.list = QVBoxLayout(inner)
        self.list.setContentsMargins(0, 0, 6, 0)
        self.list.setSpacing(8)
        self.empty = QWidget()
        el = QVBoxLayout(self.empty)
        el.setAlignment(Qt.AlignCenter)
        ei = icon_label("download", T.FAINT, 44)
        el.addWidget(ei, 0, Qt.AlignHCenter)
        el.addWidget(label(tr("No downloads yet"), "H2"), 0, Qt.AlignHCenter)
        el.addWidget(label(tr("Paste any link or magnet above. Every connected network is used together."), "Muted"), 0, Qt.AlignHCenter)
        self.list.addWidget(self.empty)
        self.list.addStretch()
        self.scroll.setWidget(inner)
        body = QHBoxLayout()
        body.setSpacing(12)
        body.addWidget(self.scroll, 1)
        self.detail = DetailPanel(self)
        body.addWidget(self.detail)
        root.addLayout(body, 1)
        self.setAcceptDrops(True)
        self._detail_tick = 0

    # ------------------------------------------------------------ actions
    def set_filter(self, key):
        self.filter = key
        for k, b in self.seg_btns.items():
            b.setChecked(k == key)
        self.update_view()

    def paste(self):
        txt = QGuiApplication.clipboard().text().strip()
        if len(classify_found(txt)) > 1:
            self.add_many(txt)
            return
        self.addr.setText(txt)
        self.addr.setFocus()

    def add_many(self, text=""):
        d = QDialog(self)
        d.setWindowTitle(tr("Add many"))
        d.setMinimumSize(620, 420)
        v = QVBoxLayout(d)
        v.setContentsMargins(20, 18, 20, 16)
        v.addWidget(label(tr("Add many"), "H2"))
        v.addWidget(label("Paste links, magnets or .torrent addresses, one per line (or mixed with other text - "
                          "every link found is added).", "Muted", wrap=True))
        ed = QPlainTextEdit(text)
        v.addWidget(ed, 1)
        info = label("", "Faint")
        v.addWidget(info)
        import re as _re

        def found():
            items = _re.findall(r"(magnet:\?\S+|(?:https?|ftp)://\S+)", ed.toPlainText())
            return list(dict.fromkeys(i.rstrip(".,;)]>\"'") for i in items))
        ed.textChanged.connect(lambda: info.setText(f"{len(found())} links found"))
        info.setText(f"{len(found())} links found")
        br = QHBoxLayout()
        pb = btn(tr("Paste"), "copy")
        pb.clicked.connect(lambda: ed.appendPlainText(QGuiApplication.clipboard().text()))
        br.addWidget(pb)
        br.addStretch()
        c = btn(tr("Cancel"), name="Ghost")
        c.clicked.connect(d.reject)
        br.addWidget(c)
        ok = btn(tr("Download"), "download", "Primary", color=T.ON_ACCENT)
        ok.clicked.connect(d.accept)
        br.addWidget(ok)
        v.addLayout(br)
        if d.exec() != QDialog.Accepted:
            return
        added, errors = 0, []
        for u in found():
            kind, _ = classify_input(u)
            if kind == "torrent-url":
                threading.Thread(target=self._add_bg, args=(u,), daemon=True).start()
                added += 1
                continue
            try:
                self.mgr.add(u)
                added += 1
            except Exception as ex:
                errors.append(str(ex))
        self.win.toast(f"Added {added} download{'s' if added != 1 else ''}" +
                       (f" ({len(errors)} skipped: {errors[0]})" if errors else ""), error=bool(errors) and not added)

    def set_when_done(self, mode):
        self.mgr.settings["when_done"] = mode
        self.mgr.save_settings()
        self.mgr.when_done_due = None
        self.win.toast({"nothing": "When finished: do nothing",
                        "sleep": "The computer will sleep when all downloads finish",
                        "shutdown": "The computer will shut down when all downloads finish"}[mode])

    def set_task_limit(self, task):
        v, ok = QInputDialog.getInt(self, tr("Speed limit…"), f"Maximum speed for “{task.name}” in KB/s\n(0 = no limit)",
                                    int(task.limit_kbs), 0, 10_000_000, 100)
        if ok:
            task.set_limit(v)
            self.mgr.save_soon()
            self.win.toast(f"Speed limit set to {v} KB/s" if v else "Speed limit removed")

    def verify_task(self, task):
        VerifyDialog(self, task).exec()

    def choose_files(self, task):
        if task.files():
            FileChooser(self, task).exec()
        else:
            self.win.toast("The file list is not available yet (waiting for metadata).", error=True)

    def add_from_bar(self):
        text = self.addr.text().strip()
        if "\n" in text or len(classify_found(text)) > 1:
            self.add_many(text)
            self.addr.clear()
            return
        if not text:
            self.paste()
            text = self.addr.text().strip()
            if not text:
                return
        if self.add(text):
            self.addr.clear()

    def _check_magnets(self):
        if self.mgr.settings.get("magnet_prompt_off"):
            return
        try:
            ours, name = integration.magnet_owner()
        except Exception:
            return
        if ours:
            self.mag.hide()
            return
        self.mag_text.setText(
            (f"Magnet links you click in the browser open in {name}, not in Ezy Internet. " if name else
             "Magnet links you click in the browser don't open in Ezy Internet yet. ") +
            "Make Ezy the magnet app, or copy a magnet link and paste it in the bar above.")
        self.mag.show()

    def _take_magnets(self):
        try:
            msg = integration.register_handlers()
        except Exception as ex:
            self.win.toast(f"Could not set it: {ex}", error=True)
            return
        QMessageBox.information(self, "Magnet links", msg)
        self._check_magnets()
        self.mag.setVisible(not integration.magnet_owner()[0] and not integration.magnet_locked_by_windows())
        st = getattr(self.win.settings, "assoc", None)
        if st is not None and integration.handlers_registered():
            st.setText("Set ✓ (redo)")

    def set_slow(self, on):
        on = bool(on)
        if on != bool(self.mgr.settings.get("slow_mode")):
            self.mgr.set_slow_mode(on)
            self.win.toast(f"Slow mode on: downloads capped at {self.mgr.settings.get('slow_kbs', 500)} KB/s" if on
                           else "Slow mode off: full speed")
        self.slow_toggle.setCheckedSilently(on)
        act = getattr(self.win, "slow_act", None)
        if act is not None and act.isChecked() != on:
            act.blockSignals(True)
            act.setChecked(on)
            act.blockSignals(False)

    def replace_link(self, task):
        txt, ok = QInputDialog.getText(
            self, "Replace link", "Paste a fresh link to the SAME file.\nThe download continues where it stopped.",
            QLineEdit.Normal, QGuiApplication.clipboard().text().strip() if classify_input(
                QGuiApplication.clipboard().text() or "")[0] == "http" else "")
        txt = (txt or "").strip()
        if not ok or not txt:
            return
        if classify_input(txt)[0] != "http":
            self.win.toast("That is not a normal download link (http/https).", error=True)
            return
        threading.Thread(target=task.replace_url, args=(txt,), daemon=True).start()
        self.win.toast("Link replaced. Checking it is the same file…")

    def add(self, text, headers=None):
        kind, _ = classify_input(text)
        if kind == "torrent-url":
            self.win.toast("Fetching .torrent file…")
            threading.Thread(target=self._add_bg, args=(text,), daemon=True).start()
            return True
        try:
            self.mgr.add(text, headers=headers)
            self._clip_seen.add(text.strip())
            self.win.toast("Added to downloads")
            return True
        except Exception as ex:
            self.win.toast(str(ex), error=True)
            return False

    def _add_bg(self, text):
        try:
            self.mgr.add(text)
            self.win.bridge.toast.emit("Torrent added", False)
        except Exception as ex:
            self.win.bridge.toast.emit(f"Couldn't fetch torrent: {ex}", True)

    def open_torrent(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Open torrent files", os.path.expanduser("~"), "Torrent files (*.torrent)")
        for f in files:
            self.add(f)

    def show_detail(self, task):
        if self.detail.task is task and self.detail.is_open:
            self.detail.close_panel()
        else:
            self.detail.open_for(task)
        for r in self.rows.values():
            r.set_selected(self.detail.is_open and r.task is self.detail.task)

    def remove_task(self, task, delete=False):
        if delete:
            r = QMessageBox.question(self, "Delete file", f"Remove “{task.name}” and delete its file from disk?")
            if r != QMessageBox.Yes:
                return
            self.mgr.remove(task, True)
            return
        finished = task.status in (engine.DONE, engine.SEEDING)
        if not finished and task.done <= 0 and task.status != engine.PAUSED:
            self.mgr.remove(task, True)          # nothing downloaded yet: nothing to keep
            return
        box = QMessageBox(self)
        box.setWindowTitle("Remove download")
        if finished:
            box.setText(f"Remove “{task.name}” from the list?")
            box.setInformativeText("The downloaded file stays on your computer unless you choose to delete it.")
            keep = box.addButton("Remove from list", QMessageBox.AcceptRole)
            dele = box.addButton("Remove and delete file", QMessageBox.DestructiveRole)
            box.setDefaultButton(keep)
        else:
            box.setText(f"“{task.name}” is not finished ({task.progress * 100:.0f}%, {fmt_bytes(task.done)}).")
            box.setInformativeText("An unfinished download cannot be opened. Delete the part that was downloaded, "
                                   "or keep it on disk (for example to continue it later in another app).")
            dele = box.addButton("Remove and delete unfinished data", QMessageBox.DestructiveRole)
            keep = box.addButton("Remove, keep data", QMessageBox.AcceptRole)
            box.setDefaultButton(dele)
        box.addButton(QMessageBox.Cancel)
        box.exec()
        if box.clickedButton() is dele:
            self.mgr.remove(task, True)
        elif box.clickedButton() is keep:
            self.mgr.remove(task, False)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() or e.mimeData().hasText():
            e.acceptProposedAction()

    def dropEvent(self, e):
        md = e.mimeData()
        if md.hasUrls():
            for u in md.urls():
                self.add(u.toLocalFile() if u.isLocalFile() else u.toString())
        elif md.hasText():
            self.add(md.text())

    # ------------------------------------------------------------ clipboard
    def check_clipboard(self):
        if not self.mgr.settings.get("watch_clipboard", True):
            return
        txt = (QGuiApplication.clipboard().text() or "").strip()
        if not txt or txt in self._clip_seen or "\n" in txt or len(txt) > 4000:
            return
        kind, _ = classify_input(txt)
        if kind in ("http", "magnet", "torrent-url"):
            if any(getattr(t, "url", None) == txt or getattr(t, "source", None) == txt for t in self.mgr.tasks):
                return
            self._clip_pending = txt
            self.clip_text.setText2(("Magnet link in clipboard:  " if kind == "magnet" else "Link in clipboard:  ") + txt)
            if not self.clip.isVisible():
                self.clip.show()
                fade_in(self.clip)

    def _clip_accept(self):
        txt = getattr(self, "_clip_pending", "")
        self._clip_seen.add(txt)
        self.clip.hide()
        if txt:
            self.add(txt)

    def _clip_dismiss(self):
        self._clip_seen.add(getattr(self, "_clip_pending", ""))
        self.clip.hide()

    # ------------------------------------------------------------ refresh
    def _visible(self, t):
        f = self.filter
        if f == "active":
            return t.active or t.status == engine.CHOOSE
        if f == "paused":
            return t.status == engine.PAUSED
        if f == "done":
            return t.status in (engine.DONE, engine.SEEDING)
        if f == "failed":
            return t.status == engine.FAILED
        if f == "scheduled":
            return t.status == engine.QUEUED
        return True

    def update_view(self):
        tasks = list(self.mgr.tasks)
        ids = {t.id for t in tasks}
        for tid in list(self.rows):
            if tid not in ids:
                w = self.rows.pop(tid)
                w.setParent(None)
                w.deleteLater()
        for i, t in enumerate(tasks):
            if t.id not in self.rows:
                row = DownloadRow(self, t)
                self.rows[t.id] = row
                self.list.insertWidget(i, row)
                fade_in(row)
        # keep order
        for i, t in enumerate(tasks):
            w = self.rows[t.id]
            if self.list.indexOf(w) != i:
                self.list.removeWidget(w)
                self.list.insertWidget(i, w)
        colors = link_colors(self.mgr.links())
        shown = 0
        for t in tasks:
            w = self.rows[t.id]
            vis = self._visible(t)
            w.setVisible(vis)
            if vis:
                shown += 1
                w.refresh(colors)
        self.empty.setVisible(shown == 0)
        if self.detail.is_open:
            if self.detail.task not in tasks:
                self.detail.close_panel()
            else:
                self._detail_tick += 1
                if self._detail_tick % 2 == 1:
                    self.detail.refresh(colors)
        act = sum(1 for t in tasks if t.active)
        s = self.mgr.settings
        wd = s.get("when_done", "nothing")
        self.b_when.setText({"nothing": "", "sleep": " " + tr("Sleep"), "shutdown": " " + tr("Shut down")}[wd])
        self.b_when.setIcon(icon("power", T.ACCENT if wd != "nothing" else T.MUTED, 18))
        due = self.mgr.when_done_due
        if due:
            import time as _tm
            left = max(0, int(due - _tm.time()))
            self.when_text.setText(f"All downloads are finished. The computer will "
                                   f"{'shut down' if wd == 'shutdown' else 'sleep'} in {left} seconds.")
        self.when_bar.setVisible(bool(due))
        self.slow_info.setText(f"{s.get('slow_kbs', 500)} KB/s cap" if s.get("slow_mode") else "Full speed")
        waiting = (not self.mgr.schedule_allows() and
                   any(t.status in (engine.QUEUED,) and not t.force for t in tasks))
        if waiting:
            self.sched_text.setText(f"Downloads are scheduled for {self.mgr.schedule_text()}. Queued downloads wait "
                                    "until then (change it in Settings).")
        self.sched.setVisible(waiting)
        self.b_pause_all.setVisible(act > 0)
        self.b_resume_all.setVisible(any(t.status == engine.PAUSED for t in tasks))
        self.b_clear.setVisible(any(t.status == engine.DONE for t in tasks))

    def update_overview(self, links, nic_rates):
        """links: active links. Chips + graph show real per-adapter receive speed."""
        colors = link_colors(links)
        vals = {l.key: nic_rates.get(l.key, (0, 0))[0] for l in links}
        total = sum(vals.values())
        self.big.setValue(total)
        self.big_mbps.setValue(total)
        self.idle_note.setVisible(not any(t.active for t in self.mgr.tasks))
        self.graph.push(vals, colors)
        n = len(links)
        act = sum(1 for t in self.mgr.tasks if t.active)
        self.subtitle.setText(
            f"{n} connection{'s' if n != 1 else ''} combined  ·  {act} active download{'s' if act != 1 else ''}" if n else
            "No internet connection detected")
        # chips
        while self.chips.count() < len(links):
            self.chips.addWidget(_Chip())
        for i in range(self.chips.count()):
            w = self.chips.itemAt(i).widget()
            if i < len(links):
                l = links[i]
                w.set(l, vals[l.key], total)
                w.show()
            else:
                w.hide()


def _has(r):
    return "seed" if r["seed"] else f"{r['progress'] * 100:.0f}%"


def _html_esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def classify_found(text):
    """Every download link found in a piece of text."""
    import re as _re
    items = _re.findall(r"(magnet:\?\S+|(?:https?|ftp)://\S+)", text or "")
    return list(dict.fromkeys(i.rstrip(".,;)]>\"'") for i in items))


class VerifyDialog(QDialog):
    """Show the SHA-256 of a finished download and compare it with the publisher's value."""

    def __init__(self, page, task):
        super().__init__(page)
        self.task, self.page = task, page
        self.setWindowTitle(tr("Verify file (SHA-256)…"))
        self.setMinimumWidth(620)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 20, 22, 18)
        v.setSpacing(10)
        v.addWidget(label(task.name, "H2"))
        v.addWidget(label("A checksum proves the file is exactly what the publisher released: not damaged during "
                          "download and not replaced. Websites often show it as 'SHA-256' or 'SHA256SUMS'.",
                          "Muted", wrap=True))
        v.addWidget(label("SHA-256 of your file", "Faint"))
        self.mine = QLineEdit(task.sha256 or "")
        self.mine.setReadOnly(True)
        self.mine.setPlaceholderText("Calculating…")
        v.addWidget(self.mine)
        v.addWidget(label("Expected SHA-256 (paste from the website)", "Faint"))
        self.exp = QLineEdit(task.expected_sha256)
        v.addWidget(self.exp)
        self.res = label("", wrap=True)
        v.addWidget(self.res)
        br = QHBoxLayout()
        cp = btn("Copy SHA-256", "copy")
        cp.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.task.sha256))
        br.addWidget(cp)
        br.addStretch()
        c = btn("Close", name="Ghost")
        c.clicked.connect(self.accept)
        br.addWidget(c)
        ok = btn("Compare", "shield", "Primary", color=T.ON_ACCENT)
        ok.clicked.connect(self._compare)
        br.addWidget(ok)
        v.addLayout(br)
        if not task.sha256 and task.verify != "computing":
            task.compute_hash()
        self.tm = QTimer(self)
        self.tm.timeout.connect(self._tick)
        self.tm.start(300)
        self._tick()

    def _tick(self):
        t = self.task
        if t.verify == "computing":
            self.mine.setText("")
            self.mine.setPlaceholderText(f"Calculating… {t.verify_progress * 100:.0f}%")
        elif t.sha256 and self.mine.text() != t.sha256:
            self.mine.setText(t.sha256)
        if t.verify in ("ok", "mismatch"):
            ok = t.verify == "ok"
            self.res.setText("✓ Match: the file is genuine and undamaged." if ok else
                             "⚠ Different: the file is damaged or is not the file the publisher released. "
                             "Delete it and download again from the official site.")
            self.res.setStyleSheet(f"color:{T.GOOD if ok else T.BAD}; font-weight:600;")

    def _compare(self):
        exp = "".join(self.exp.text().split()).lower()
        if exp and len(exp) != 64:
            self.res.setText("That is not a SHA-256 value (it should be 64 letters and numbers).")
            self.res.setStyleSheet(f"color:{T.BAD};")
            return
        self.task.verify_with(exp)
        if not self.task.sha256:
            self.res.setText("Still calculating - the result appears here in a moment.")
            self.res.setStyleSheet(f"color:{T.MUTED};")
        self.page.mgr.on_hash(self.task) if self.task.verify in ("ok", "mismatch") else None
        self._tick()


def _prio_name(p):
    return "Skip" if p == 0 else "High" if p >= 6 else "Low" if p <= 2 else "Normal"


def is_pad_file(path):
    """Padding files inside torrents (libtorrent '.pad/', BitComet '_____padding_file') are not real files."""
    parts = path.replace("\\", "/").split("/")
    return ".pad" in parts[:-1] or parts[-1].startswith("_____padding_file")


def _file_kind(path):
    from .manager import CATEGORIES
    ext = os.path.splitext(path)[1].lower()
    return next((c for c, e in CATEGORIES.items() if ext in e), ext[1:].upper() or "File")


class TorrentFileTree(QTreeWidget):
    """Folders and files of a torrent: tick boxes (a folder ticks everything inside), size, progress, priority.
    Emits `changed(list)` with new libtorrent file priorities after the user changes something."""
    changed = Signal(list)
    PRIOS = (("High", 7), ("Normal", 4), ("Low", 1), ("Skip", 0))

    def __init__(self, parent=None, progress=True):
        super().__init__(parent)
        self.progress = progress
        self.base_dir = ""
        self.setColumnCount(4)
        self.setHeaderLabels(["Name", "Size", "Done" if progress else "Type", "Priority"])
        hd = self.header()
        hd.setStretchLastSection(False)
        hd.setSectionResizeMode(0, QHeaderView.Stretch)
        for c in (1, 2, 3):
            hd.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.setSelectionMode(QTreeWidget.ExtendedSelection)
        self.setUniformRowHeights(True)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.itemChanged.connect(self._item_changed)
        self.itemDoubleClicked.connect(lambda it, _c: self._open(it))
        self._sig, self._items, self._folders, self._files, self._prios = None, [], [], [], []
        self._quiet = False
        self._deb = QTimer(self)
        self._deb.setSingleShot(True)
        self._deb.setInterval(250)              # a folder click changes many files: send one update
        self._deb.timeout.connect(self._emit)

    # ---------------------------------------------------------------- fill
    def set_files(self, files):
        """files: list of (path, size, bytes done, priority)."""
        if self._deb.isActive():      # the user just changed something: don't overwrite it before it is sent
            return
        sig = tuple(f[0] for f in files)
        if sig != self._sig:
            self._sig = sig
            self._build(files)
        self._update(files)

    def _build(self, files):
        self._quiet = True
        self.clear()
        self._items, self._folders = {}, []
        folders = {}
        for i, (path, size, got, prio) in enumerate(files):
            if is_pad_file(path):
                continue
            parts = [p for p in path.replace("\\", "/").split("/") if p]
            parent = None
            for d in range(len(parts) - 1):
                key = "/".join(parts[:d + 1])
                if key not in folders:
                    it = QTreeWidgetItem([parts[d], "", "", ""])
                    it.setFlags(it.flags() | Qt.ItemIsAutoTristate | Qt.ItemIsUserCheckable)
                    it.setIcon(0, icon("folder", T.MUTED, 16))
                    (parent.addChild(it) if parent else self.addTopLevelItem(it))
                    folders[key] = it
                    it.setData(0, Qt.UserRole + 1, [])
                    self._folders.append(it)
                parent = folders[key]
                parent.data(0, Qt.UserRole + 1).append(i)
            it = QTreeWidgetItem([parts[-1] if parts else path, fmt_bytes(size), "", ""])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(0, Qt.Checked if prio > 0 else Qt.Unchecked)   # always give it a real tick box
            it.setData(0, Qt.UserRole, i)
            it.setToolTip(0, path)
            for c in (1, 2, 3):
                it.setTextAlignment(c, Qt.AlignRight | Qt.AlignVCenter)
            (parent.addChild(it) if parent else self.addTopLevelItem(it))
            self._items[i] = it
        for k, it in folders.items():
            idx = set()
            stack = [it]
            while stack:
                n = stack.pop()
                for c in range(n.childCount()):
                    ch = n.child(c)
                    if ch.childCount():
                        stack.append(ch)
                    else:
                        idx.add(ch.data(0, Qt.UserRole))
            it.setData(0, Qt.UserRole + 1, sorted(idx))
            it.setText(1, fmt_bytes(sum(files[j][1] for j in idx)))
            it.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
            it.setTextAlignment(2, Qt.AlignRight | Qt.AlignVCenter)
        # show every sub-file straight away when the torrent is small; else open the first levels
        if len(self._items) <= 200:
            self.expandAll()
        for i in range(self.topLevelItemCount()):
            top = self.topLevelItem(i)
            top.setExpanded(True)
            if self.topLevelItemCount() == 1:
                for c in range(top.childCount()):
                    if top.child(c).childCount() and top.child(c).childCount() <= 40:
                        top.child(c).setExpanded(True)
        self._quiet = False

    def _update(self, files):
        self._quiet = True
        self._files = files
        self._prios = [f[3] for f in files]
        faint, text = QColor(T.FAINT), QColor(T.TEXT)
        for i, it in self._items.items():
            path, size, got, prio = files[i]
            want = Qt.Checked if prio > 0 else Qt.Unchecked
            if it.checkState(0) != want:
                it.setCheckState(0, want)
            it.setText(2, (("✓" if got >= size else f"{got / size * 100:.0f}%") if size else "✓")
                       if self.progress else _file_kind(path))
            it.setText(3, _prio_name(prio))
            col = faint if prio == 0 else text
            for c in range(4):
                it.setForeground(c, col)
        for it in reversed(self._folders):           # deepest first
            idx = it.data(0, Qt.UserRole + 1) or []
            n_on = sum(1 for j in idx if files[j][3] > 0)
            want = Qt.Checked if n_on == len(idx) else Qt.Unchecked if n_on == 0 else Qt.PartiallyChecked
            if it.checkState(0) != want:
                it.setCheckState(0, want)
            if self.progress:
                want = [j for j in idx if files[j][3] > 0]
                tot = sum(files[j][1] for j in want)
                got = sum(min(files[j][2], files[j][1]) for j in want)
                it.setText(2, "skipped" if not want else ("✓" if got >= tot else f"{got / tot * 100:.0f}%") if tot else "✓")
            names = {_prio_name(files[j][3]) for j in idx}
            it.setText(3, names.pop() if len(names) == 1 else "Mixed")
        self._quiet = False

    # ---------------------------------------------------------------- reading / changing
    def prios(self):
        out = list(self._prios)                        # hidden padding files keep what they had
        for i, it in self._items.items():
            old = self._prios[i]
            out[i] = (old if old > 0 else 4) if it.checkState(0) == Qt.Checked else 0
        return out

    def set_where(self, rule):
        """rule(index, path, size) -> True (download) / False (skip)."""
        self._quiet = True
        for i, it in self._items.items():
            p, sz = self._files[i][0], self._files[i][1]
            it.setCheckState(0, Qt.Checked if rule(i, p, sz) else Qt.Unchecked)
        self._quiet = False
        self._emit()

    def filter(self, text):
        t = text.strip().lower()
        for i, it in self._items.items():
            it.setHidden(bool(t) and t not in self._files[i][0].lower())
        for it in reversed(self._folders):     # deepest first
            it.setHidden(all(it.child(c).isHidden() for c in range(it.childCount())))
            if t and not it.isHidden():
                it.setExpanded(True)

    def _item_changed(self, item, col):
        if not self._quiet and col == 0:
            self._deb.start()

    def _emit(self):
        pr = self.prios()
        if pr != self._prios:
            self._prios = pr
            self.changed.emit(pr)

    def _selected_files(self):
        idx = set()
        for it in self.selectedItems():
            j = it.data(0, Qt.UserRole)
            if j is not None:
                idx.add(j)
            idx.update(it.data(0, Qt.UserRole + 1) or [])
        return sorted(idx)

    def _menu(self, pos):
        idx = self._selected_files()
        if not idx:
            return
        m = QMenu(self)
        for name, val in self.PRIOS:
            a = m.addAction(("Download first (High)" if val == 7 else "Skip (don't download)" if val == 0 else name)
                            + (f"  ·  {len(idx)} files" if len(idx) > 1 else ""))
            a.triggered.connect(lambda _=False, v=val: self._set_prio(idx, v))
        it = self.itemAt(pos)
        if it is not None and it.data(0, Qt.UserRole) is not None and self.base_dir:
            m.addSeparator()
            m.addAction("Open file", lambda: self._open(it))
            m.addAction("Show in folder", lambda: reveal(self._path(it)))
        m.exec(self.viewport().mapToGlobal(pos))

    def real_count(self):
        return len(self._items)

    def _set_prio(self, idx, val):
        pr = list(self._prios)
        for j in idx:
            pr[j] = val
        if not any(pr):
            return
        self._update([(f[0], f[1], f[2], pr[i]) for i, f in enumerate(self._files)])
        self.changed.emit(pr)

    def _path(self, it):
        return os.path.join(self.base_dir, self._files[it.data(0, Qt.UserRole)][0])

    def _open(self, it):
        if it.data(0, Qt.UserRole) is None or not self.base_dir:
            return
        p = self._path(it)
        if os.path.exists(p):
            open_path(p)


class FileChooser(QDialog):
    """Pick which files of a torrent to download, before it starts."""

    def __init__(self, page, task):
        super().__init__(page)
        self.page, self.task = page, task
        self.setWindowTitle(tr("Choose files"))
        self.resize(760, 560)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(10)
        v.addWidget(label(task.name, "H2"))
        files = task.files()
        self.files = files
        if task.status == engine.CHOOSE or task.need_choice:      # everything ticked by default
            files = [(f[0], f[1], f[2], f[3] or 4) for f in files]
        hint = label("Tick folders or single files. Right-click for priority (download first / skip). "
                     "Double-click a folder to open or close it.", "Faint", wrap=True)
        v.addWidget(hint)
        self.search = QLineEdit()
        self.search.setPlaceholderText(f"Search {sum(1 for f in files if not is_pad_file(f[0]))} files…")
        self.search.setClearButtonEnabled(True)
        v.addWidget(self.search)
        self.tree = TorrentFileTree(progress=False)
        self.tree.set_files(files)
        self.tree.base_dir = task.save_dir
        self.search.textChanged.connect(self.tree.filter)
        self.tree.itemChanged.connect(lambda *_: QTimer.singleShot(0, self._sum))
        self.tree.changed.connect(lambda _p: self._sum())
        v.addWidget(self.tree, 1)
        fr = QHBoxLayout()
        for txt, fn in (("Select all", lambda: self._set(lambda c: True)), ("Select none", lambda: self._set(lambda c: False)),
                        ("Only videos", lambda: self._set(lambda c: c == "Videos")),
                        ("Skip small extras", lambda: self._set(lambda c, i=None: None)),
                        ("Open all folders", self.tree.expandAll), ("Close all", self.tree.collapseAll)):
            b = btn(txt, name="Ghost")
            b.clicked.connect(fn)
            fr.addWidget(b)
        fr.addStretch()
        v.addLayout(fr)
        self.stream = QCheckBox(tr("Watch while downloading") + " (download the video in order)")
        self.stream.setChecked(task.stream)
        v.addWidget(self.stream)
        self.sum = label("", "Muted")
        v.addWidget(self.sum)
        br = QHBoxLayout()
        br.addStretch()
        c = btn(tr("Cancel"), name="Ghost")
        c.clicked.connect(self.reject)
        br.addWidget(c)
        ok = btn("Start download", "download", "Primary", color=T.ON_ACCENT)
        ok.clicked.connect(self._ok)
        br.addWidget(ok)
        v.addLayout(br)
        self._sum()

    def _set(self, rule):
        big = max((f[1] for f in self.files), default=0)

        def keep(i, path, size):
            on = rule(_file_kind(path))
            return size >= big * 0.01 if on is None else on      # None = "skip small extras"
        self.tree.set_where(keep)

    def _prios(self):
        return self.tree.prios()

    def _sum(self):
        pr = self._prios()
        size = sum(f[1] for f, p in zip(self.files, pr) if p)
        free = engine.free_space(self.task.save_dir)
        real = [i for i, f in enumerate(self.files) if not is_pad_file(f[0])]
        size = sum(self.files[i][1] for i in real if pr[i])
        txt = f"{sum(1 for i in real if pr[i])} of {len(real)} files selected  ·  {fmt_bytes(size)}"
        if free is not None:
            txt += f"  ·  {fmt_bytes(free)} free on the drive"
            if size > free:
                txt += "  ·  ⚠ not enough space"
        self.sum.setText(txt)

    def _ok(self):
        pr = self._prios()
        if not any(pr):
            self.sum.setText("Select at least one file.")
            return
        if self.task.status == engine.CHOOSE or self.task.need_choice:
            self.task.apply_choice(pr)
        else:
            self.task.file_prios = pr
            if self.task.handle is not None:
                self.task.handle.prioritize_files(pr)
            self.page.mgr.save_soon()
        if self.stream.isChecked() != self.task.stream:
            self.task.set_stream(self.stream.isChecked())
        self.accept()


class DetailPanel(QFrame):
    """Slide-in panel: what is happening, per-connection split, piece map,
    torrent files and peers, and a live activity log."""

    WIDTH = 420

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.task = None
        self.is_open = False
        self.setObjectName("Card")
        self._w = 0
        self.setFixedWidth(0)
        self.anim = QPropertyAnimation(self, b"panelWidth", self)
        self.anim.setDuration(280)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(sc)
        inner = QWidget()
        inner.setFixedWidth(self.WIDTH - 16)
        sc.setWidget(inner)
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(18, 16, 14, 16)
        lay.setSpacing(10)

        head = QHBoxLayout()
        hv = QVBoxLayout()
        hv.setSpacing(2)
        self.title = ElideLabel("")
        self.title.setObjectName("H2")
        hv.addWidget(self.title)
        self.sub = label("", "Faint")
        hv.addWidget(self.sub)
        head.addLayout(hv, 1)
        self.b_replace = btn(ico="link", name="Icon", color=T.MUTED, tip="Replace link (if the old one expired)")
        self.b_replace.clicked.connect(lambda: self.page.replace_link(self.task))
        head.addWidget(self.b_replace, 0, Qt.AlignTop)
        x = btn(ico="close", name="Icon", color=T.MUTED, tip="Close details")
        x.clicked.connect(lambda: self.page.show_detail(self.task))
        head.addWidget(x, 0, Qt.AlignTop)
        lay.addLayout(head)

        def section(t):
            l = label(tr(t), "Faint")
            l.setStyleSheet(f"color:{T.FAINT}; font-size:11px; font-weight:700; letter-spacing:0.6px; padding-top:8px;")
            lay.addWidget(l)
            return l

        section("WHAT'S HAPPENING NOW")
        self.notes = label("", wrap=True)
        self.notes.setTextFormat(Qt.RichText)
        lay.addWidget(self.notes)

        section("WHICH INTERNET IS DOWNLOADING")
        self.share = ShareBar()
        lay.addWidget(self.share)
        self.links = label("", wrap=True)
        self.links.setTextFormat(Qt.RichText)
        lay.addWidget(self.links)

        self.pieces_title = section("PIECES  (colour = which connection is downloading it)")
        self.pieces_info = label("", "Muted", wrap=True)
        lay.addWidget(self.pieces_info)
        self.map = PieceMap()
        self.map.describe = lambda i, n: self.task.cell_text(i, n) if self.task else ""
        self.map.name_of = lambda k: self.page.mgr.nm(k)
        lay.addWidget(self.map)
        self.legend = label("", wrap=True)
        self.legend.setTextFormat(Qt.RichText)
        lay.addWidget(self.legend)

        self.rows_title = section("PIECES DOWNLOADING NOW")
        self.rows = label("", wrap=True)
        self.rows.setTextFormat(Qt.RichText)
        lay.addWidget(self.rows)

        # watch while downloading (torrents with a video / audio file)
        self.stream_box = QFrame()
        self.stream_box.setObjectName("Clip")
        sbl = QHBoxLayout(self.stream_box)
        sbl.setContentsMargins(10, 8, 8, 8)
        sv = QVBoxLayout()
        sv.setSpacing(2)
        sv.addWidget(label(tr("Watch while downloading")))
        self.stream_info = label("", "Faint", wrap=True)
        sv.addWidget(self.stream_info)
        sbl.addLayout(sv, 1)
        self.stream_toggle = Toggle(False)
        self.stream_toggle.toggled.connect(lambda on: self.task.set_stream(on))
        sbl.addWidget(self.stream_toggle)
        self.b_play = btn(tr("Play"), "play", "Primary", color=T.ON_ACCENT)
        self.b_play.clicked.connect(self._play)
        sbl.addWidget(self.b_play)
        lay.addWidget(self.stream_box)

        # file check
        self.verify_box = QFrame()
        self.verify_box.setObjectName("Clip")
        vbl = QHBoxLayout(self.verify_box)
        vbl.setContentsMargins(10, 8, 8, 8)
        self.verify_text = label("", wrap=True)
        self.verify_text.setTextFormat(Qt.RichText)
        self.verify_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        vbl.addWidget(self.verify_text, 1)
        vb = btn("Compare…", "shield")
        vb.clicked.connect(lambda: self.page.verify_task(self.task))
        vbl.addWidget(vb, 0, Qt.AlignTop)
        lay.addWidget(self.verify_box)


        self.files_title = section("FILES AND FOLDERS  (untick to skip · right-click for priority)")
        self.files_tree = TorrentFileTree()
        self.files_tree.setMinimumHeight(260)
        self.files_tree.changed.connect(lambda pr: self.task and self.task.set_file_prios(pr))
        lay.addWidget(self.files_tree)

        self.peers_title = section("PEERS")
        self.peers = label("", wrap=True)
        self.peers.setTextFormat(Qt.RichText)
        lay.addWidget(self.peers)

        section("ACTIVITY")
        self.log = label("", wrap=True)
        self.log.setTextFormat(Qt.RichText)
        lay.addWidget(self.log)
        lay.addStretch()

    def _play(self):
        path, frac, ready = self.task.stream_status()
        if path and os.path.exists(path):
            open_path(path)
        else:
            self.page.win.toast("The video file has not been created yet.", error=True)

    def _get_w(self):
        return self._w

    def _set_w(self, v):
        self._w = int(v)
        self.setFixedWidth(self._w)
        self.setVisible(self._w > 2)

    panelWidth = Property(int, _get_w, _set_w)

    def open_for(self, task):
        self.task = task
        self.files_tree._sig = None
        self.refresh(link_colors(self.page.mgr.links()))
        if not self.is_open:
            self.is_open = True
            self.anim.stop()
            self.anim.setStartValue(self._w)
            self.anim.setEndValue(self.WIDTH)
            self.anim.start()

    def close_panel(self):
        self.is_open = False
        self.anim.stop()
        self.anim.setStartValue(self._w)
        self.anim.setEndValue(0)
        self.anim.start()
        for r in self.page.rows.values():
            r.set_selected(False)

    def refresh(self, colors):
        t = self.task
        if t is None:
            return
        colors = dict(colors)
        colors.setdefault("Other", T.MUTED)
        torrent = t.kind == "torrent"
        nm = self.page.mgr.nm
        self.b_replace.setVisible(not torrent and t.status != engine.DONE)
        self.title.setText2(t.name)
        avg = f"  ·  avg {fmt_speed(t.avg_speed)}" if t.avg_speed else ""
        left = f"  ·  {fmt_bytes(max(0, t.total - t.done))} left" if t.total and t.status != engine.DONE else ""
        self.sub.setText(f"{tr(t.status)}  ·  {fmt_bytes(t.done)} of {fmt_bytes(t.total)}{left}  ·  {fmt_speed(t.speed)}{avg}"
                         if t.total else f"{tr(t.status)}  ·  {fmt_speed(t.speed)}")

        # live notes
        lvl_c = {"warn": T.ACCENT, "bad": T.BAD, "good": T.GOOD, "info": T.MUTED}
        notes = t.notices()
        if not notes:
            notes = [("good", "Everything is running normally.")] if t.active else \
                [("info", "Completed.")] if t.status in (engine.DONE, engine.SEEDING) else [("info", t.error or t.status)]
        self.notes.setText("".join(
            f"<p style='margin:0 0 6px 0; color:{lvl_c.get(l, T.MUTED)};'>"
            f"{'⚠' if l in ('warn', 'bad') else '✓' if l == 'good' else '•'}&nbsp; "
            f"<span style='color:{T.TEXT if l != 'info' else T.MUTED};'>{_html_esc(m)}</span></p>" for l, m in notes))

        # per connection
        tot_speed = sum(t.link_speed.values())
        tot_bytes = sum(t.link_total.values()) or 1
        keys = sorted((k for k in set(t.link_total) | set(t.link_speed)
                       if t.link_total.get(k, 0) >= 1 or t.link_speed.get(k, 0) >= 1 or getattr(t, "peers_by_link", {}).get(k)),
                      key=lambda k: -t.link_total.get(k, 0))
        self.share.set_shares({k: t.link_total.get(k, 0) for k in keys}, colors)
        if keys:
            rows = "".join(
                f"<tr><td style='color:{colors.get(k, T.MUTED)};'>■</td><td style='padding-right:10px;'>{_html_esc(nm(k))}</td>"
                f"<td align='right' style='padding-right:10px;'><b>{fmt_speed(t.link_speed.get(k, 0))}</b></td>"
                f"<td align='right' style='color:{T.MUTED}; padding-right:10px;'>{fmt_bytes(t.link_total.get(k, 0))}</td>"
                f"<td align='right' style='color:{T.MUTED};'>{t.link_total.get(k, 0) / tot_bytes * 100:.0f}%"
                + (f" · {t.peers_by_link.get(k, 0)} peers" if torrent else
                   f" · {t.streams[k]} streams" if getattr(t, "streams", {}).get(k) else "") + "</td></tr>"
                for k in keys)
            hdr = (f"<tr style='color:{T.FAINT};'><td></td><td>Connection</td><td align='right'>Now</td>"
                   f"<td align='right'>Total</td><td align='right'>Share</td></tr>")
            self.links.setText(f"<table width='100%' cellspacing='0' cellpadding='3'>{hdr}{rows}</table>")
        else:
            self.links.setText(f"<span style='color:{T.MUTED};'>No data has arrived yet.</span>")

        # pieces
        cells = t.piece_map(560)
        self.map.set_cells(cells, colors)
        self.map.setVisible(bool(cells))
        busy = sorted({w for _, w in cells if w})
        prow, nprow = t.piece_rows()
        if torrent:
            have, n, inflight = t.piece_counts()
            plen = t.piece_length()
            self.pieces_info.setText(
                f"Total {n:,} pieces of {fmt_bytes(plen)} each  ·  {have:,} done  ·  {n - have:,} left  ·  "
                f"{inflight} downloading right now. Every piece is checked against the torrent's hash when it arrives. "
                "Hover a square to see its piece numbers." if n else
                "The piece list appears once the torrent's metadata has arrived.")
        else:
            act = len(prow)
            ps = getattr(t, "piece_size", 0)
            self.pieces_info.setText(
                (f"Total {nprow:,} pieces of {fmt_bytes(ps)}  ·  {act} downloading right now. Near the end, slow pieces "
                 "are split so a faster connection can help. Hover a square for its byte range."
                 if nprow else "Each square is a part of the file.") if cells else
                "This server sends the file as one stream, so it is not split into pieces.")
        self.rows_title.setVisible(bool(prow))
        self.rows.setVisible(bool(prow))
        if prow:
            if torrent:
                body = "".join(
                    f"<tr><td style='color:{colors.get(r['link'], T.MUTED)};'>■</td><td>#{r['piece'] + 1:,}</td>"
                    f"<td align='right' style='padding-right:10px;'>{r['done']}/{r['blocks']}</td>"
                    f"<td style='color:{T.MUTED};'>{_html_esc(nm(r['link']))}</td>"
                    f"<td>{_html_esc(r['peer'] or '-')}</td>"
                    f"<td style='color:{T.MUTED};'>{_html_esc(r['client'][:14])}"
                    + (f" +{r['peers'] - 1}" if r['peers'] > 1 else "") + "</td></tr>" for r in prow[:18])
                hdr = (f"<tr style='color:{T.FAINT};'><td></td><td>Piece</td><td align='right' style='padding-right:10px;'>Blocks</td><td>Via</td>"
                       f"<td>From peer</td><td>App</td></tr>")
            else:
                body = "".join(
                    f"<tr><td style='color:{colors.get(r['link'], T.MUTED)};'>■</td><td>#{r['piece']:,}</td>"
                    f"<td align='right' style='padding-right:10px;'>{r['got'] / max(r['size'], 1) * 100:.0f}%</td>"
                    f"<td style='color:{T.MUTED};'>{_html_esc(nm(r['link']))}</td>"
                    f"<td style='color:{T.MUTED};'>{fmt_bytes(r['start'])} - {fmt_bytes(r['end'])}</td>"
                    f"<td align='right' style='color:{T.FAINT};'>stream {r['stream']}</td></tr>" for r in prow[:18])
                hdr = (f"<tr style='color:{T.FAINT};'><td></td><td>Piece</td><td align='right' style='padding-right:10px;'>Done</td><td>Via</td>"
                       f"<td>Part of file</td><td></td></tr>")
            more = f"<br><span style='color:{T.FAINT};'>+{len(prow) - 18} more</span>" if len(prow) > 18 else ""
            self.rows.setText(f"<table width='100%' cellspacing='0' cellpadding='3' style='font-size:11px;'>{hdr}{body}"
                              f"</table>{more}")

        # watch while downloading
        sp = t.stream_status() if torrent and t.status not in (engine.DONE, engine.SEEDING) else (None, 0, False)
        self.stream_box.setVisible(bool(sp[0]) or (torrent and t.stream))
        if torrent:
            self.stream_toggle.setCheckedSilently(t.stream)
            if sp[0]:
                self.stream_info.setText(
                    f"{os.path.basename(sp[0])}: {sp[1] * 100:.0f}% ready from the start. "
                    + ("You can start watching now (VLC works best)." if sp[2] else
                       "Play becomes available once the start and the end of the video are downloaded."
                       if t.stream else "Switch on to download the video in order."))
            self.b_play.setEnabled(bool(sp[2]))
        # file check
        show_v = t.status == engine.DONE and t.verify in ("computing", "ok", "mismatch", "unknown", "torrent")
        self.verify_box.setVisible(show_v)
        if show_v:
            if t.verify == "torrent":
                txt = "✓ Every piece was checked against the torrent's SHA hashes. The files are complete and undamaged."
            elif t.verify == "computing":
                txt = f"Checking file (SHA-256)… {t.verify_progress * 100:.0f}%"
            else:
                head = {"ok": f"<span style='color:{T.GOOD};'>✓ SHA-256 matches the expected value. File is genuine and undamaged.</span>",
                        "mismatch": f"<span style='color:{T.BAD};'>⚠ SHA-256 does NOT match. The file may be damaged or replaced.</span>",
                        "unknown": "SHA-256 calculated. Paste the publisher's checksum to confirm it."}[t.verify]
                txt = f"{head}<br><span style='color:{T.FAINT}; font-size:11px;'>{t.sha256}</span>"
            self.verify_text.setText(txt)
        leg = [f"<span style='color:{T.PIECE_DONE};'>■</span> Done", f"<span style='color:{T.SURFACE3};'>■</span> Missing"]
        leg += [f"<span style='color:{colors.get(k, T.MUTED)};'>■</span> via {_html_esc(nm(k))}" for k in busy]
        self.legend.setText("&nbsp;&nbsp;&nbsp;".join(leg))

        # torrent files
        self.files_title.setVisible(torrent)
        self.files_tree.setVisible(torrent)
        if torrent:
            self.files_tree.base_dir = t.save_dir
            self.files_tree.set_files(t.files())

        # torrent peers
        self.peers_title.setVisible(torrent)
        self.peers.setVisible(torrent)
        if torrent:
            rows, n = t.peer_rows(25)
            if rows:
                body = "".join(
                    f"<tr><td style='color:{colors.get(r['link'], T.MUTED)};'>■</td>"
                    f"<td style='color:{T.MUTED};'>{_html_esc(nm(r['link']))}</td>"
                    f"<td>{_html_esc(r['ip'])}</td><td style='color:{T.MUTED};'>{_html_esc(r['client'][:16])}</td>"
                    f"<td align='right'><b>{fmt_speed(r['down'])}</b></td>"
                    f"<td align='right' style='color:{T.MUTED};'>{_has(r)}</td></tr>"
                    for r in rows)
                hdr = (f"<tr style='color:{T.FAINT};'><td></td><td>Via</td><td>Peer</td><td>App</td>"
                       f"<td align='right'>Speed</td><td align='right'>Has</td></tr>")
                self.peers.setText(f"<span style='color:{T.MUTED};'>{n} peers connected, fastest first</span>"
                                   f"<table width='100%' cellspacing='0' cellpadding='3' style='font-size:11px;'>{hdr}{body}</table>")
            else:
                self.peers.setText(f"<span style='color:{T.MUTED};'>No peers connected yet.</span>")

        # activity log
        import time as _t
        items = list(t.log)[-30:][::-1]
        self.log.setText("".join(
            f"<p style='margin:0 0 5px 0;'><span style='color:{T.FAINT};'>{_t.strftime('%H:%M:%S', _t.localtime(ts))}</span>"
            f"&nbsp; <span style='color:{lvl_c.get(l, T.MUTED) if l != 'info' else T.TEXT};'>{_html_esc(m)}</span></p>"
            for ts, l, m in items) or f"<span style='color:{T.MUTED};'>Nothing yet.</span>")


class _Chip(QWidget):
    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.ic = QLabel()
        self.ic.setFixedSize(16, 16)
        self.name = QLabel()
        self.name.setStyleSheet(f"color:{T.MUTED}; font-size:12px;")
        self.val = QLabel()
        self.val.setStyleSheet("font-size:12px; font-weight:600;")
        lay.addWidget(self.ic)
        lay.addWidget(self.name, 1)
        lay.addWidget(self.val)
        self._key = None

    def set(self, link, v, total):
        col = link.color or T.KIND_COLORS.get(link.kind, T.ACCENT)
        if self._key != (link.key, link.kind, col, link.name):
            self._key = (link.key, link.kind, col, link.name)
            self.ic.setPixmap(pixmap(T.KIND_ICONS.get(link.kind, "network"), col, 16))
            self.name.setText(f"{link.name}  ·  {link.kind}")
        pct = f"  {v / total * 100:.0f}%" if total > 2048 else ""
        self.val.setText(fmt_speed(v) + pct)


# =====================================================================  Connections
class Bridge(QObject):
    toast = Signal(str, bool)
    speed_result = Signal(str, float, str)
    external = Signal(str, object)
    show = Signal()
    choose = Signal(object)
    event = Signal(str, str)
    update = Signal(object, str, bool)
    call = Signal(object)            # run a function on the UI thread


class LinkCard(QFrame):
    def __init__(self, page, link):
        super().__init__()
        self.page = page
        self.key = link.key
        self.setObjectName("Card")
        self.setMinimumWidth(330)
        col = T.KIND_COLORS.get(link.kind, T.ACCENT)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(12)
        self.ic = QLabel()
        self.ic.setFixedSize(42, 42)
        self.ic.setAlignment(Qt.AlignCenter)
        top.addWidget(self.ic)
        tl = QVBoxLayout()
        tl.setSpacing(1)
        nr = QHBoxLayout()
        nr.setSpacing(8)
        self.name = QLabel()
        self.name.setStyleSheet("font-size:15px; font-weight:650;")
        nr.addWidget(self.name)
        self.badge = QLabel("FASTEST")
        self.badge.setStyleSheet(f"color:{T.ON_ACCENT}; background:{T.ACCENT}; border-radius:7px; padding:1px 7px; font-size:10px; font-weight:800;")
        self.badge.hide()
        nr.addWidget(self.badge)
        nr.addStretch()
        tl.addLayout(nr)
        self.kind = ElideLabel()
        tl.addWidget(self.kind)
        top.addLayout(tl, 1)
        self.dot = Dot(col)
        top.addWidget(self.dot)
        self.edit = btn(ico="settings", name="Icon", color=T.MUTED, tip="Name, colour, data limit and speed cap")
        self.edit.clicked.connect(lambda: LinkDialog(page, self.key).exec())
        top.addWidget(self.edit)
        self.toggle = Toggle(True)
        self.toggle.setToolTip("Use this connection for downloads")
        self.toggle.toggled.connect(lambda on: page.set_enabled(self.key, on))
        top.addWidget(self.toggle)
        lay.addLayout(top)

        sp = QHBoxLayout()
        sp.setSpacing(18)
        self.down = QLabel()
        self.down.setStyleSheet("font-size:22px; font-weight:650;")
        self.up = label("", "Muted")
        dv = QVBoxLayout()
        dv.setSpacing(0)
        dv.addWidget(label("DOWNLOAD", "Faint"))
        dv.addWidget(self.down)
        dv.addWidget(self.up)
        sp.addLayout(dv)
        self.spark = Sparkline(col)
        sp.addWidget(self.spark, 1)
        lay.addLayout(sp)

        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(6)
        self.fields = {}
        for i, f in enumerate(("Status", "Health", "Latency", "Jitter", "Packet loss", "Uptime", "Network", "IP address",
                               "Gateway", "Public IP", "Link speed", "MAC")):
            k = label(tr(f), "Faint")
            v = QLabel()
            v.setStyleSheet("font-size:12px;")
            v.setTextInteractionFlags(Qt.TextSelectableByMouse)
            grid.addWidget(k, i // 2 * 2, i % 2)
            grid.addWidget(v, i // 2 * 2 + 1, i % 2)
            self.fields[f] = v
        lay.addLayout(grid)

        self.usage = label("", "Faint", wrap=True)
        lay.addWidget(self.usage)
        self.route = label("", "Faint", wrap=True)
        self.route.setStyleSheet(f"color:{T.ACCENT}; font-size:12px;")
        lay.addWidget(self.route)

        bt = QHBoxLayout()
        self.test_btn = btn(tr("Test speed"), "gauge")
        self.test_btn.clicked.connect(lambda: page.run_test([self.key]))
        bt.addWidget(self.test_btn)
        self.test_res = label("", "Muted")
        bt.addWidget(self.test_res, 1)
        lay.addLayout(bt)
        self._kind = None
        self.update_link(link, (0, 0), False)

    def update_link(self, l, rate, fastest):
        col = l.color or T.KIND_COLORS.get(l.kind, T.ACCENT)
        if self._kind != (l.kind, col):
            self._kind = (l.kind, col)
            self.ic.setPixmap(pixmap(T.KIND_ICONS.get(l.kind, "network"), col, 24))
            self.ic.setStyleSheet(f"background:{T.SURFACE2}; border:1px solid {T.BORDER2}; border-radius:11px;")
            self.spark.color = self.dot.color = QColor(col)
        self.name.setText(l.name)
        self.kind.setText2(l.kind + (f"  ·  {l.description}" if l.description and l.description != l.name else ""))
        self.kind.setStyleSheet(f"color:{col}; font-size:12px; font-weight:600;")
        self.kind.setToolTip(l.description)
        self.badge.setVisible(fastest)
        enabled = l.key not in self.page.mgr.settings.get("disabled_links", [])
        self.toggle.setCheckedSilently(enabled)
        self.toggle.setEnabled(l.usable)
        usable = l.usable and enabled
        self.dot.live = usable
        self.dot.update()
        self.down.setText(fmt_speed(rate[0]) if l.usable else "—")
        self.up.setText(f"{fmt_mbps(rate[0])}   ·   ↑ {fmt_speed(rate[1])}" if l.usable else l.status)
        self.spark.push(rate[0] if l.usable else 0)
        st = l.status if enabled or not l.usable else "Online · not used"
        scol = T.GOOD if l.usable and enabled else T.MUTED if l.usable else T.BAD if l.up else T.FAINT
        if l.limited and l.usable:
            st, scol = "Limit reached · not used", T.ACCENT
            usable = False
        mgr = self.page.mgr
        p = mgr.pref(l.key)
        d, m = mgr.used(l.key)
        bits = [f"Used by Ezy today {fmt_bytes(d)}" + (f" of {fmt_mb(p['daily_mb'])}" if p.get("daily_mb") else ""),
                f"this month {fmt_bytes(m)}" + (f" of {fmt_mb(p['monthly_mb'])}" if p.get("monthly_mb") else "")]
        if p.get("speed_kbs"):
            bits.append(f"speed cap {p['speed_kbs']} KB/s")
        self.usage.setText("  ·  ".join(bits))
        self.fields["Status"].setText(st)
        self.fields["Status"].setStyleSheet(f"font-size:12px; color:{scol}; font-weight:600;")
        self.fields["Network"].setText(l.ssid or ("Wired" if l.kind == netinfo.ETHERNET else "—"))
        self.fields["IP address"].setText(l.ipv4 or "—")
        self.fields["Gateway"].setText(l.gateway or "—")
        self.fields["Link speed"].setText(f"{l.link_speed} Mbps" if l.link_speed else "—")
        h = self.page.mgr.health.get(l.key)
        lat = h.latency if h.latency is not None else l.latency
        self.fields["Latency"].setText(f"{lat:.0f} ms" if lat else "—")
        self.fields["Jitter"].setText(f"{h.jitter:.0f} ms" if h.jitter is not None and l.usable else "—")
        self.fields["Packet loss"].setText(f"{h.loss:.0f}%" if h.loss is not None and l.usable else "—")
        up = int(h.uptime)
        self.fields["Uptime"].setText((f"{up // 3600}h {up % 3600 // 60}m" if up >= 3600 else f"{up // 60}m {up % 60}s")
                                      if l.usable and up else "—")
        st_h = h.state if l.usable else H.DOWN
        sc_h = {H.HEALTHY: T.GOOD, H.DEGRADED: T.WARN, H.DOWN: T.BAD}.get(st_h, T.MUTED)
        if l.usable and l.key in self.page.mgr.settings.get("disabled_links", []):
            st_h, sc_h = "Disabled", T.FAINT
        score = h.score if l.usable else None
        self.fields["Health"].setText(tr(st_h) + (f"  ·  {score}/100" if score is not None and st_h != "Disabled" else "")
                                      + ("  ·  login page!" if h.portal else ""))
        self.fields["Health"].setStyleSheet(f"font-size:12px; color:{sc_h}; font-weight:600;")
        self.fields["Health"].setToolTip("Measured every 2 s by timing a TCP handshake through this connection.\n"
                                         + ("; ".join(h.reasons()) or "No problems seen."))
        role = self.page.mgr.pref(l.key).get("role")
        why = next((r for k, r in self.page.mgr.route_reasons if k == l.key), "")
        self.route.setText(("Backup only  ·  " if role == "backup" else "") + (why[:1].upper() + why[1:] if why else ""))
        self.fields["Public IP"].setText(self.page.mgr.public_ip.get(l.key, "checking…" if l.usable else "—"))
        self.fields["MAC"].setText(l.mac or "—")
        self.test_btn.setEnabled(l.usable and not self.page.testing)
        self.setStyleSheet(f"#Card {{ border-left: 3px solid {col if usable else T.BORDER2}; }}")
        self.dot.live = usable


class LinkDialog(QDialog):
    """Per-network settings: display name, colour, data limits and speed cap."""

    def __init__(self, page, key):
        super().__init__(page)
        self.page, self.mgr, self.key = page, page.mgr, key
        link = next((l for l in self.mgr.monitor.links() if l.key == key), None)
        kind = link.kind if link else None
        p = self.mgr.pref(key)
        self.setWindowTitle("Network settings")
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(12)
        lay.addWidget(label(f"{link.name if link else key}", "H2"))
        lay.addWidget(label(f"{kind or ''}  ·  adapter “{key}”", "Faint"))

        lay.addWidget(label("Name", "Faint"))
        self.name = QLineEdit(p.get("name", ""))
        self.name.setPlaceholderText(link.name if link else key)
        lay.addWidget(self.name)

        lay.addWidget(label("Colour", "Faint"))
        sw = QHBoxLayout()
        sw.setSpacing(8)
        self.color = p.get("color", "")
        self._sw = []
        default = T.KIND_COLORS.get(kind, T.ACCENT)
        for c in [""] + PALETTE:
            b = QPushButton("A" if not c else "")
            b.setObjectName("Swatch")
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip("Default colour for this type" if not c else c)
            b.clicked.connect(lambda _=False, c=c: self._pick(c))
            b._c = c or default
            b._key = c
            sw.addWidget(b)
            self._sw.append(b)
        sw.addStretch()
        lay.addLayout(sw)
        self._pick(self.color)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)

        def gb(val_mb):
            sp = QDoubleSpinBox()
            sp.setRange(0, 100000)
            sp.setDecimals(1)
            sp.setSingleStep(0.5)
            sp.setSuffix(" GB")
            sp.setSpecialValueText("No limit")
            sp.setValue((val_mb or 0) / 1024)
            return sp
        self.daily = gb(p.get("daily_mb"))
        self.monthly = gb(p.get("monthly_mb"))
        self.speed = QSpinBox()
        self.speed.setRange(0, 1000000)
        self.speed.setSingleStep(100)
        self.speed.setSuffix(" KB/s")
        self.speed.setSpecialValueText("No cap")
        self.speed.setValue(int(p.get("speed_kbs", 0)))
        for i, (t, d, w) in enumerate((
                ("Daily data limit", "Stop using this network after this much today.", self.daily),
                ("Monthly data limit", "Stop using it after this much this month.", self.monthly),
                ("Speed cap", "Max speed Ezy Internet uses on this network (normal downloads).", self.speed))):
            v = QVBoxLayout()
            v.setSpacing(0)
            v.addWidget(label(t))
            v.addWidget(label(d, "Faint", wrap=True))
            grid.addLayout(v, i, 0)
            grid.addWidget(w, i, 1)
        grid.setColumnStretch(0, 1)
        lay.addLayout(grid)
        rr = QHBoxLayout()
        rv = QVBoxLayout()
        rv.setSpacing(0)
        rv.addWidget(label("Role"))
        rv.addWidget(label("Backup only: not used while your other connections work; takes over automatically "
                           "if they all fail (failover).", "Faint", wrap=True))
        rr.addLayout(rv, 1)
        self.role = QComboBox()
        self.role.addItems([tr("Use") + " (normal)", tr("Backup only")])
        self.role.setCurrentIndex(1 if p.get("role") == "backup" else 0)
        rr.addWidget(self.role)
        lay.addLayout(rr)

        d, m = self.mgr.used(key)
        ur = QHBoxLayout()
        self.used = label(f"Used by Ezy Internet: today {fmt_bytes(d)}  ·  this month {fmt_bytes(m)}", "Muted")
        ur.addWidget(self.used, 1)
        rb = btn("Reset", "refresh", "Ghost", tip="Set today's and this month's count back to zero")
        rb.clicked.connect(self._reset)
        ur.addWidget(rb)
        lay.addLayout(ur)
        lay.addWidget(label("Tip: give your phone hotspot a daily limit so a big download can't use up your mobile data. "
                            "When the limit is reached, the other networks carry on.", "Faint", wrap=True))

        br = QHBoxLayout()
        br.addStretch()
        c = btn("Cancel", name="Ghost")
        c.clicked.connect(self.reject)
        br.addWidget(c)
        ok = btn("Save", "check", "Primary", color=T.ON_ACCENT)
        ok.clicked.connect(self._save)
        br.addWidget(ok)
        lay.addLayout(br)

    def _pick(self, c):
        self.color = c
        for b in self._sw:
            sel = b._key == c
            b.setStyleSheet(f"QPushButton#Swatch {{ background:{b._c}; color:{T.ON_ACCENT}; font-weight:800;"
                            f"border: {'3px solid ' + T.TEXT if sel else '1px solid ' + T.BORDER2}; }}")

    def _reset(self):
        self.mgr.reset_usage(self.key)
        self.used.setText("Used by Ezy Internet: today 0 B  ·  this month 0 B")

    def _save(self):
        self.mgr.set_pref(self.key, name=self.name.text().strip(), color=self.color,
                          daily_mb=round(self.daily.value() * 1024), monthly_mb=round(self.monthly.value() * 1024),
                          speed_kbs=self.speed.value(), role="backup" if self.role.currentIndex() == 1 else "")
        self.page.win.toast(f"Saved settings for {self.mgr.nm(self.key)}")
        self.accept()


class ConnectionsPage(QWidget):
    def __init__(self, mgr, window):
        super().__init__()
        self.mgr, self.win = mgr, window
        self.cards = {}
        self._n_wfix, self._wfix_last = 0, False
        self.testing = False
        self.results = {}
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 20)
        root.setSpacing(16)

        head = QHBoxLayout()
        tt = QVBoxLayout()
        tt.setSpacing(2)
        tt.addWidget(label(tr("Connections"), "H1"))
        self.subtitle = label("Scanning network adapters…", "Muted")
        tt.addWidget(self.subtitle)
        head.addLayout(tt)
        head.addStretch()
        b = btn(tr("Rescan"), "refresh", "Ghost")
        b.clicked.connect(self.rescan)
        head.addWidget(b)
        self.test_all = btn(tr("Test all together"), "gauge", "Primary", color=T.ON_ACCENT)
        self.test_all.clicked.connect(lambda: self.run_test([l.key for l in self.mgr.active_links()]))
        head.addWidget(self.test_all)
        root.addLayout(head)

        sc = card()
        sl = QVBoxLayout(sc)
        sl.setContentsMargins(20, 16, 20, 16)
        sl.setSpacing(10)
        r = QHBoxLayout()
        cv = QVBoxLayout()
        cv.setSpacing(0)
        cv.addWidget(label(tr("TOTAL LIVE THROUGHPUT"), "Faint"))
        self.total = CountLabel(lambda v: f"{fmt_speed(v)}   ·   {fmt_mbps(v)}")
        self.total.setStyleSheet("font-size:24px; font-weight:650;")
        cv.addWidget(self.total)
        r.addLayout(cv)
        r.addStretch()
        self.rank = QLabel()
        self.rank.setStyleSheet(f"color:{T.MUTED};")
        self.rank.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        r.addWidget(self.rank)
        sl.addLayout(r)
        self.share = ShareBar()
        sl.addWidget(self.share)
        self.legend = label("", "Faint")
        sl.addWidget(self.legend)
        root.addWidget(sc)

        # routing strategy
        st = QHBoxLayout()
        st.addWidget(label(tr("Routing strategy") + ":", "Muted"))
        seg = QFrame()
        seg.setObjectName("SegBox")
        sgl = QHBoxLayout(seg)
        sgl.setContentsMargins(3, 3, 3, 3)
        sgl.setSpacing(2)
        self.strat_btns = {}
        for key, (name, desc) in STRATEGIES.items():
            b2 = QPushButton(tr(name))
            b2.setObjectName("Seg")
            b2.setCheckable(True)
            b2.setToolTip(desc)
            b2.setCursor(Qt.PointingHandCursor)
            b2.clicked.connect(lambda _=False, k=key: self.set_strategy(k))
            sgl.addWidget(b2)
            self.strat_btns[key] = b2
        st.addWidget(seg)
        self.strat_desc = label("", "Faint", wrap=True)
        st.addWidget(self.strat_desc, 1)
        root.addLayout(st)
        self._show_strategy()

        self.tip = QFrame()
        self.tip.setObjectName("Clip")
        tl = QHBoxLayout(self.tip)
        tl.setContentsMargins(14, 10, 14, 10)
        tl.addWidget(icon_label("bolt", T.ACCENT, 18))
        tip_text = ("Only one connection is online. To go faster, connect more at the same time: plug in Ethernet, "
                    "turn on USB tethering on your phone, or join a phone hotspot with a second Wi-Fi adapter. "
                    "Ezy Internet picks up new connections automatically, even during a download.")
        tl.addWidget(label(tip_text, wrap=True), 1)
        self.tip.hide()
        root.addWidget(self.tip)

        self.warn = QFrame()
        self.warn.setObjectName("Clip")
        wl = QHBoxLayout(self.warn)
        wl.setContentsMargins(14, 10, 14, 10)
        wl.addWidget(icon_label("info", T.ACCENT, 18))
        self.warn_text = label("", wrap=True)
        wl.addWidget(self.warn_text, 1)
        self.warn.hide()
        root.addWidget(self.warn)

        # Windows switched Wi-Fi off because another link is connected
        self.wfix = QFrame()
        self.wfix.setObjectName("Clip")
        fl = QHBoxLayout(self.wfix)
        fl.setContentsMargins(14, 10, 10, 10)
        fl.addWidget(icon_label("wifi", T.ACCENT, 18), 0, Qt.AlignTop)
        fl.addWidget(label("Windows turned your Wi-Fi off because another connection (Ethernet or phone USB tethering) "
                           "has internet. This is a Windows rule (“minimize simultaneous connections”), so Ezy cannot "
                           "use Wi-Fi. Press the button to keep Wi-Fi on together with your other connections. Windows "
                           "will ask for administrator permission. You can undo it in Settings.", wrap=True), 1)
        self.b_wfix = btn("Keep Wi-Fi on", "wifi", "Primary", color=T.ON_ACCENT)
        self.b_wfix.clicked.connect(self.fix_wifi)
        fl.addWidget(self.b_wfix, 0, Qt.AlignVCenter)
        self.wfix.hide()
        root.addWidget(self.wfix)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        self.grid = QGridLayout(inner)
        self.grid.setContentsMargins(0, 0, 6, 0)
        self.grid.setSpacing(12)
        self.grid.setAlignment(Qt.AlignTop)
        self.scroll.setWidget(inner)
        root.addWidget(self.scroll, 1)
        self.win.bridge.speed_result.connect(self._on_result)

    def fix_wifi(self):
        self.b_wfix.setEnabled(False)
        self.b_wfix.setText("Waiting for permission…")
        self.win.run_wifi_fix(lambda: (self.b_wfix.setEnabled(True), self.b_wfix.setText("Keep Wi-Fi on")))

    def set_strategy(self, key):
        self.mgr.settings["strategy"] = key
        self.mgr.save_settings()
        self.mgr._compute_active()
        self.mgr.event("info", f"Routing strategy changed to '{STRATEGIES[key][0]}' by you.")
        self._show_strategy()
        self.win.toast(f"{STRATEGIES[key][0]}: {STRATEGIES[key][1]}")

    def _show_strategy(self):
        cur = self.mgr.settings.get("strategy", "max")
        for k, b2 in self.strat_btns.items():
            b2.setChecked(k == cur)
        self.strat_desc.setText(STRATEGIES.get(cur, STRATEGIES["max"])[1])

    def rescan(self):
        self.mgr.monitor.rescan()
        self.win.toast("Rescanning connections…")

    def set_enabled(self, key, on):
        self.mgr.set_link_enabled(key, on)
        self.win.toast(f"{self.mgr.nm(key)} {'will be used' if on else 'is no longer used'} for downloads")

    def run_test(self, keys):
        links = [l for l in self.mgr.active_links() if l.key in keys]
        if not links or self.testing:
            return
        self.testing = True
        self.test_all.setEnabled(False)
        for l in links:
            if l.key in self.cards:
                self.cards[l.key].test_res.setText("Testing…")
                self.cards[l.key].test_res.setStyleSheet(f"color:{T.ACCENT};")

        def work():
            res = {}

            def one(l):
                try:
                    res[l.key] = engine.speed_test(l)
                    self.win.bridge.speed_result.emit(l.key, res[l.key], "")
                except Exception as ex:
                    self.win.bridge.speed_result.emit(l.key, 0.0, str(ex).split("\n")[0][:60])
            ths = [threading.Thread(target=one, args=(l,), daemon=True) for l in links]
            [t.start() for t in ths]
            [t.join() for t in ths]
            if len(links) > 1:
                self.win.bridge.speed_result.emit("__total__", sum(res.values()), "")
            self.win.bridge.speed_result.emit("__end__", 0.0, "")
        threading.Thread(target=work, daemon=True).start()

    def _on_result(self, key, bps, err):
        if key == "__end__":
            self.testing = False
            self.test_all.setEnabled(True)
            return
        if key == "__total__":
            self.win.toast(f"Combined speed of all connections: {fmt_mbps(bps)} ({fmt_speed(bps)})")
            return
        self.results[key] = bps
        c = self.cards.get(key)
        if c:
            if err:
                c.test_res.setText("Test failed: " + err)
                c.test_res.setStyleSheet(f"color:{T.BAD};")
            else:
                c.test_res.setText(f"{fmt_mbps(bps)}  ·  {fmt_speed(bps)}")
                c.test_res.setStyleSheet(f"color:{T.TEXT}; font-weight:600;")

    def update_view(self, links, rates):
        keys = [l.key for l in links]
        for k in list(self.cards):
            if k not in keys:
                w = self.cards.pop(k)
                w.setParent(None)
                w.deleteLater()
        cols = 2 if self.width() > 900 else 1
        live = {l.key: rates.get(l.key, (0, 0))[0] for l in links if l.usable}
        fastest = None
        if len([l for l in links if l.usable]) > 1:
            score = {k: max(self.results.get(k, 0), live.get(k, 0)) for k in live}
            if any(v > 0 for v in score.values()):
                fastest = max(score, key=score.get)
        for i, l in enumerate(links):
            if l.key not in self.cards:
                self.cards[l.key] = LinkCard(self, l)
                fade_in(self.cards[l.key])
            c = self.cards[l.key]
            if self.grid.indexOf(c) < 0 or self.grid.getItemPosition(self.grid.indexOf(c))[:2] != (i // cols, i % cols):
                self.grid.removeWidget(c)
                self.grid.addWidget(c, i // cols, i % cols)
            c.update_link(l, rates.get(l.key, (0, 0)), l.key == fastest)
        usable = [l for l in links if l.usable]
        used = self.mgr.active_links()
        total = sum(live.get(l.key, 0) for l in used)
        self.total.setValue(total)
        self.share.set_shares({l.key: live.get(l.key, 0) for l in used}, link_colors(links))
        self.legend.setText("   ".join(f"■ {l.name} {live.get(l.key, 0) / total * 100:.0f}%" for l in used) if total > 2048 else
                            "Share of traffic per connection appears here while data is flowing.")
        self.subtitle.setText(f"{len(usable)} of {len(links)} adapters online  ·  {len(used)} used together for downloads"
                              if links else "Scanning network adapters…")
        ranked = sorted(usable, key=lambda l: -max(self.results.get(l.key, 0), live.get(l.key, 0)))
        if ranked and (self.results or total > 2048):
            self.rank.setText("Fastest → slowest:  " + "  ›  ".join(l.name for l in ranked))
        else:
            self.rank.setText("Run a speed test to rank your connections")
        dropped = integration.wifi_dropped_by_windows(links) if self._n_wfix % 10 == 0 else self._wfix_last
        self._n_wfix += 1
        self._wfix_last = dropped
        self.wfix.setVisible(dropped)
        self.tip.setVisible(len(usable) == 1 and not dropped)
        msgs = []
        for grp in self.mgr.shared_groups():
            msgs.append(f"{' and '.join(self.mgr.nm(k) for k in grp)} reach the internet through the SAME line (same public IP "
                        f"{self.mgr.public_ip.get(grp[0], '')}). Using them together will not make downloads faster. "
                        "For real extra speed, each connection must come from a different source, such as home broadband plus phone data.")
        if netinfo.IS_WIN:
            wifi_down = [l for l in links if l.kind in (netinfo.WIFI, netinfo.HOTSPOT) and not l.usable]
            eth_up = [l for l in links if l.kind == netinfo.ETHERNET and l.usable]
            if wifi_down and eth_up:
                msgs.append("Wi-Fi is not connected while Ethernet is. Windows can turn Wi-Fi off automatically when a cable "
                            "is plugged in. If Wi-Fi won't stay connected, turn off the Group Policy setting "
                            "'Minimize the number of simultaneous connections' (Network > Windows Connection Manager).")
        self.warn_text.setText("\n\n".join(msgs))
        self.warn.setVisible(bool(msgs))


# =====================================================================  Insights
def suggestions(mgr):
    """Deterministic rules over measured data. Each item: (level, title, why, action text, action fn or None)."""
    out = []
    links = mgr.links()
    usable = [l for l in links if l.usable]
    active = mgr.active_links()
    hl = {l.key: mgr.health.get(l.key) for l in links}
    if integration.wifi_dropped_by_windows(links):
        out.append(("bad", "Windows switched your Wi-Fi off",
                    "Another connection (Ethernet or phone USB tethering) has internet, and Windows' default rule "
                    "'minimize simultaneous connections' then disconnects Wi-Fi. Ezy can only combine connections that "
                    "Windows keeps on. Needs administrator permission; can be undone in Settings.",
                    "Keep Wi-Fi on", lambda: mgr._wifi_fix_cb and mgr._wifi_fix_cb()))
    elif len(usable) == 1:
        out.append(("info", "Only one internet connection is online",
                    "Combining needs at least two connections from different sources (for example home Wi-Fi plus phone "
                    "USB tethering).", None, None))
    for grp in mgr.shared_groups():
        names = " and ".join(mgr.nm(k) for k in grp)
        gw = next((l.gateway for l in links if l.key == grp[0]), "")
        out.append(("warn", f"{names} use one internet line",
                    f"They go through the same router ({gw}), so together they can never be faster than your internet "
                    "plan. Using both still helps a little (more parallel streams), but for real extra speed the second "
                    "connection must come from a different provider: phone data with good 4G/5G signal, or another "
                    "Wi-Fi.", None, None))
    try:
        po, pnote = mgr.torrents.port_state()
    except Exception:
        po, pnote = None, ""
    if po is False and any(t.kind == "torrent" and t.active for t in mgr.tasks):
        out.append(("warn", "Torrent port is closed on your router",
                    pnote + " Fix: open your router's page in a browser (the address of your connection's "
                    "gateway, for example " + (usable[0].gateway if usable else "192.168.1.1") + "), sign in, and turn "
                    "on UPnP. If your provider uses carrier NAT (common with mobile and some fibre plans), "
                    "the port stays closed anyway; then only more seeders help.", None, None))
    for l in usable:
        h = hl[l.key]
        if h.portal:
            out.append(("bad", f"{l.name} needs a sign-in",
                        "A login page (captive portal) intercepts web traffic on this network, so it is not used. "
                        "Open a browser on this network and sign in.", None, None))
    bad = [l for l in active if hl[l.key].state == H.DEGRADED]
    good = [l for l in active if hl[l.key].state == H.HEALTHY]
    if bad and good and mgr.settings.get("strategy", "max") == "max":
        out.append(("warn", f"{', '.join(l.name for l in bad)} is unstable",
                    "Measured: " + "; ".join(f"{l.name}: " + ", ".join(hl[l.key].reasons()) for l in bad)
                    + ". 'Reliability first' would stop sending downloads over it while a healthy connection exists.",
                    "Use 'Reliability first'", lambda: (mgr.settings.__setitem__("strategy", "reliable"), mgr.save_settings(),
                                                       mgr.event("info", "Suggestion applied: 'Reliability first'."))))
    for l in usable:
        if l.kind in (netinfo.HOTSPOT, netinfo.USB, netinfo.WWAN) and not mgr.pref(l.key).get("daily_mb"):
            out.append(("info", f"Protect your mobile data on {l.name}",
                        "This looks like a phone or mobile connection and has no daily data limit. A big download could "
                        "use all your mobile data.", "Set a 2 GB daily limit",
                        lambda k=l.key: (mgr.set_pref(k, daily_mb=2048),
                                         mgr.event("info", f"Suggestion applied: 2 GB daily limit on {mgr.nm(k)}."))))
    if len(usable) > 1:
        peaks = {l.key: hl[l.key].peak_down for l in usable}
        best = max(peaks.values())
        if best > 2e6:
            for l in usable:
                if 0 < peaks[l.key] < best * 0.08 and mgr.pref(l.key).get("role") != "backup":
                    out.append(("info", f"{l.name} is much slower than the others",
                                f"Its highest measured speed is {fmt_speed(peaks[l.key])} vs {fmt_speed(best)}. Extra "
                                "connections on it may slow the end of downloads. You could keep it as a backup.",
                                "Make it backup only",
                                lambda k=l.key: (mgr.set_pref(k, role="backup"),
                                                 mgr.event("info", f"Suggestion applied: {mgr.nm(k)} is now backup only."))))
    if not mgr.settings.get("auto_streams", True):
        out.append(("info", "Automatic streams are off",
                    "With them on, each connection gets as many parallel streams as actually raise its speed.",
                    "Turn on", lambda: (mgr.settings.__setitem__("auto_streams", True), mgr.save_settings())))
    free = engine.free_space(mgr.settings["download_dir"])
    if free is not None and free < 5e9:
        out.append(("bad" if free < 1e9 else "warn", "Download drive is almost full",
                    f"Only {fmt_bytes(free)} free in {mgr.settings['download_dir']}. Downloads that do not fit stop with a "
                    "clear message.", None, None))
    expired = [t for t in mgr.tasks if getattr(t, "expired", False) and t.status == engine.FAILED]
    for t in expired[:3]:
        out.append(("warn", f"Link expired: {t.name}", "Right-click the download and choose 'Replace link' to continue "
                    "with a fresh link. Progress is kept.", None, None))
    if not out:
        out.append(("good", "Everything looks good", "No problems found in the latest measurements.", None, None))
    return out


class InsightsPage(QWidget):
    def __init__(self, mgr, window):
        super().__init__()
        self.mgr, self.win = mgr, window
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 20)
        root.setSpacing(14)
        head = QHBoxLayout()
        tt = QVBoxLayout()
        tt.setSpacing(2)
        tt.addWidget(label(tr("Insights"), "H1"))
        tt.addWidget(label("Rule-based analysis of real measurements. Every suggestion shows its reason; nothing "
                           "changes unless you press its button.", "Muted", wrap=True))
        head.addLayout(tt, 1)
        eb = btn(tr("Export report"), "file", "Primary", color=T.ON_ACCENT)
        eb.clicked.connect(self.export)
        head.addWidget(eb, 0, Qt.AlignTop)
        root.addLayout(head)

        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        self.lay = QVBoxLayout(inner)
        self.lay.setContentsMargins(0, 0, 6, 0)
        self.lay.setSpacing(12)
        sc.setWidget(inner)
        root.addWidget(sc, 1)

        def block(title):
            c = card()
            v = QVBoxLayout(c)
            v.setContentsMargins(18, 14, 18, 14)
            v.setSpacing(8)
            v.addWidget(label(tr(title), "H2"))
            self.lay.addWidget(c)
            return v

        v = block("Network health")
        v.addWidget(label("Measured every 2 seconds per connection (TCP handshake to 1.1.1.1 / 8.8.8.8 / 9.9.9.9). "
                          "Score: 100 minus penalties for packet loss, high latency and jitter.", "Faint", wrap=True))
        self.health = label("", wrap=True)
        self.health.setTextFormat(Qt.RichText)
        v.addWidget(self.health)

        v = block("Why each connection is used")
        self.routes = label("", wrap=True)
        self.routes.setTextFormat(Qt.RichText)
        v.addWidget(self.routes)

        v = block("Suggestions")
        self.sugg_box = QVBoxLayout()
        self.sugg_box.setSpacing(8)
        v.addLayout(self.sugg_box)
        self._sugg_key = None

        v = block("Events")
        self.events = label("", wrap=True)
        self.events.setTextFormat(Qt.RichText)
        v.addWidget(self.events)

        v = block("Download history")
        hr = QHBoxLayout()
        self.hist_info = label("", "Faint")
        hr.addWidget(self.hist_info, 1)
        cb = btn("Clear history", "trash", "Ghost")
        cb.clicked.connect(self._clear_hist)
        hr.addWidget(cb)
        v.addLayout(hr)
        self.hist = label("", wrap=True)
        self.hist.setTextFormat(Qt.RichText)
        self.hist.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.hist)
        self.lay.addStretch()
        self._n = 0

    def _clear_hist(self):
        if self.mgr.store and QMessageBox.question(self, "Clear history", "Delete the download history list? "
                                                   "(Files are not touched.)") == QMessageBox.Yes:
            self.mgr.store.clear_history()
            self.update_view(force=True)

    def export(self):
        from . import report
        import time as _t
        path, _ = QFileDialog.getSaveFileName(self, tr("Export report"), os.path.join(
            os.path.expanduser("~"), f"EzyInternet-report-{_t.strftime('%Y%m%d-%H%M')}.txt"), "Text (*.txt)")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(report.text_report(self.mgr))
            self.win.toast("Report saved. It contains no passwords, cookies or file contents.")
            reveal(path)

    def update_view(self, force=False):
        self._n += 1
        if not force and self._n % 4 != 1:      # every 2 s is plenty here
            return
        import time as _t
        mgr = self.mgr
        rows = []
        for l in mgr.links():
            h = mgr.health.get(l.key)
            st = h.state if l.usable else H.DOWN
            col = {H.HEALTHY: T.GOOD, H.DEGRADED: T.WARN, H.DOWN: T.BAD}.get(st, T.MUTED)
            sc_ = h.score if l.usable else None
            f = lambda v, u: "—" if v is None else f"{v:.0f}{u}"
            rows.append(
                f"<tr><td style='color:{l.color};'>■</td><td><b>{_html_esc(l.name)}</b><br>"
                f"<span style='color:{T.FAINT};'>{_html_esc(l.kind)}</span></td>"
                f"<td style='color:{col};'><b>{tr(st)}</b>" + (f" {sc_}/100" if sc_ is not None else "") + "</td>"
                f"<td align='right'>{f(h.latency if l.usable else None, ' ms')}</td>"
                f"<td align='right'>{f(h.jitter if l.usable else None, ' ms')}</td>"
                f"<td align='right'>{f(h.loss if l.usable else None, '%')}</td>"
                f"<td align='right'>{fmt_speed(h.peak_down) if h.peak_down else '—'}</td>"
                f"<td style='color:{T.MUTED};'>{_html_esc(', '.join(h.reasons()) or ('ok' if l.usable else l.status))}</td></tr>")
        hdr = (f"<tr style='color:{T.FAINT};'><td></td><td>Connection</td><td>{tr('Health')}</td><td align='right'>"
               f"{tr('Latency')}</td><td align='right'>{tr('Jitter')}</td><td align='right'>{tr('Packet loss')}</td>"
               "<td align='right'>Peak speed</td><td>Problems</td></tr>")
        self.health.setText(f"<table width='100%' cellspacing='0' cellpadding='4'>{hdr}{''.join(rows)}</table>")
        self.routes.setText("".join(
            f"<p style='margin:0 0 5px 0;'><b>{_html_esc(mgr.nm(k))}</b> - "
            f"<span style='color:{T.GOOD if r.startswith('in use') else T.MUTED};'>{_html_esc(r)}</span></p>"
            for k, r in mgr.route_reasons) + f"<p style='color:{T.FAINT}; margin:0;'>Strategy: "
            f"{STRATEGIES.get(mgr.settings.get('strategy', 'max'), STRATEGIES['max'])[0]} (change on the Connections page)</p>")

        sug = suggestions(mgr)
        key = [x[:3] for x in sug]
        if key != self._sugg_key or force:
            self._sugg_key = key
            while self.sugg_box.count():
                w = self.sugg_box.takeAt(0).widget()
                if w:
                    w.setParent(None)
            for lvl, title, why, act, fn in sug:
                fr = QFrame()
                fr.setObjectName("Clip" if lvl in ("warn", "bad") else "Card")
                hl = QHBoxLayout(fr)
                hl.setContentsMargins(12, 10, 10, 10)
                hl.addWidget(icon_label({"bad": "info", "warn": "info", "good": "check"}.get(lvl, "bolt"),
                                        {"bad": T.BAD, "warn": T.ACCENT, "good": T.GOOD}.get(lvl, T.MUTED), 18), 0, Qt.AlignTop)
                tv = QVBoxLayout()
                tv.setSpacing(2)
                tv.addWidget(label(title))
                tv.addWidget(label("Why: " + why, "Faint", wrap=True))
                hl.addLayout(tv, 1)
                if fn:
                    b = btn(act, name="Ghost")
                    b.clicked.connect(lambda _=False, fn=fn, act=act: (fn(), self.win.toast(f"Done: {act}. You can change "
                                                                                              "it back any time."),
                                                                       self.update_view(force=True)))
                    hl.addWidget(b, 0, Qt.AlignVCenter)
                self.sugg_box.addWidget(fr)

        lvl_c = {"warn": T.ACCENT, "bad": T.BAD, "good": T.GOOD}
        evs = list(mgr.events)[:40]
        self.events.setText("".join(
            f"<p style='margin:0 0 4px 0;'><span style='color:{T.FAINT};'>{_t.strftime('%d %b %H:%M:%S', _t.localtime(t))}"
            f"</span>&nbsp; <span style='color:{lvl_c.get(l, T.TEXT)};'>{_html_esc(m)}</span></p>" for t, l, m in evs)
            or f"<span style='color:{T.MUTED};'>No events yet.</span>")
        hist = mgr.store.history(60) if mgr.store else []
        self.hist_info.setText(f"{len(hist)} most recent finished downloads (kept on this computer)")
        vb = {"ok": "✓ SHA-256", "mismatch": "⚠ mismatch", "torrent": "✓ pieces", "unknown": "SHA-256"}
        self.hist.setText("<table width='100%' cellspacing='0' cellpadding='3'>"
                          f"<tr style='color:{T.FAINT};'><td>Finished</td><td>Name</td><td align='right'>Size</td>"
                          "<td align='right'>Avg speed</td><td>Connections</td><td>Check</td></tr>" + "".join(
            f"<tr><td style='color:{T.FAINT};'>{_t.strftime('%d %b %H:%M', _t.localtime(h['finished'] or 0))}</td>"
            f"<td>{_html_esc(h['name'][:48])}</td><td align='right'>{fmt_bytes(h['size'])}</td>"
            f"<td align='right'>{fmt_speed(h['avg_speed']) if h['avg_speed'] else '—'}</td>"
            f"<td style='color:{T.MUTED};'>{_html_esc(', '.join(mgr.nm(k) for k in h['links']) or '—')}</td>"
            f"<td>{vb.get(h['verify'], '—')}</td></tr>" for h in hist) + "</table>")


# =====================================================================  Settings
class SettingsPage(QWidget):
    def __init__(self, mgr, window):
        super().__init__()
        self.mgr, self.win = mgr, window
        s = mgr.settings
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 20)
        outer.setSpacing(16)
        outer.addWidget(label(tr("Settings"), "H1"))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(0, 0, 6, 0)
        root.setSpacing(14)
        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)

        def section(title, desc=None):
            c = card()
            l = QVBoxLayout(c)
            l.setContentsMargins(20, 16, 20, 16)
            l.setSpacing(12)
            l.addWidget(label(tr(title), "H2"))
            if desc:
                l.addWidget(label(desc, "Muted", wrap=True))
            root.addWidget(c)
            return l

        def toggle_row(lay, title, desc, key, default=True):
            tg = Toggle(s.get(key, default))
            tg.toggled.connect(lambda v: self._set(key, v))
            row(lay, title, desc, tg)
            return tg

        def row(lay, title, desc, widget):
            r = QHBoxLayout()
            v = QVBoxLayout()
            v.setSpacing(2)
            v.addWidget(label(title))
            if desc:
                v.addWidget(label(desc, "Faint", wrap=True))
            r.addLayout(v, 1)
            r.addWidget(widget)
            lay.addLayout(r)

        l = section("Downloads")
        fr = QHBoxLayout()
        self.folder = QLineEdit(s["download_dir"])
        self.folder.setReadOnly(True)
        fr.addWidget(self.folder, 1)
        fb = btn("Change…", "folder")
        fb.clicked.connect(self.pick_folder)
        fr.addWidget(fb)
        l.addWidget(label("Save files to", "Faint"))
        l.addLayout(fr)
        self.max_active = self._spin(1, 10, s["max_active"], "max_active")
        row(l, "Downloads at the same time", "Extra downloads wait in the queue.", self.max_active)
        toggle_row(l, "Sort into folders by type", "Videos, Music, Pictures, Documents, Archives, Programs and Disk "
                   "images get their own folder inside the download folder.", "categories_on")
        toggle_row(l, "Check every finished file (SHA-256)", "Calculates the file's SHA-256 so you can compare it with the "
                   "publisher's checksum. Links ending in #sha256=... are checked automatically.", "verify_after")

        l = section("Speed boost", "Ezy Internet splits each file into pieces and pulls them over every "
                    "connection at once. More connections per network usually means more speed.")
        self.auto = Toggle(s.get("auto_streams", True))
        row(l, "Automatic streams", "Finds the best number of parallel streams for each network by itself: adds more "
            "while speed keeps rising, backs off when the server pushes back.", self.auto)
        self.per_link = self._spin(1, 16, s["connections_per_link"], "connections_per_link")
        row(l, "Streams per network (manual)", "Used when Automatic streams is off.", self.per_link)
        self.per_link.setEnabled(not s.get("auto_streams", True))

        def set_auto(v):
            self._set("auto_streams", v)
            self.per_link.setEnabled(not v)
        self.auto.toggled.connect(set_auto)

        l = section("Slow mode and schedule", "Slow mode keeps calls and browsing smooth. The schedule lets big "
                    "downloads run only at night or at off-peak hours.")
        self.slow_kbs = self._spin(32, 1000000, s.get("slow_kbs", 500), "slow_kbs")
        self.slow_kbs.setSuffix(" KB/s")
        self.slow_kbs.setSingleStep(100)
        self.slow_kbs.valueChanged.connect(lambda _: mgr._apply_limits())
        row(l, "Slow mode speed", "Total speed for all downloads while Slow mode is on (switch it on the Downloads page "
            "or from the tray icon).", self.slow_kbs)
        self.sched = Toggle(s.get("schedule_on", False))
        self.sched.toggled.connect(lambda v: self._set("schedule_on", v))
        row(l, "Only download at set times", "Outside these hours downloads wait in the queue. "
            "Right-click one and choose 'Start now' to skip the wait.", self.sched)
        trow = QHBoxLayout()
        trow.addWidget(label("From"))
        self.t_from = QTimeEdit(QTime.fromString(s.get("schedule_start", "01:00"), "HH:mm"))
        self.t_from.setDisplayFormat("HH:mm")
        self.t_from.timeChanged.connect(lambda t: self._set("schedule_start", t.toString("HH:mm")))
        trow.addWidget(self.t_from)
        trow.addWidget(label("to"))
        self.t_to = QTimeEdit(QTime.fromString(s.get("schedule_end", "07:00"), "HH:mm"))
        self.t_to.setDisplayFormat("HH:mm")
        self.t_to.timeChanged.connect(lambda t: self._set("schedule_end", t.toString("HH:mm")))
        trow.addWidget(self.t_to)
        trow.addStretch()
        l.addLayout(trow)

        l = section("Torrents")
        self.port = self._spin(1024, 65535, s["torrent_port"], "torrent_port")
        row(l, "Listening port", "Applied after restarting the app.", self.port)
        self.seed = Toggle(s.get("seed_after", False))
        self.seed.toggled.connect(lambda v: self._set("seed_after", v))
        row(l, "Keep sharing after finishing", "Seed completed torrents back to other people.", self.seed)
        toggle_row(l, "Choose files before downloading", "When a torrent's file list arrives, ask which files to get.",
                   "ask_files")
        if mgr.torrents.error:
            l.addWidget(label("Torrent engine: " + mgr.torrents.error, "Muted", wrap=True))

        l = section("General")
        self.clip = Toggle(s.get("watch_clipboard", True))
        self.clip.toggled.connect(lambda v: self._set("watch_clipboard", v))
        row(l, "Detect copied links", "Offer to download when you copy a link or magnet.", self.clip)
        self.notify = Toggle(s.get("notify", True))
        self.notify.toggled.connect(lambda v: self._set("notify", v))
        row(l, "Notify when a download finishes", None, self.notify)

        l = section("Browser and links", "Send links from Chrome, Edge, Brave or Firefox straight to Ezy Internet, "
                    "and open magnet links and .torrent files here.")
        srv = getattr(window, "api", None)
        port = s.get("api_port", 17780)
        l.addWidget(label(f"Link server for the browser extension: listening on 127.0.0.1:{port} (this computer only)"
                          if srv else f"Link server: port {port} is busy, so the browser extension can't connect.",
                          "Faint", wrap=True))
        eb = btn("Open extension folder", "folder")
        eb.clicked.connect(lambda: open_path(integration.extension_dir()))
        row(l, "Browser extension", "Chrome / Edge / Brave: open chrome://extensions, turn on Developer mode, click "
            "'Load unpacked' and choose the 'chromium' folder. Firefox: about:debugging > This Firefox > "
            "Load Temporary Add-on > pick firefox/manifest.json. Then right-click any link > Download with Ezy Internet.", eb)
        self.assoc = btn("Use Ezy Internet", "magnet")
        self.assoc.clicked.connect(self._assoc)
        row(l, "Open magnet links and .torrent files", "Clicking a magnet link in your browser or double-clicking a "
            ".torrent file will add it here.", self.assoc)
        if integration.handlers_registered():
            self.assoc.setText("Set ✓ (redo)")

        if netinfo.IS_LINUX:
            l = section("Linux routing", "Linux sends traffic out of the main default route unless each connection "
                        "has its own routing table. Run the included script once (as root) so every connection "
                        "carries its own traffic: sudo ./linux_multilink_routing.sh")
            st = "Per-device binding: available" if netinfo.CAN_BIND_DEVICE else "Per-device binding: not permitted (run the routing script or grant CAP_NET_RAW)"
            l.addWidget(label(st, "Faint"))

        if sys.platform.startswith("win"):
            l = section("Windows connection rule", "By default Windows disconnects Wi-Fi when Ethernet or phone USB "
                        "tethering has internet. Ezy needs both to stay on to combine them.")
            self.wrule = label("", "Muted", wrap=True)
            l.addWidget(self.wrule)
            wr = QHBoxLayout()
            b_on = btn("Keep Wi-Fi on", "wifi")
            b_on.clicked.connect(lambda: self.win.run_wifi_fix(self._show_wrule))
            b_off = btn("Restore Windows default", name="Ghost")
            b_off.clicked.connect(lambda: self.win.run_wifi_fix(self._show_wrule, undo=True))
            wr.addWidget(b_on)
            wr.addWidget(b_off)
            wr.addStretch()
            l.addLayout(wr)
            self._show_wrule()

        l = section("Appearance and language", "Changes apply after restarting the app.")
        from . import i18n
        self.theme_box = QComboBox()
        self.theme_box.addItems([tr("Dark"), tr("Light")])
        self.theme_box.setCurrentIndex(1 if s.get("theme") == "light" else 0)
        self.theme_box.currentIndexChanged.connect(lambda i: self._restart_needed("theme", "light" if i else "dark"))
        row(l, tr("Theme"), None, self.theme_box)
        self.lang_box = QComboBox()
        codes = list(i18n.LANGUAGES)
        self.lang_box.addItems(list(i18n.LANGUAGES.values()))
        self.lang_box.setCurrentIndex(codes.index(s.get("language", "en")) if s.get("language", "en") in codes else 0)
        self.lang_box.currentIndexChanged.connect(lambda i: self._restart_needed("language", codes[i]))
        row(l, tr("Language"), "Menus, buttons and headings. Detailed explanations are in English for now.", self.lang_box)
        gb = btn(tr("Show the guide"), "help")
        gb.clicked.connect(lambda: self.win.show_tour())
        row(l, "Quick guide", "A short tour of the main screens.", gb)

        l = section("Updates", "Ezy Internet can check an update address you trust (for example your own GitHub "
                    "release). Updates are downloaded over HTTPS and installed only if their SHA-256 matches.")
        self.upd_url = QLineEdit(s.get("update_url", ""))
        self.upd_url.setPlaceholderText("https://.../update.json   (empty = no automatic updates)")
        self.upd_url.editingFinished.connect(lambda: self._set("update_url", self.upd_url.text().strip()))
        l.addWidget(self.upd_url)
        toggle_row(l, "Check automatically", "Once a day, when the app starts.", "update_check")
        ur = QHBoxLayout()
        self.upd_status = label("", "Faint", wrap=True)
        ur.addWidget(self.upd_status, 1)
        ub = btn(tr("Check for updates"), "refresh")
        ub.clicked.connect(lambda: (self._set("update_url", self.upd_url.text().strip()), self.win.check_updates(True)))
        ur.addWidget(ub)
        l.addLayout(ur)

        from . import APP_NAME, APP_VERSION
        l = section(f"About {APP_NAME}")
        l.addWidget(label(f"Version {APP_VERSION}  ·  Multi-connection download manager for Windows and Linux.", "Muted", wrap=True))
        l.addWidget(label("Command line (while the app is running):  EzyInternet.exe --cli status   ·   interfaces   ·   "
                          "downloads   ·   add URL   ·   pause all   ·   slow on   ·   report FILE", "Mono", wrap=True))
        root.addStretch()

    def _show_wrule(self):
        pol = integration.wifi_policy()
        self.wrule.setText("Now: Wi-Fi stays on together with other connections ✓" if pol == 0 else
                           "Now: Windows default — Wi-Fi is switched off when Ethernet or USB tethering has internet.")

    def _restart_needed(self, key, val):
        self._set(key, val)
        r = QMessageBox.question(self, "Restart needed", "Restart Ezy Internet now to apply this change?\n"
                                 "Downloads continue where they stopped.")
        if r == QMessageBox.Yes:
            self.win.restart()

    def _spin(self, lo, hi, val, key):
        sp = QSpinBox()
        sp.setRange(lo, hi)
        sp.setValue(int(val))
        sp.valueChanged.connect(lambda v: self._set(key, v))
        return sp

    def _set(self, key, val):
        self.mgr.settings[key] = val
        self.mgr.save_settings()

    def _assoc(self):
        try:
            msg = integration.register_handlers()
            self.assoc.setText("Set ✓ (redo)")
            QMessageBox.information(self, "Ezy Internet", msg)
        except Exception as ex:
            self.win.toast(f"Could not register: {ex}", error=True)

    def pick_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Choose download folder", self.mgr.settings["download_dir"])
        if d:
            self.folder.setText(d)
            self._set("download_dir", d)
