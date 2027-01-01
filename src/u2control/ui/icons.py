"""Векторные иконки навигации (рисуются QPainter, без внешних файлов)."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

ICON_COLOR = "#aab3c5"


def _pixmap(name: str, color: str, size: int) -> QPixmap:
    px = size * 2
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.scale(px / 24.0, px / 24.0)
    pen = QPen(QColor(color), 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)

    if name == "overview":
        for x, y in ((4, 4), (13.5, 4), (4, 13.5), (13.5, 13.5)):
            p.drawRoundedRect(QRectF(x, y, 6.5, 6.5), 1.8, 1.8)
    elif name == "buttons":
        for cx, cy in ((12, 6.5), (17.5, 12), (12, 17.5), (6.5, 12)):
            p.drawEllipse(QPointF(cx, cy), 2.9, 2.9)
    elif name == "sticks":
        p.drawEllipse(QPointF(12, 12), 8.2, 8.2)
        p.drawEllipse(QPointF(12, 12), 3.0, 3.0)
        for ang in (0, 90, 180, 270):
            a = math.radians(ang)
            p.drawLine(QPointF(12 + 8.2 * math.cos(a), 12 + 8.2 * math.sin(a)),
                       QPointF(12 + 10.8 * math.cos(a), 12 + 10.8 * math.sin(a)))
    elif name == "triggers":
        path = QPainterPath()
        path.moveTo(8.5, 21)
        path.lineTo(8.5, 9)
        path.cubicTo(8.5, 4.5, 11, 3, 12, 3)
        path.cubicTo(13, 3, 15.5, 4.5, 15.5, 9)
        path.lineTo(15.5, 21)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(8.5, 11.5), QPointF(15.5, 11.5))
        p.drawLine(QPointF(10.5, 8), QPointF(13.5, 8))
    elif name == "rumble":
        p.drawRoundedRect(QRectF(8.5, 5, 7, 14), 2.2, 2.2)
        for dx in (-1, 1):
            cx = 12 + dx * 7.2
            path = QPainterPath()
            path.moveTo(cx + dx * 1.8, 8.5)
            path.lineTo(cx, 12)
            path.lineTo(cx + dx * 1.8, 15.5)
            p.drawPath(path)
    elif name == "gyro":
        p.drawEllipse(QPointF(12, 12), 7.6, 7.6)
        p.save()
        p.translate(12, 12)
        p.rotate(-35)
        p.drawEllipse(QPointF(0, 0), 10.2, 3.6)
        p.restore()
        p.setBrush(pen.color())
        p.drawEllipse(QPointF(12, 12), 1.5, 1.5)
    elif name == "light":
        p.drawEllipse(QPointF(12, 12), 3.8, 3.8)
        for i in range(8):
            a = math.radians(i * 45)
            p.drawLine(QPointF(12 + 6.6 * math.cos(a), 12 + 6.6 * math.sin(a)),
                       QPointF(12 + 9.6 * math.cos(a), 12 + 9.6 * math.sin(a)))
    elif name == "macros":
        bolt = QPainterPath()
        for i, (x, y) in enumerate(((13.5, 2.5), (5.5, 13.2), (11, 13.2), (10, 21.5), (18.5, 10.2), (13, 10.2))):
            (bolt.moveTo if i == 0 else bolt.lineTo)(x, y)
        bolt.closeSubpath()
        p.drawPath(bolt)
    elif name == "profiles":
        top = QPainterPath()
        top.moveTo(12, 3.5)
        top.lineTo(20.5, 8)
        top.lineTo(12, 12.5)
        top.lineTo(3.5, 8)
        top.closeSubpath()
        p.drawPath(top)
        for y0, y1 in ((11.5, 16.5), (15.5, 20.5)):
            path = QPainterPath()
            path.moveTo(3.5, y0)
            path.lineTo(12, y1)
            path.lineTo(20.5, y0)
            p.drawPath(path)
    elif name == "remap":
        p.drawRoundedRect(QRectF(2.5, 6, 19, 12), 2.5, 2.5)
        p.setBrush(pen.color())
        for x in (7.0, 11.0, 15.0):
            p.drawEllipse(QPointF(x, 10.0), 1.05, 1.05)
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(7.5, 14.2), QPointF(16.5, 14.2))
    elif name == "backup":
        path = QPainterPath()
        path.moveTo(4, 14.5)
        path.lineTo(4, 19.5)
        path.lineTo(20, 19.5)
        path.lineTo(20, 14.5)
        p.drawPath(path)
        p.drawLine(QPointF(12, 4), QPointF(12, 14.5))
        p.drawLine(QPointF(8, 10.5), QPointF(12, 14.5))
        p.drawLine(QPointF(16, 10.5), QPointF(12, 14.5))
    elif name == "settings":
        p.drawEllipse(QPointF(12, 12), 6.2, 6.2)
        p.drawEllipse(QPointF(12, 12), 2.1, 2.1)
        for i in range(8):
            a = math.radians(i * 45)
            p.drawLine(QPointF(12 + 6.4 * math.cos(a), 12 + 6.4 * math.sin(a)),
                       QPointF(12 + 9.2 * math.cos(a), 12 + 9.2 * math.sin(a)))
    else:
        p.drawEllipse(QPointF(12, 12), 7, 7)
    p.end()
    pm.setDevicePixelRatio(2.0)
    return pm


def icon(name: str, color: str = ICON_COLOR, size: int = 18) -> QIcon:
    return QIcon(_pixmap(name, color, size))


def pixmap(name: str, color: str = ICON_COLOR, size: int = 18) -> QPixmap:
    return _pixmap(name, color, size)
