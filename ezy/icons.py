"""Hand-drawn line icons (no image files needed)."""

from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def _draw(p, name):
    def line(*pts):
        path = QPainterPath(QPointF(*pts[0]))
        for pt in pts[1:]:
            path.lineTo(QPointF(*pt))
        p.drawPath(path)

    def arc(cx, cy, r, start, span):
        p.drawArc(QRectF(cx - r, cy - r, 2 * r, 2 * r), int(start * 16), int(span * 16))

    if name == "download":
        line((12, 3.5), (12, 15)); line((7, 10.5), (12, 15.5), (17, 10.5)); line((4.5, 16), (4.5, 20), (19.5, 20), (19.5, 16))
    elif name == "upload":
        line((12, 20), (12, 8)); line((7, 12.5), (12, 7.5), (17, 12.5)); line((5, 4), (19, 4))
    elif name == "ethernet":
        p.drawRoundedRect(QRectF(4, 5, 16, 12), 2, 2); line((9, 17), (9, 20), (15, 20), (15, 17))
        for x in (8, 10.7, 13.3, 16):
            line((x, 8.5), (x, 11))
    elif name == "wifi":
        arc(12, 19, 14, 45, 90); arc(12, 19, 9.5, 45, 90); arc(12, 19, 5, 45, 90)
        p.setBrush(p.pen().color()); p.drawEllipse(QPointF(12, 19), 1.4, 1.4); p.setBrush(Qt.NoBrush)
    elif name == "phone":
        p.drawRoundedRect(QRectF(7, 6, 10, 15.5), 2.2, 2.2); line((10.5, 18.5), (13.5, 18.5))
        arc(12, 6, 3.5, 40, 100); arc(12, 6, 6.5, 40, 100)
    elif name == "usb":
        line((12, 3), (12, 18)); line((12, 14), (7, 10.5), (7, 8)); line((12, 12), (17, 9), (17, 7))
        p.drawEllipse(QPointF(12, 19.5), 1.8, 1.8); p.drawRect(QRectF(15.5, 5, 3, 2.5))
        p.drawEllipse(QPointF(7, 7), 1.3, 1.3); line((10, 6), (12, 3), (14, 6))
    elif name == "bluetooth":
        line((7, 8), (16.5, 16), (12, 20), (12, 4), (16.5, 8), (7, 16))
    elif name == "signal":
        for i, h in enumerate((4, 7.5, 11, 15)):
            x = 5 + i * 4.5
            line((x, 20), (x, 20 - h))
    elif name == "network":
        p.drawEllipse(QPointF(12, 5.5), 2.3, 2.3); p.drawEllipse(QPointF(5.5, 18), 2.3, 2.3); p.drawEllipse(QPointF(18.5, 18), 2.3, 2.3)
        line((12, 8), (12, 12)); line((5.5, 15.5), (5.5, 12), (18.5, 12), (18.5, 15.5))
    elif name == "pause":
        line((9, 6), (9, 18)); line((15, 6), (15, 18))
    elif name == "play":
        path = QPainterPath(QPointF(8, 5.5)); path.lineTo(18.5, 12); path.lineTo(8, 18.5); path.closeSubpath(); p.drawPath(path)
    elif name == "folder":
        path = QPainterPath(QPointF(3.5, 7)); path.lineTo(3.5, 18.5); path.lineTo(20.5, 18.5); path.lineTo(20.5, 8.5)
        path.lineTo(11.5, 8.5); path.lineTo(9.5, 5.5); path.lineTo(3.5, 5.5); path.closeSubpath(); p.drawPath(path)
    elif name == "trash":
        line((4.5, 7), (19.5, 7)); line((9.5, 7), (9.5, 4.5), (14.5, 4.5), (14.5, 7))
        line((6.5, 7), (7.5, 20), (16.5, 20), (17.5, 7)); line((10.5, 10.5), (10.5, 16.5)); line((13.5, 10.5), (13.5, 16.5))
    elif name == "close":
        line((6.5, 6.5), (17.5, 17.5)); line((17.5, 6.5), (6.5, 17.5))
    elif name == "plus":
        line((12, 5), (12, 19)); line((5, 12), (19, 12))
    elif name == "link":
        p.drawRoundedRect(QRectF(3, 9, 10, 6), 3, 3); p.drawRoundedRect(QRectF(11, 9, 10, 6), 3, 3)
    elif name == "magnet":
        path = QPainterPath(QPointF(6, 4)); path.lineTo(6, 12); path.arcTo(QRectF(6, 6, 12, 12), 180, 180); path.lineTo(18, 4)
        p.drawPath(path); line((6, 7.5), (9.5, 7.5)); line((14.5, 7.5), (18, 7.5)); line((9.5, 4), (9.5, 12))
        path2 = QPainterPath(QPointF(14.5, 4)); path2.lineTo(14.5, 12); p.drawPath(path2); line((6, 4), (9.5, 4)); line((14.5, 4), (18, 4))
    elif name == "file":
        path = QPainterPath(QPointF(6, 3.5)); path.lineTo(14, 3.5); path.lineTo(18.5, 8); path.lineTo(18.5, 20.5)
        path.lineTo(6, 20.5); path.closeSubpath(); p.drawPath(path); line((14, 3.5), (14, 8), (18.5, 8))
    elif name == "gauge":
        arc(12, 14, 8.5, 0, 180); line((12, 14), (16, 9)); p.drawEllipse(QPointF(12, 14), 1.4, 1.4); line((3.5, 14), (3.5, 17)); line((20.5, 14), (20.5, 17))
    elif name == "refresh":
        arc(12, 12, 7, 30, 290); line((19, 5), (19, 9.5), (14.5, 9.5))
    elif name == "settings":
        for y, x in ((6, 15), (12, 8), (18, 13)):
            line((4, y), (20, y)); p.setBrush(QColor(0, 0, 0, 0)); p.drawEllipse(QPointF(x, y), 2.2, 2.2)
    elif name == "list":
        for y in (6.5, 12, 17.5):
            line((9, y), (20, y)); p.drawEllipse(QPointF(5, y), 1, 1)
    elif name == "check":
        line((5, 12.5), (10, 17.5), (19, 7))
    elif name == "info":
        p.drawEllipse(QPointF(12, 12), 8.5, 8.5); line((12, 11), (12, 16.5)); p.drawPoint(QPointF(12, 7.8))
    elif name == "copy":
        p.drawRoundedRect(QRectF(8.5, 8.5, 11, 11), 2, 2); line((15.5, 8.5), (15.5, 4.5), (4.5, 4.5), (4.5, 15.5), (8.5, 15.5))
    elif name == "bolt":
        path = QPainterPath(QPointF(13.5, 3)); path.lineTo(5.5, 13.5); path.lineTo(11.5, 13.5); path.lineTo(10.5, 21)
        path.lineTo(18.5, 10.5); path.lineTo(12.5, 10.5); path.closeSubpath(); p.drawPath(path)
    elif name == "pulse":
        line((2, 12), (7, 12), (9.5, 6), (13.5, 18), (16, 12), (22, 12))
    elif name == "up":
        line((12, 19), (12, 5)); line((6, 11), (12, 5), (18, 11))
    elif name == "down":
        line((12, 5), (12, 19)); line((6, 13), (12, 19), (18, 13))
    elif name == "power":
        line((12, 3), (12, 11)); arc(12, 13, 8, 120, 300)
    elif name == "sun":
        p.drawEllipse(QPointF(12, 12), 4, 4)
        for a, b, c, d in ((12, 2, 12, 4.5), (12, 19.5, 12, 22), (2, 12, 4.5, 12), (19.5, 12, 22, 12),
                           (5, 5, 6.8, 6.8), (17.2, 17.2, 19, 19), (5, 19, 6.8, 17.2), (17.2, 6.8, 19, 5)):
            line((a, b), (c, d))
    elif name == "help":
        p.drawEllipse(QPointF(12, 12), 9, 9)
        arc(12, 9.5, 2.8, -40, 220); line((12, 12.6), (12, 14)); line((12, 17), (12, 17.2))
    elif name == "shield":
        path = QPainterPath(QPointF(12, 3)); path.lineTo(19.5, 6); path.lineTo(19, 13)
        path.quadTo(17, 18.5, 12, 21); path.quadTo(7, 18.5, 5, 13); path.lineTo(4.5, 6); path.closeSubpath()
        p.drawPath(path)


@lru_cache(maxsize=512)
def pixmap(name, color=None, size=20, width=1.8, dpr=2.0):
    if color is None:
        from . import theme
        color = theme.TEXT
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.fill(Qt.transparent)
    pm.setDevicePixelRatio(dpr)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 24.0, size / 24.0)
    pen = QPen(QColor(color), width * 24.0 / size * (size / 20.0))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    _draw(p, name)
    p.end()
    return pm


def icon(name, color=None, size=20):
    return QIcon(pixmap(name, color, size))


def logo_pixmap(size=64, dpr=2.0):
    """App mark: three lines (connections) merging into one download arrow."""
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.fill(Qt.transparent)
    pm.setDevicePixelRatio(dpr)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 64.0
    p.scale(s, s)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#E8A23A"))
    p.drawRoundedRect(QRectF(2, 2, 60, 60), 15, 15)
    pen = QPen(QColor("#1B1305"), 5.2)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    for x0 in (17, 32, 47):
        path = QPainterPath(QPointF(x0, 13))
        path.cubicTo(QPointF(x0, 24), QPointF(32, 24), QPointF(32, 33))
        p.drawPath(path)
    p.drawLine(QPointF(32, 33), QPointF(32, 47))
    path = QPainterPath(QPointF(24, 40))
    path.lineTo(32, 48)
    path.lineTo(40, 40)
    p.drawPath(path)
    p.end()
    return pm


def app_icon():
    ic = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        ic.addPixmap(logo_pixmap(s, 1.0))
    return ic
