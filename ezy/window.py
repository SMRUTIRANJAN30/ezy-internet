import os
import subprocess
import sys
import threading
import time

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import (QApplication, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QMainWindow, QMenu,
                               QMessageBox, QPushButton, QSystemTrayIcon, QVBoxLayout, QWidget)

from . import APP_NAME, APP_VERSION, api, integration, updater
from . import theme as T
from .i18n import tr
from .icons import app_icon, icon, logo_pixmap, pixmap
from .pages import Bridge, ConnectionsPage, DownloadsPage, FileChooser, InsightsPage, SettingsPage
from .widgets import AnimatedStack, CountLabel, Indicator, fmt_mbps, fmt_speed


class Toast(QFrame):
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 16, 10)
        lay.setSpacing(10)
        self.ic = QLabel()
        self.ic.setFixedSize(18, 18)
        lay.addWidget(self.ic)
        self.text = QLabel()
        self.text.setStyleSheet("font-weight:550;")
        lay.addWidget(self.text)
        self.eff = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.eff)
        self.anim = QPropertyAnimation(self.eff, b"opacity", self)
        self.move_anim = QPropertyAnimation(self, b"pos", self)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._hide)
        self.hide()

    def show_msg(self, msg, error=False):
        col = T.BAD if error else T.ACCENT
        self.ic.setPixmap(pixmap("info" if error else "check", col, 18))
        self.text.setText(msg)
        self.setStyleSheet(f"Toast {{ background:{T.SURFACE3}; border:1px solid {T.BORDER2}; border-left:3px solid {col}; border-radius:10px; }}")
        self.adjustSize()
        p = self.parentWidget()
        x = p.width() - self.width() - 24
        y = p.height() - self.height() - 24
        self.show()
        self.raise_()
        self.move_anim.stop()
        self.move_anim.setDuration(260)
        self.move_anim.setEasingCurve(QEasingCurve.OutCubic)
        self.move_anim.setStartValue(QPoint(x, y + 16))
        self.move_anim.setEndValue(QPoint(x, y))
        self.move_anim.start()
        self.anim.stop()
        self.anim.setDuration(200)
        self.anim.setStartValue(self.eff.opacity() if self.isVisible() else 0.0)
        self.anim.setEndValue(1.0)
        self.anim.start()
        self.timer.start(3600 if not error else 5500)

    def _hide(self):
        self.anim.stop()
        self.anim.setDuration(300)
        self.anim.setStartValue(1.0)
        self.anim.setEndValue(0.0)
        self.anim.start()


class Tour(QWidget):
    """First-run guide: dims the window, highlights one area at a time and explains it."""

    def __init__(self, win, steps):
        super().__init__(win.centralWidget())
        self.win, self.steps, self.i = win, steps, 0
        self.setAttribute(Qt.WA_StyledBackground, False)
        self.card = QFrame(self)
        self.card.setObjectName("Card")
        self.card.setFixedWidth(400)
        v = QVBoxLayout(self.card)
        v.setContentsMargins(20, 16, 20, 14)
        v.setSpacing(8)
        self.count = QLabel()
        self.count.setObjectName("Faint")
        v.addWidget(self.count)
        self.title = QLabel()
        self.title.setObjectName("H2")
        v.addWidget(self.title)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setObjectName("Muted")
        v.addWidget(self.text)
        br = QHBoxLayout()
        self.b_skip = QPushButton(tr("Skip"))
        self.b_skip.setObjectName("Ghost")
        self.b_skip.clicked.connect(self.finish)
        br.addWidget(self.b_skip)
        br.addStretch()
        self.b_back = QPushButton(tr("Back"))
        self.b_back.clicked.connect(lambda: self.show_step(self.i - 1))
        br.addWidget(self.b_back)
        self.b_next = QPushButton(tr("Next"))
        self.b_next.setObjectName("Primary")
        self.b_next.clicked.connect(lambda: self.show_step(self.i + 1))
        br.addWidget(self.b_next)
        v.addLayout(br)
        for b in (self.b_skip, self.b_back, self.b_next):
            b.setCursor(Qt.PointingHandCursor)
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.show_step(0)

    def target_rect(self):
        w = self.steps[self.i][0]()
        if w is None or not w.isVisible():
            return QRect()
        tl = w.mapTo(self.parentWidget(), QPoint(0, 0))
        return QRect(tl, w.size()).adjusted(-6, -6, 6, 6)

    def show_step(self, i):
        if i >= len(self.steps):
            return self.finish()
        self.i = max(0, i)
        _, title, text, page = self.steps[self.i]
        if page is not None:
            self.win.go(page, animate=False)
        self.count.setText(f"{self.i + 1} / {len(self.steps)}")
        self.title.setText(title)
        self.text.setText(text)
        self.b_back.setEnabled(self.i > 0)
        self.b_next.setText(tr("Done") if self.i == len(self.steps) - 1 else tr("Next"))
        QTimer.singleShot(60, self._place)

    def _place(self):
        self.setGeometry(self.parentWidget().rect())
        r = self.target_rect()
        self.card.adjustSize()
        cw, ch = self.card.width(), self.card.height()
        if r.isNull():
            x, y = (self.width() - cw) // 2, (self.height() - ch) // 2
        else:
            x = min(max(16, r.left()), self.width() - cw - 16)
            y = r.bottom() + 14 if r.bottom() + 14 + ch < self.height() else max(16, r.top() - ch - 14)
            if r.height() > self.height() * 0.5:
                x = max(16, r.right() - cw - 24) if r.width() > cw + 40 else min(r.right() + 14, self.width() - cw - 16)
                y = max(16, r.top() + 24)
        self.card.move(x, y)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRect(self.rect())
        r = self.target_rect()
        if not r.isNull():
            hole = QPainterPath()
            hole.addRoundedRect(r, 12, 12)
            path = path.subtracted(hole)
        p.fillPath(path, QColor(0, 0, 0, 150))
        if not r.isNull():
            p.setPen(QColor(T.ACCENT))
            p.drawRoundedRect(r, 12, 12)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self._place)

    def mousePressEvent(self, e):
        e.accept()          # clicks outside the card do nothing while the guide is open

    def finish(self):
        self.win.mgr.settings["tour_done"] = True
        self.win.mgr.save_settings()
        self.win.go(0)
        self.hide()
        self.deleteLater()
        self.win.tour = None


class MainWindow(QMainWindow):
    def __init__(self, mgr):
        super().__init__()
        self.mgr = mgr
        self.bridge = Bridge()
        self.bridge.toast.connect(lambda m, e: self.toast(m, e))
        self.bridge.external.connect(self.external_add)
        self.bridge.show.connect(self._show)
        self.bridge.choose.connect(self._choose, Qt.QueuedConnection)   # never open a dialog inside tick()
        self.bridge.event.connect(self._on_event)
        self.bridge.update.connect(self._on_update)
        self.bridge.call.connect(lambda fn: fn())
        mgr._wifi_fix_cb = lambda: self.run_wifi_fix()
        self._wifi_warned = False
        self._wifi_check_n = 0
        mgr.on_choose = lambda t: self.bridge.choose.emit(t)
        mgr.on_event = lambda lvl, txt: self.bridge.event.emit(lvl, txt)
        self.tour = None

        # local link server: browser extension and "open magnet link" hand links to this window
        self.api = api.start(mgr.settings.get("api_port", 17780),
                             lambda u, h: self.bridge.external.emit(u, h), lambda: self.bridge.show.emit(),
                             mgr=mgr, token=mgr.settings.get("api_token", ""))
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.resize(1240, 820)
        self.setMinimumSize(1120, 680)

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        # ---------------- sidebar
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(232)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(14, 20, 14, 18)
        sv.setSpacing(4)
        brand = QHBoxLayout()
        brand.setSpacing(10)
        lg = QLabel()
        lg.setPixmap(logo_pixmap(34))
        brand.addWidget(lg)
        bt = QVBoxLayout()
        bt.setSpacing(0)
        n = QLabel(APP_NAME)
        n.setStyleSheet("font-size:17px; font-weight:700;")
        bt.addWidget(n)
        s = QLabel(tr("Multi-connection downloader"))
        s.setObjectName("Faint")
        bt.addWidget(s)
        brand.addLayout(bt)
        brand.addStretch()
        sv.addLayout(brand)
        sv.addSpacing(26)

        self.nav_box = QWidget()
        nb = QVBoxLayout(self.nav_box)
        nb.setContentsMargins(0, 0, 0, 0)
        nb.setSpacing(4)
        self.indicator = Indicator(self.nav_box)
        self.nav = []
        for i, (txt, ic) in enumerate((("Downloads", "download"), ("Connections", "network"), ("Insights", "pulse"),
                                       ("Settings", "settings"))):
            b = QPushButton("  " + tr(txt))
            b.setObjectName("Nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setIcon(icon(ic, T.MUTED, 18))
            b.setIconSize(QSize(18, 18))
            b.clicked.connect(lambda _=False, k=i: self.go(k))
            nb.addWidget(b)
            self.nav.append((b, ic))
        sv.addWidget(self.nav_box)
        sv.addStretch()

        # live summary at bottom of sidebar
        sumf = QFrame()
        sumf.setObjectName("Card")
        sl = QVBoxLayout(sumf)
        sl.setContentsMargins(14, 12, 14, 12)
        sl.setSpacing(2)
        sl.addWidget(self._faint(tr("TOTAL SPEED")))
        self.side_speed = CountLabel(fmt_speed)
        self.side_speed.setStyleSheet("font-size:18px; font-weight:650;")
        sl.addWidget(self.side_speed)
        self.side_mbps = CountLabel(fmt_mbps)
        self.side_mbps.setObjectName("Muted")
        sl.addWidget(self.side_mbps)
        sl.addSpacing(8)
        self.side_links = QVBoxLayout()
        self.side_links.setSpacing(5)
        sl.addLayout(self.side_links)
        sv.addWidget(sumf)
        h.addWidget(side)

        # ---------------- pages
        self.stack = AnimatedStack()
        self.downloads = DownloadsPage(mgr, self)
        self.connections = ConnectionsPage(mgr, self)
        self.insights = InsightsPage(mgr, self)
        self.settings = SettingsPage(mgr, self)
        for p in (self.downloads, self.connections, self.insights, self.settings):
            self.stack.addWidget(p)
        h.addWidget(self.stack, 1)

        self.toast_w = Toast(root)

        # tray for completion notices
        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(app_icon(), self)
            self.tray.setToolTip(APP_NAME)
            m = QMenu()
            m.addAction("Show " + APP_NAME, self._show)
            m.addSeparator()
            self.slow_act = m.addAction("Slow mode")
            self.slow_act.setCheckable(True)
            self.slow_act.setChecked(bool(mgr.settings.get("slow_mode")))
            self.slow_act.toggled.connect(lambda on: self.downloads.set_slow(on))
            m.addAction("Pause all", lambda: [mgr.pause(t) for t in mgr.tasks if t.active or t.status == "Queued"])
            m.addAction("Resume all", lambda: [mgr.resume(t) for t in mgr.tasks if t.status == "Paused"])
            m.addSeparator()
            m.addAction("Quit", QApplication.quit)
            self.tray.setContextMenu(m)
            self.tray.activated.connect(lambda r: self._show() if r == QSystemTrayIcon.Trigger else None)
            self.tray.show()

        mgr.on_done = lambda t: self.bridge.toast.emit(f"Finished: {t.name}", False) or self._notify(t)
        mgr.on_message = lambda m, e: self.bridge.toast.emit(m, e)


        self._last = time.monotonic()
        self._link_ver = -1
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(500)
        QTimer.singleShot(0, lambda: self.go(0, animate=False))
        QTimer.singleShot(50, self.tick)
        if not mgr.settings.get("tour_done"):
            QTimer.singleShot(900, self.show_tour)
        if mgr.settings.get("update_check", True) and mgr.settings.get("update_url"):
            QTimer.singleShot(8000, lambda: self.check_updates(False))
        # a torrent may already be waiting for its file choice from before a restart
        QTimer.singleShot(1500, lambda: [self._choose(t) for t in mgr.tasks
                                         if t.kind == "torrent" and t.status == "Choose files"])

    def _faint(self, t):
        l = QLabel(t)
        l.setObjectName("Faint")
        return l

    def _show(self):
        if self.isMinimized() or not self.isVisible():
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def external_add(self, url, headers):
        """A link arrived from the browser extension or from a magnet / .torrent click."""
        self._show()
        self.go(0)
        self.downloads.add(url, headers or None)

    def _notify(self, task):
        if self.tray and self.mgr.settings.get("notify", True):
            QTimer.singleShot(0, lambda: self.tray.showMessage(APP_NAME, f"Download finished\n{task.name}", app_icon(), 5000))

    def toast(self, msg, error=False):
        self.toast_w.show_msg(msg, error)

    def go(self, idx, animate=True):
        for i, (b, ic) in enumerate(self.nav):
            b.setChecked(i == idx)
            b.setIcon(icon(ic, T.ACCENT if i == idx else T.MUTED, 18))
        b = self.nav[idx][0]
        self.indicator.move_to(b.y() + (b.height() - 22) / 2, animate)
        self.indicator.raise_()
        if animate:
            self.stack.slide_to(idx)
        else:
            self.stack.setCurrentIndex(idx)
        self.tick()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.toast_w.isVisible():
            p = self.toast_w.parentWidget()
            self.toast_w.move(p.width() - self.toast_w.width() - 24, p.height() - self.toast_w.height() - 24)

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == e.Type.ActivationChange and self.isActiveWindow():
            self.downloads.check_clipboard()

    def tick(self):
        now = time.monotonic()
        dt = max(now - self._last, 0.05)
        self._last = now
        self.mgr.tick(dt)
        rates = self.mgr.meter.sample() if dt >= 0.2 or not self.mgr.meter.rates else self.mgr.meter.rates
        links = self.mgr.links()
        active = self.mgr.active_links()
        total = sum(rates.get(l.key, (0, 0))[0] for l in active)
        self.side_speed.setValue(total)
        self.side_mbps.setValue(total)
        self._side_links(active, rates)
        self.downloads.update_overview(active, rates)
        self.mgr.health.feed_rates({l.key: rates.get(l.key, (0, 0)) for l in links if l.usable})
        self._wifi_check_n += 1
        if not self._wifi_warned and self._wifi_check_n % 20 == 1 and integration.wifi_dropped_by_windows(links):
            self._wifi_warned = True
            self.mgr.event("bad", "Windows switched Wi-Fi off because another connection has internet. "
                                  "Open Connections and press 'Keep Wi-Fi on' to use both.")
            QTimer.singleShot(0, self._ask_wifi_fix)
        idx = self.stack.currentIndex()
        if idx == 0:
            self.downloads.update_view()
        elif idx == 1:
            self.connections.update_view(links, rates)
        elif idx == 2:
            self.insights.update_view()
        if self.tray:
            act = sum(1 for t in self.mgr.tasks if t.active)
            self.tray.setToolTip(f"{APP_NAME} — {fmt_speed(total)}" + (f" · {act} downloading" if act else ""))

    def _side_links(self, links, rates):
        lay = self.side_links
        while lay.count() < len(links):
            row = QWidget()
            r = QHBoxLayout(row)
            r.setContentsMargins(0, 0, 0, 0)
            r.setSpacing(7)
            ic, nm, sp = QLabel(), QLabel(), QLabel()
            ic.setFixedSize(14, 14)
            nm.setStyleSheet(f"color:{T.MUTED}; font-size:11px;")
            sp.setStyleSheet("font-size:11px; font-weight:600;")
            r.addWidget(ic)
            r.addWidget(nm, 1)
            r.addWidget(sp)
            row._w = (ic, nm, sp)
            lay.addWidget(row)
        for i in range(lay.count()):
            w = lay.itemAt(i).widget()
            if i < len(links):
                l = links[i]
                ic, nm, sp = w._w
                ic.setPixmap(pixmap(T.KIND_ICONS.get(l.kind, "network"), l.color or T.ACCENT, 14))
                nm.setStyleSheet(f"color:{T.MUTED}; font-size:11px;")
                nm.setText(l.name)
                nm.setToolTip(l.kind)
                sp.setText(fmt_speed(rates.get(l.key, (0, 0))[0]))
                w.show()
            else:
                w.hide()
        if not links and lay.count() == 0:
            pass

    # ------------------------------------------------------------ guide, files, events, updates, restart
    def show_tour(self):
        if self.tour is not None:
            return
        d = self.downloads
        steps = [
            (lambda: d.addr.parentWidget(), "Paste a link and press Enter",
             "Any download link, magnet link or .torrent address works. 'Add many' takes a whole list. Links you copy "
             "are offered automatically, and the browser extension can send links here too.", 0),
            (lambda: d.graph.parentWidget(), "Live speed of every connection",
             "Each colour is one internet connection (Wi-Fi, Ethernet, phone...). Ezy uses all of them together.", 0),
            (lambda: d.scroll, "Your downloads",
             "Click a download to see which connection fetches which piece, its peers and the file check. "
             "Right-click for priority, queue order, a speed limit, 'Replace link' or 'Watch while downloading'.", 0),
            (lambda: d.slow_toggle.parentWidget(), "Slow mode and 'when finished'",
             "Slow mode keeps video calls smooth. The power button can sleep or shut down the computer when "
             "everything has finished (with a 60-second cancel).", 0),
            (lambda: self.nav[1][0], "Connections",
             "Health of each connection (latency, jitter, packet loss), data limits, backup-only roles and the "
             "routing strategy.", None),
            (lambda: self.nav[2][0], "Insights",
             "Suggestions with their reasons, connection events, download history and a report you can export.", None),
            (lambda: self.nav[3][0], "Settings",
             "Theme and language, schedule, folders by file type, browser extension, magnet links and updates. "
             "You can open this guide again there.", None),
        ]
        self.tour = Tour(self, steps)

    def _choose(self, task):
        if task in self.mgr.tasks and task.need_choice and not getattr(task, "_dialog_open", False):
            task._dialog_open = True
            self._show()
            try:
                dlg = FileChooser(self.downloads, task)
                dlg.show()
                dlg.raise_()
                dlg.activateWindow()
                QApplication.alert(self, 0)        # flash the taskbar button if Ezy is behind other windows
                dlg.exec()
            finally:
                task._dialog_open = False

    def _on_event(self, level, text):
        if level in ("bad",) or ("failover" in text) or ("captive" in text.lower()):
            self.toast(text, error=level == "bad")
            if self.tray and self.mgr.settings.get("notify", True) and not self.isActiveWindow():
                self.tray.showMessage(APP_NAME, text, app_icon(), 6000)

    def check_updates(self, manual):
        url = self.mgr.settings.get("update_url", "")
        st = getattr(self.settings, "upd_status", None)
        if st is not None:
            st.setText("Checking…")

        def work():
            try:
                info, msg = updater.check(url)
            except Exception as ex:
                info, msg = None, f"Could not check: {str(ex)[:120]}"
            self.bridge.update.emit(info, msg, manual)
        threading.Thread(target=work, daemon=True).start()

    def _on_update(self, info, msg, manual):
        st = getattr(self.settings, "upd_status", None)
        if st is not None:
            st.setText(msg)
        if not info:
            if manual:
                self.toast(msg)
            return
        if "ready" in info:            # downloaded and SHA-256 checked: install and close
            r = QMessageBox.question(self, "Install update", "The update was downloaded and its checksum matches.\n\n"
                                     "Close Ezy Internet and install it now? Downloads continue after the update.")
            if r == QMessageBox.Yes:
                self.mgr.shutdown()
                updater.install(info["ready"])
                self._stop_api()
                QApplication.quit()
            return
        notes = f"\n\n{info['notes']}" if info.get("notes") else ""
        r = QMessageBox.question(self, "Update available", f"Ezy Internet {info['version']} is available "
                                 f"(you have {APP_VERSION}).{notes}\n\nDownload it now?")
        if r != QMessageBox.Yes:
            return
        self.toast("Downloading the update…")

        def work():
            try:
                path = updater.download(info)
                self.bridge.update.emit({"ready": path}, "Update downloaded and checked.", True)
            except Exception as ex:
                self.bridge.toast.emit(f"Update failed: {ex}", True)
        threading.Thread(target=work, daemon=True).start()

    def _stop_api(self):
        if self.api:
            self.api.shutdown()
            self.api.server_close()
            self.api = None

    def _ask_wifi_fix(self):
        """Windows just turned Wi-Fi off: ask the user once (nothing changes without their OK)."""
        if self.mgr.settings.get("wifi_prompt_off"):
            return
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("Windows switched your Wi-Fi off")
        box.setText("Windows turned Wi-Fi off because another connection (phone USB tethering or Ethernet) has "
                    "internet. Because of this, only one connection works and downloads are not combined.")
        box.setInformativeText("Ezy can change this Windows rule so Wi-Fi stays on together with the other "
                               "connection. Windows will ask for administrator permission. "
                               "You can undo it any time in Settings.")
        keep = box.addButton("Keep Wi-Fi on", QMessageBox.AcceptRole)
        box.addButton("Not now", QMessageBox.RejectRole)
        never = box.addButton("Don't ask again", QMessageBox.DestructiveRole)
        self.showNormal()
        self.raise_()
        self.activateWindow()
        box.exec()
        if box.clickedButton() is keep:
            self.run_wifi_fix()
        elif box.clickedButton() is never:
            self.mgr.settings["wifi_prompt_off"] = True
            self.mgr.save_settings()

    def run_wifi_fix(self, done=None, undo=False):
        """Ask Windows (admin prompt) to keep Wi-Fi on next to other links, or restore its default."""
        self.toast("Windows will ask for administrator permission…")

        def work():
            try:
                ok, msg = (integration.restore_wifi_rule() if undo else integration.keep_wifi_connected())
            except Exception as ex:
                ok, msg = False, f"Could not change the Windows rule: {ex}"
            self.bridge.toast.emit(msg, not ok)
            if ok:
                self.mgr.event("info", "Windows rule changed by you: " + ("default restored." if undo else
                                                                         "Wi-Fi stays on with other connections."))
                self.mgr.monitor.rescan()
                self._wifi_warned = False
            if done:
                self.bridge.call.emit(done)
        threading.Thread(target=work, daemon=True).start()

    def restart(self):
        self.mgr.shutdown()
        self._stop_api()          # free the port first, or the new copy would hand over to this one
        if getattr(sys, "frozen", False):
            subprocess.Popen([sys.executable])
        else:
            subprocess.Popen([sys.executable, os.path.abspath(sys.argv[0])])
        QApplication.quit()

    def closeEvent(self, e):
        self.timer.stop()
        self.mgr.shutdown()
        if self.tray:
            self.tray.hide()
        super().closeEvent(e)
