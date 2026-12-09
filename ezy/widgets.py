"""Custom animated widgets: toggle switch, smooth progress bar with per-connection
segments, live stacked speed graph, sparkline, animated page stack."""

import math
from collections import deque

from PySide6.QtCore import (QEasingCurve, QParallelAnimationGroup, QPoint, QPointF, QPropertyAnimation, QRectF, Qt,
                            QTimer, Property, Signal)
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QGraphicsOpacityEffect, QLabel, QStackedWidget, QWidget

from . import theme as T


def fmt_bytes(n):
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.2f} {unit}" if n < 10 else f"{n:.1f} {unit}"
        n /= 1024


def fmt_speed(bps):
    return fmt_bytes(bps) + "/s"


def fmt_mbps(bps):
    v = (bps or 0) * 8 / 1_000_000
    return f"{v:.1f} Mbps" if v < 100 else f"{v:.0f} Mbps"


def fmt_eta(sec):
    if sec is None:
        return "--"
    sec = int(sec)
    if sec < 60:
        return f"{sec}s"
    if sec < 3600:
        return f"{sec // 60}m {sec % 60:02d}s"
    if sec < 86400:
        return f"{sec // 3600}h {(sec % 3600) // 60:02d}m"
    return f"{sec // 86400}d {(sec % 86400) // 3600}h"


def fade_in(w, ms=280):
    eff = QGraphicsOpacityEffect(w)
    w.setGraphicsEffect(eff)
    a = QPropertyAnimation(eff, b"opacity", w)
    a.setDuration(ms)
    a.setStartValue(0.0)
    a.setEndValue(1.0)
    a.setEasingCurve(QEasingCurve.OutCubic)
    a.finished.connect(lambda: w.setGraphicsEffect(None))
    a.start()
    w._fade = a


class Toggle(QAbstractButton):
    def __init__(self, checked=False, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(42, 24)
        self._pos = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"knob", self)   # not "pos": that moves the widget itself
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._go)

    def _go(self, on):
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def getPos(self):
        return self._pos

    def setPos(self, v):
        self._pos = v
        self.update()

    knob = Property(float, getPos, setPos)

    def setCheckedSilently(self, on):
        self.blockSignals(True)
        self.setChecked(on)
        self.blockSignals(False)
        self._pos = 1.0 if on else 0.0
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.35)
        off, on = QColor(T.SURFACE3), QColor(T.ACCENT)
        c = QColor(int(off.red() + (on.red() - off.red()) * self._pos), int(off.green() + (on.green() - off.green()) * self._pos),
                   int(off.blue() + (on.blue() - off.blue()) * self._pos))
        p.setPen(QPen(QColor(T.BORDER2), 1) if self._pos < 0.5 else Qt.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(0.5, 0.5, 41, 23), 11.5, 11.5)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T.ON_ACCENT) if self._pos > 0.5 else QColor(T.MUTED))
        x = 12 + self._pos * 18
        p.drawEllipse(QPointF(x, 12), 8, 8)


class SmoothProgress(QWidget):
    """Rounded progress bar. Value animates smoothly; filled part can be split into
    coloured segments showing how much each connection contributed. A soft sheen
    sweeps across while downloading."""

    def __init__(self, parent=None, height=6):
        super().__init__(parent)
        self.setFixedHeight(height)
        self._v = 0.0
        self._target = 0.0
        self.segments = []
        self.color = QColor(T.ACCENT)
        self.active = False
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)
        self._timer.start(16)

    def setValue(self, v, segments=None, active=False, color=None):
        self._target = max(0.0, min(1.0, v))
        if segments is not None:
            self.segments = segments
        self.active = active
        if color:
            self.color = QColor(color)

    def _step(self):
        changed = False
        if abs(self._target - self._v) > 0.0005:
            self._v += (self._target - self._v) * 0.12
            changed = True
        elif self._v != self._target:
            self._v = self._target
            changed = True
        if self.active:
            self._phase = (self._phase + 0.008) % 1.4
            changed = True
        if changed and self.isVisible():
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        r = h / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T.SURFACE3))
        p.drawRoundedRect(QRectF(0, 0, w, h), r, r)
        fw = w * self._v
        if fw < 1:
            return
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, fw, h), r, r)
        p.setClipPath(clip)
        tot = sum(s for s, _ in self.segments) if self.segments else 0
        if tot > 0 and len(self.segments) > 1:
            x = 0.0
            for share, col in self.segments:
                sw = fw * share / tot
                p.setBrush(QColor(col))
                p.drawRect(QRectF(x, 0, sw + 0.5, h))
                x += sw
        else:
            p.setBrush(QColor(self.segments[0][1]) if self.segments else self.color)
            p.drawRect(QRectF(0, 0, fw, h))
        if self.active:
            cx = (self._phase - 0.2) * w
            g = QLinearGradient(cx - 80, 0, cx + 80, 0)
            g.setColorAt(0, QColor(255, 255, 255, 0))
            g.setColorAt(0.5, QColor(255, 255, 255, 70))
            g.setColorAt(1, QColor(255, 255, 255, 0))
            p.setBrush(g)
            p.drawRect(QRectF(0, 0, fw, h))


class SpeedGraph(QWidget):
    """Stacked live area chart: one layer per connection, scrolls smoothly."""

    def __init__(self, parent=None, samples=90):
        super().__init__(parent)
        self.samples = samples
        self.series = {}      # key -> deque
        self.colors = {}
        self.order = []
        self._ymax = 1.0
        self._ytarget = 1.0
        self._shift = 0.0
        self.setMinimumHeight(120)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)
        self._timer.start(16)
        self._interval = 0.5

    def push(self, values, colors):
        """values: key -> bytes/s for this tick."""
        for k, v in values.items():
            if k not in self.series:
                self.series[k] = deque([0.0] * self.samples, maxlen=self.samples)
                self.order.append(k)
        for k in self.order:
            self.series[k].append(float(values.get(k, 0.0)))
            self.colors[k] = colors.get(k, self.colors.get(k, T.ACCENT))
        totals = [sum(self.series[k][i] for k in self.order) for i in range(self.samples)] if self.order else [0]
        self._ytarget = max(max(totals) * 1.18, 64 * 1024)
        self._shift = 1.0

    def _step(self):
        self._ymax += (self._ytarget - self._ymax) * 0.08
        if self._shift > 0:
            self._shift = max(0.0, self._shift - 16 / 500)
        if self.isVisible():
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        top, bottom, left = 8, h - 4, 0
        ph = bottom - top
        p.setPen(QPen(QColor(T.BORDER), 1, Qt.DashLine))
        for i in range(1, 4):
            y = top + ph * i / 4
            p.drawLine(QPointF(left, y), QPointF(w, y))
        f = QFont(self.font())
        f.setPointSizeF(8.5)
        p.setFont(f)
        p.setPen(QColor(T.FAINT))
        p.drawText(QRectF(4, top, 200, 14), Qt.AlignLeft, fmt_speed(self._ymax))
        if not self.order:
            return
        step = w / (self.samples - 2)
        xoff = self._shift * step
        base = [0.0] * self.samples
        layers = []
        for k in self.order:
            vals = list(self.series[k])
            topv = [b + v for b, v in zip(base, vals)]
            layers.append((k, list(base), topv))
            base = topv
        for k, lo, hi in reversed(layers):
            if max(hi) - max(lo) <= 0 and max(hi) == 0:
                continue
            pts_hi = [QPointF(i * step - step + xoff, bottom - ph * min(v / self._ymax, 1.0)) for i, v in enumerate(hi)]
            pts_lo = [QPointF(i * step - step + xoff, bottom - ph * min(v / self._ymax, 1.0)) for i, v in enumerate(lo)]
            path = QPainterPath(pts_hi[0])
            self._smooth(path, pts_hi)
            path.lineTo(pts_lo[-1])
            self._smooth(path, list(reversed(pts_lo)), move=False)
            path.closeSubpath()
            c = QColor(self.colors.get(k, T.ACCENT))
            g = QLinearGradient(0, top, 0, bottom)
            c1, c2 = QColor(c), QColor(c)
            c1.setAlpha(150)
            c2.setAlpha(40)
            g.setColorAt(0, c1)
            g.setColorAt(1, c2)
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawPath(path)
            edge = QPainterPath(pts_hi[0])
            self._smooth(edge, pts_hi)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(c, 1.8))
            p.drawPath(edge)

    @staticmethod
    def _smooth(path, pts, move=True):
        for i in range(1, len(pts)):
            a, b = pts[i - 1], pts[i]
            mx = (a.x() + b.x()) / 2
            path.cubicTo(QPointF(mx, a.y()), QPointF(mx, b.y()), b)


class Sparkline(QWidget):
    def __init__(self, color, parent=None, samples=40):
        super().__init__(parent)
        self.color = QColor(color)
        self.data = deque([0.0] * samples, maxlen=samples)
        self.setFixedHeight(38)

    def push(self, v):
        self.data.append(float(v))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height() - 2
        m = max(max(self.data), 32 * 1024)
        n = len(self.data)
        pts = [QPointF(i * w / (n - 1), 1 + h - h * v / m) for i, v in enumerate(self.data)]
        path = QPainterPath(pts[0])
        SpeedGraph._smooth(path, pts)
        fill = QPainterPath(path)
        fill.lineTo(w, h + 1)
        fill.lineTo(0, h + 1)
        fill.closeSubpath()
        g = QLinearGradient(0, 0, 0, h)
        c1, c2 = QColor(self.color), QColor(self.color)
        c1.setAlpha(90)
        c2.setAlpha(0)
        g.setColorAt(0, c1)
        g.setColorAt(1, c2)
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawPath(fill)
        p.setPen(QPen(self.color, 1.6))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)


class ShareBar(QWidget):
    """Horizontal bar split by connection share of total traffic (animated)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(10)
        self._cur = {}
        self._target = {}
        self.colors = {}
        t = QTimer(self)
        t.timeout.connect(self._step)
        t.start(16)

    def set_shares(self, values, colors):
        self._target = dict(values)
        self.colors.update(colors)

    def _step(self):
        keys = set(self._cur) | set(self._target)
        moved = False
        for k in keys:
            c, t = self._cur.get(k, 0.0), self._target.get(k, 0.0)
            if abs(c - t) > 1:
                self._cur[k] = c + (t - c) * 0.1
                moved = True
        if moved and self.isVisible():
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, w, h), h / 2, h / 2)
        p.setClipPath(clip)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T.SURFACE3))
        p.drawRect(QRectF(0, 0, w, h))
        tot = sum(v for v in self._cur.values() if v > 0)
        if tot <= 0:
            return
        x = 0.0
        for k in sorted(self._cur, key=lambda k: -self._target.get(k, 0)):
            v = self._cur[k]
            if v <= 0:
                continue
            sw = w * v / tot
            p.setBrush(QColor(self.colors.get(k, T.ACCENT)))
            p.drawRect(QRectF(x, 0, max(sw - 2, 0), h))
            x += sw


class Dot(QWidget):
    """Small status dot that pulses when live."""

    def __init__(self, color, parent=None, size=10):
        super().__init__(parent)
        self.color = QColor(color)
        self.live = False
        self._t = 0.0
        self.setFixedSize(size + 8, size + 8)
        self._size = size
        tm = QTimer(self)
        tm.timeout.connect(self._step)
        tm.start(33)

    def _step(self):
        if self.live and self.isVisible():
            self._t = (self._t + 0.033) % 1.6
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        if self.live and self._t < 1.0:
            ring = QColor(self.color)
            ring.setAlphaF(0.55 * (1 - self._t))
            p.setPen(Qt.NoPen)
            p.setBrush(ring)
            r = self._size / 2 + self._t * 4
            p.drawEllipse(c, r, r)
        p.setPen(Qt.NoPen)
        p.setBrush(self.color if self.live else QColor(T.FAINT))
        p.drawEllipse(c, self._size / 2 - 1, self._size / 2 - 1)


class CountLabel(QLabel):
    """Label whose number eases toward its new value."""

    def __init__(self, formatter, parent=None):
        super().__init__(parent)
        self.fmt = formatter
        self._v = 0.0
        self._t = 0.0
        tm = QTimer(self)
        tm.timeout.connect(self._step)
        tm.start(33)
        self.setText(self.fmt(0))

    def setValue(self, v):
        self._t = float(v)

    def _step(self):
        if abs(self._t - self._v) < max(1.0, self._t * 0.002):
            if self._v != self._t:
                self._v = self._t
                self.setText(self.fmt(self._v))
            return
        self._v += (self._t - self._v) * 0.18
        self.setText(self.fmt(self._v))


class AnimatedStack(QStackedWidget):
    def slide_to(self, idx):
        if idx == self.currentIndex():
            return
        new = self.widget(idx)
        self.setCurrentIndex(idx)
        eff = QGraphicsOpacityEffect(new)
        new.setGraphicsEffect(eff)
        fade = QPropertyAnimation(eff, b"opacity", self)
        fade.setDuration(260)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.OutCubic)
        start = QPoint(0, 18)
        move = QPropertyAnimation(new, b"pos", self)
        move.setDuration(300)
        move.setStartValue(start)
        move.setEndValue(QPoint(0, 0))
        move.setEasingCurve(QEasingCurve.OutCubic)
        grp = QParallelAnimationGroup(self)
        grp.addAnimation(fade)
        grp.addAnimation(move)
        grp.finished.connect(lambda: new.setGraphicsEffect(None))
        grp.start()
        self._grp = grp


class Indicator(QWidget):
    """Amber bar that slides next to the selected sidebar item."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedSize(3, 22)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._anim = QPropertyAnimation(self, b"pos", self)
        self._anim.setDuration(260)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

    def move_to(self, y, animate=True):
        target = QPoint(0, int(y))
        if not animate:
            self.move(target)
            return
        self._anim.stop()
        self._anim.setStartValue(self.pos())
        self._anim.setEndValue(target)
        self._anim.start()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T.ACCENT))
        p.drawRoundedRect(QRectF(0, 0, 3, 22), 1.5, 1.5)


class PieceMap(QWidget):
    """Grid of file pieces: empty = missing, light = done, coloured = being downloaded
    right now, in the colour of the internet connection fetching it. Active cells pulse."""

    CELL, GAP = 8, 2

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cells = []
        self.colors = {}
        self._t = 0.0
        self.describe = None         # callback(cell index, cell count) -> text for the hover tooltip
        self.setMinimumHeight(40)
        self.setMouseTracking(True)
        tm = QTimer(self)
        tm.timeout.connect(self._step)
        tm.start(50)

    def set_cells(self, cells, colors):
        self.cells = cells
        self.colors = colors
        self._fit()
        self.update()

    def _fit(self):
        step = self.CELL + self.GAP
        cols = max(1, (self.width() + self.GAP) // step)
        rows = max(1, math.ceil(len(self.cells) / cols)) if self.cells else 1
        self.setFixedHeight(rows * step)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def mouseMoveEvent(self, e):
        step = self.CELL + self.GAP
        cols = max(1, (self.width() + self.GAP) // step)
        i = int(e.position().y()) // step * cols + int(e.position().x()) // step
        if 0 <= i < len(self.cells):
            frac, who = self.cells[i]
            head = self.describe(i, len(self.cells)) if self.describe else f"Square {i + 1}"
            state = (f"downloading now via {who}" if who else "done" if frac >= 0.999 else
                     f"{frac * 100:.0f}% done" if frac > 0 else "not downloaded yet")
            from PySide6.QtWidgets import QToolTip
            if who and getattr(self, "name_of", None):
                state = state.replace(who, self.name_of(who))
            QToolTip.showText(e.globalPosition().toPoint(), head + "\n" + state, self)
        super().mouseMoveEvent(e)

    def _step(self):
        if self.isVisible() and any(w for _, w in self.cells):
            self._t = (self._t + 0.05) % (2 * math.pi)
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        step = self.CELL + self.GAP
        cols = max(1, (self.width() + self.GAP) // step)
        empty, done = QColor(T.SURFACE3), QColor(T.PIECE_DONE)
        pulse = 0.65 + 0.35 * (0.5 + 0.5 * math.sin(self._t * 2))
        for i, (frac, who) in enumerate(self.cells):
            x, y = (i % cols) * step, (i // cols) * step
            if who:
                c = QColor(self.colors.get(who, T.MUTED))
                c.setAlphaF(pulse)
            elif frac >= 0.999:
                c = done
            elif frac > 0:
                c = QColor(int(empty.red() + (done.red() - empty.red()) * frac),
                           int(empty.green() + (done.green() - empty.green()) * frac),
                           int(empty.blue() + (done.blue() - empty.blue()) * frac))
            else:
                c = empty
            p.setBrush(c)
            p.drawRoundedRect(QRectF(x, y, self.CELL, self.CELL), 2, 2)


class PieceStrip(QWidget):
    """One thin row of the file's pieces for a download row: dark = missing, light = done,
    coloured = being downloaded right now by the connection of that colour."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cells, self.colors = [], {}
        self.setFixedHeight(8)
        self.setToolTip("Pieces of the file. Coloured = downloading now, in the colour of the connection.")

    def set_cells(self, cells, colors):
        self.cells, self.colors = cells, colors
        self.update()

    def paintEvent(self, _):
        if not self.cells:
            return
        p = QPainter(self)
        p.setPen(Qt.NoPen)
        n, w, h = len(self.cells), self.width(), self.height()
        empty, done = QColor(T.SURFACE3), QColor(T.PIECE_DONE)
        for i, (frac, who) in enumerate(self.cells):
            x0, x1 = int(i * w / n), int((i + 1) * w / n)
            if who:
                c = QColor(self.colors.get(who, T.ACCENT))
            elif frac >= 0.999:
                c = done
            else:
                c = empty
                if frac > 0:                                  # partly done: mix
                    c = QColor(int(empty.red() + (done.red() - empty.red()) * frac),
                               int(empty.green() + (done.green() - empty.green()) * frac),
                               int(empty.blue() + (done.blue() - empty.blue()) * frac))
            p.fillRect(x0, 0, max(1, x1 - x0 - (1 if n < w / 3 else 0)), h, c)
