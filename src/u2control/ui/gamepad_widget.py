"""Интерактивное изображение геймпада Ultimate 2 Wireless (QPainter).

Основной вид — подготовленные фото реального геймпада:
  * передняя сторона (assets/ultimate2_black.png) — с LED-кольцами, стиками, крестовиной;
  * задняя сторона (assets/ultimate2_black_back.png) — триггеры LT/RT, малые бамперы L4/R4
    (P3/P4) и задние лепестки PL/PR (P2/P1).
Поверх фото рисуются подсветка нажатий, выбранный элемент, LED-кольца, наклон стиков
и чипы для частей, которых не видно на текущей стороне.

Векторный рисунок (геометрия переработана из MIT-проекта 8bitdo-ultimate2-linux,
Copyright (c) 2026 Miguel Sanz) остаётся запасным вариантом и для сиреневой редакции.
"""
from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF,
                           QRadialGradient)
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

W, H = 440, 330

BODY = [(105, 18), (132, 20), (138, 26), (171, 24), (301, 26), (305, 21), (310, 19), (340, 18), (368, 25), (395, 43),
        (396, 52), (406, 60), (417, 82), (428, 128), (439, 227), (439, 260), (435, 285), (428, 301), (418, 313),
        (403, 321), (388, 326), (367, 304), (333, 248), (320, 235), (299, 229), (131, 230), (120, 234), (111, 241),
        (74, 303), (52, 326), (49, 326), (29, 318), (15, 306), (7, 293), (2, 275), (0, 229), (10, 136), (20, 88),
        (30, 66), (36, 57), (44, 52), (44, 43), (49, 39), (75, 24)]

LB_PTS = ((44, 48), (44, 43), (49, 39), (75, 24), (105, 18), (132, 20), (138, 26), (112, 28), (82, 33), (60, 40))
LT_PTS = ((52, 36), (62, 22), (84, 8), (116, 3), (140, 8), (146, 22), (120, 22), (80, 26))
L4_PTS = ((138, 26), (139, 17), (145, 11), (154, 11), (162, 15), (167, 21), (169, 26))

DPAD_CENTER = (159, 175)
DPAD_ARM, DPAD_HALF = 38, 14
DPAD_DIRS = {"Up": (0, -1), "Right": (1, 0), "Down": (0, 1), "Left": (-1, 0)}


def _mirror(pts):
    return tuple((W - x, y) for x, y in pts)


def _dpad_arm(dx, dy):
    cx, cy = DPAD_CENTER
    h, a = DPAD_HALF, DPAD_ARM
    pts = [(-h, 0), (-h, -a), (h, -a), (h, 0)]
    return tuple((cx - y * dx + x * dy, cy + x * dx + y * dy) for x, y in pts)


def _dpad_rot(dx, dy, pts):
    cx, cy = DPAD_CENTER
    return tuple((cx - y * dx + x * dy, cy + x * dx + y * dy) for x, y in pts)


DPAD_ARMS = {n: _dpad_arm(*d) for n, d in DPAD_DIRS.items()}
DPAD_CROSS = tuple(p for d in DPAD_DIRS.values() for p in _dpad_rot(*d, [(-DPAD_HALF, -DPAD_ARM), (DPAD_HALF, -DPAD_ARM),
                                                                      (DPAD_HALF, 0), (-DPAD_HALF, 0)]))

RINGS = ((93, 106, 37.0), (281, 177, 37.0))
STICKS = {"L3": (93, 106), "R3": (281, 177)}
STICK_WELL_R = 32.0

PAD_PL = QRectF(176, 297, 40, 19)   # P2 — левый задний лепесток
PAD_PR = QRectF(224, 297, 40, 19)   # P1 — правый задний лепесток

CIRCLES = {
    "L3": (93, 106, 32.0), "R3": (281, 177, 32.0),
    "Y": (347, 73, 15.0), "A": (347, 136, 15.0), "X": (316, 104, 15.0), "B": (379, 104, 15.0),
    "Select": (162, 67, 10.0), "Start": (277, 67, 10.0), "Home": (220, 67, 14.0), "Star": (250, 99, 10.0),
}

FACE = {"Y": (347, 73), "A": (347, 136), "X": (316, 104), "B": (379, 104)}
FACE_COLORS = {"A": "#34d399", "B": "#ff7a7a", "X": "#38bdf8", "Y": "#fbbf24"}

ALL_PARTS = ["A", "B", "X", "Y", "LB", "RB", "LT", "RT", "L3", "R3", "Select", "Start", "Star",
             "Home", "Up", "Down", "Left", "Right", "P1", "P2", "P3", "P4"]

PART_TOOLTIPS = {
    "A": "A", "B": "B", "X": "X", "Y": "Y", "LB": "LB — левый бампер", "RB": "RB — правый бампер",
    "LT": "LT — левый триггер (сзади сверху)", "RT": "RT — правый триггер (сзади сверху)",
    "L3": "L3 — нажатие левого стика", "R3": "R3 — нажатие правого стика",
    "Select": "Select (−)", "Start": "Start (+)", "Home": "Home (♥)", "Star": "Star (★)",
    "Up": "Крестовина ↑", "Down": "Крестовина ↓", "Left": "Крестовина ←", "Right": "Крестовина →",
    "P1": "PR — правый задний лепесток (P1)", "P2": "PL — левый задний лепесток (P2)",
    "P3": "L4 — малый верхний бампер слева (P3)", "P4": "R4 — малый верхний бампер справа (P4)",
}

# ---------------------------------------------------------------------------
# Фото-режим: система координат 1252x1000, фото 1172x864 в точке (40, 40).
# Координаты элементов измерены по фото (tools/prepare_gamepad_asset.py).
# ---------------------------------------------------------------------------
ASSET_DIR = Path(__file__).resolve().parent.parent / "assets"
PHOTO_FILE = ASSET_DIR / "ultimate2_black.png"
PHOTO_W, PHOTO_H = 1172, 864
PHOTO_X, PHOTO_Y = 40.0, 40.0
LW, LH = 1252, 1000

PHOTO_CIRCLES = {   # имя: (cx, cy, r) в координатах фото
    "A": (932, 284, 46.0), "B": (1019, 197, 46.0), "X": (849, 197, 46.0), "Y": (931, 119, 46.0),
    "Select": (428, 105, 30.0), "Start": (736, 105, 30.0), "Home": (584, 103, 40.0), "Star": (663, 190, 31.0),
}
PHOTO_STICKS = {"L3": (239, 203), "R3": (757, 388)}
PHOTO_STICK_R = 78.0
PHOTO_DPAD_HIT = {  # x, y, w, h: зона нажатия плеча крестовины
    "Up": (378, 304, 74, 88), "Down": (378, 398, 74, 92), "Left": (314, 358, 98, 72), "Right": (418, 358, 100, 72),
}
PHOTO_DPAD_SHOW = {  # x, y, w, h: подсветка плеча
    "Up": (384, 310, 62, 76), "Down": (384, 406, 62, 74), "Left": (320, 365, 84, 60), "Right": (430, 365, 86, 60),
}
PHOTO_POLYS = {
    "LB": [(112, 84), (140, 52), (185, 32), (245, 12), (305, 4), (345, 4), (356, 14), (356, 34), (300, 38),
           (230, 50), (170, 68), (130, 86)],
    "RB": [(806, 24), (815, 8), (845, 3), (900, 3), (955, 13), (1005, 34), (1040, 58), (1053, 80), (1040, 86),
           (1000, 68), (950, 48), (890, 36), (840, 26), (808, 24)],
    "P3": [(296, 16), (326, 5), (355, 4), (357, 32), (330, 38), (300, 36)],
    "P4": [(806, 26), (812, 8), (840, 3), (868, 5), (868, 26), (836, 27)],
}
# Чипы для частей, невидимых на фото спереди: триггеры LT/RT и задние лепестки PL/PR
PHOTO_CHIPS = {
    "LT": QRectF(16, 42, 118, 48), "RT": QRectF(1118, 42, 118, 48),
    "P2": QRectF(486, 910, 132, 50), "P1": QRectF(634, 910, 132, 50),
}
PHOTO_CHIP_TEXT = {"LT": "LT", "RT": "RT", "P2": "PL", "P1": "PR"}
# Подписи-бейджи малых бамперов L4/R4 на лицевой стороне (логические координаты)
FRONT_BADGES = {"P3": QRectF(328, 86, 62, 30), "P4": QRectF(862, 86, 62, 30)}
FRONT_BADGE_TEXT = {"P3": "L4", "P4": "R4"}
PHOTO_RINGS = ((239.0, 203.0, 84.0), (757.0, 388.0, 84.0))   # центры LED-колец (x, y, радиус) в координатах фото
PHOTO_LED_R = 5.2

PHOTO_BACK_FILE = ASSET_DIR / "ultimate2_black_back.png"

# Задняя сторона — та же рамка 1172x864, что и передняя (см. tools/prepare_gamepad_asset.py).
# P1 = PR (правый лепесток; на виде сзади он слева), P2 = PL (левый лепесток; справа),
# P3 = L4 и P4 = R4 — малые верхние бамперы, LT/RT — курки.
BACK_PARTS = ("LT", "P3", "P4", "RT", "P1", "P2")
BACK_POLYS = {
    "LT": [(102, 118), (112, 80), (142, 54), (196, 34), (256, 24), (284, 24), (286, 140), (252, 158),
           (184, 164), (124, 154), (100, 134)],
    "RT": [(898, 30), (950, 26), (1010, 42), (1054, 78), (1072, 110), (1066, 148), (1030, 166),
           (970, 172), (916, 166), (898, 140), (896, 80)],
    "P3": [(291, 44), (298, 32), (330, 26), (362, 29), (375, 42), (376, 60), (362, 72), (326, 76),
           (298, 70), (289, 58)],
    "P4": [(798, 46), (808, 32), (834, 25), (870, 28), (890, 42), (892, 60), (876, 72), (842, 76),
           (812, 70), (800, 58)],
    "P1": [(298, 356), (378, 356), (392, 380), (392, 432), (374, 456), (340, 504), (320, 528),
           (292, 528), (268, 508), (256, 460), (258, 420), (272, 386), (288, 362)],
    "P2": [(798, 356), (880, 356), (896, 380), (908, 432), (906, 480), (890, 512), (870, 528),
           (850, 524), (822, 492), (788, 450), (772, 424), (772, 382)],
}

_PHOTO: QPixmap | None = None
_PHOTO_TRIED = False
_PHOTO_BACK: QPixmap | None = None
_PHOTO_BACK_TRIED = False


def _photo_pixmap() -> QPixmap | None:
    global _PHOTO, _PHOTO_TRIED
    if not _PHOTO_TRIED:
        _PHOTO_TRIED = True
        if PHOTO_FILE.is_file():
            pm = QPixmap(str(PHOTO_FILE))
            if not pm.isNull():
                _PHOTO = pm
    return _PHOTO


def _photo_back_pixmap() -> QPixmap | None:
    global _PHOTO_BACK, _PHOTO_BACK_TRIED
    if not _PHOTO_BACK_TRIED:
        _PHOTO_BACK_TRIED = True
        if PHOTO_BACK_FILE.is_file():
            pm = QPixmap(str(PHOTO_BACK_FILE))
            if not pm.isNull():
                _PHOTO_BACK = pm
    return _PHOTO_BACK


def _photo_pt(x: float, y: float) -> QPointF:
    return QPointF(PHOTO_X + x, PHOTO_Y + y)


def _build_photo_poly_paths() -> dict[str, QPainterPath]:
    out: dict[str, QPainterPath] = {}
    for name, pts in PHOTO_POLYS.items():
        path = QPainterPath()
        path.addPolygon(QPolygonF([QPointF(x, y) for x, y in pts]))
        path.closeSubpath()
        out[name] = path
    return out


_PHOTO_POLY_PATHS = _build_photo_poly_paths()

# подпись на рисунке для каждой физической кнопки
PRINTED = {"P1": "PR", "P2": "PL", "P3": "L4", "P4": "R4"}
_POLY_LABELS = {"LT": (112, 14), "RT": (328, 14), "LB": (92, 29), "RB": (348, 29), "P3": (154, 20), "P4": (286, 20)}

LED_COUNT = 24
LED_R = 2.7


def _poly(pts) -> QPolygonF:
    return QPolygonF([QPointF(x, y) for x, y in pts])


def _smooth_closed(pts, tension: float = 1.0) -> QPainterPath:
    """Замкнутый сглаженный контур (Catmull-Rom -> кубические Безье)."""
    n = len(pts)
    k = tension / 6.0
    path = QPainterPath()
    path.moveTo(*pts[0])
    for i in range(n):
        p0, p1, p2, p3 = pts[(i - 1) % n], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        c1 = (p1[0] + (p2[0] - p0[0]) * k, p1[1] + (p2[1] - p0[1]) * k)
        c2 = (p2[0] - (p3[0] - p1[0]) * k, p2[1] - (p3[1] - p1[1]) * k)
        path.cubicTo(c1[0], c1[1], c2[0], c2[1], p2[0], p2[1])
    path.closeSubpath()
    return path


def _circle_path(cx, cy, r) -> QPainterPath:
    p = QPainterPath()
    p.addEllipse(QPointF(cx, cy), r, r)
    return p


def _rounded_poly_path(pts, radius: float = 4.0) -> QPainterPath:
    """Полигон со слегка скруглёнными углами."""
    path = QPainterPath()
    n = len(pts)
    for i in range(n):
        p_prev, p, p_next = QPointF(*pts[(i - 1) % n]), QPointF(*pts[i]), QPointF(*pts[(i + 1) % n])
        v1 = p_prev - p
        v2 = p_next - p
        l1, l2 = math.hypot(v1.x(), v1.y()), math.hypot(v2.x(), v2.y())
        r = min(radius, l1 / 2, l2 / 2)
        a = p + v1 / l1 * r
        b = p + v2 / l2 * r
        if i == 0:
            path.moveTo(a)
        else:
            path.lineTo(a)
        path.quadTo(p, b)
    path.closeSubpath()
    return path


def _build_hits() -> dict[str, QPainterPath]:
    hits: dict[str, QPainterPath] = {}
    hits["LT"] = _rounded_poly_path(LT_PTS, 6)
    hits["RT"] = _rounded_poly_path(_mirror(LT_PTS), 6)
    hits["LB"] = _rounded_poly_path(LB_PTS, 4)
    hits["RB"] = _rounded_poly_path(_mirror(LB_PTS), 4)
    hits["P3"] = _rounded_poly_path(L4_PTS, 3)
    hits["P4"] = _rounded_poly_path(_mirror(L4_PTS), 3)
    for name, (x1, w) in (("P2", (176, 40)), ("P1", (224, 40))):
        p = QPainterPath()
        p.addRoundedRect(QRectF(x1, 296, w, 21), 8, 8)
        hits[name] = p
    for name, (cx, cy, r) in CIRCLES.items():
        hits[name] = _circle_path(cx, cy, r + 1)
    for name in DPAD_DIRS:
        hits[name] = _quad_hit(name)
    return hits


def _quad_hit(name: str) -> QPainterPath:
    """Зона нажатия плеча крестовины (прямоугольник от центра к краю)."""
    cx, cy = DPAD_CENTER
    h, a = DPAD_HALF, DPAD_ARM
    rects = {"Up": (cx - h, cy - a, 2 * h, a), "Down": (cx - h, cy, 2 * h, a),
             "Left": (cx - a, cy - h, a, 2 * h), "Right": (cx, cy - h, a, 2 * h)}
    x, y, w, hh = rects[name]
    p = QPainterPath()
    p.addRect(QRectF(x, y, w, hh))
    return p


HITS = _build_hits()


def _build_back_paths() -> dict[str, QPainterPath]:
    return {name: _smooth_closed(pts, 0.55) for name, pts in BACK_POLYS.items()}


_BACK_PATHS = _build_back_paths()


def _mix(c1: str, c2: str, t: float) -> QColor:
    a, b = QColor(c1), QColor(c2)
    t = max(0.0, min(1.0, t))
    return QColor(int(a.red() + (b.red() - a.red()) * t), int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t))


class GamepadWidget(QWidget):
    """Рисунок геймпада. Клик по кнопке -> ``partClicked(имя)``."""

    partClicked = Signal(str)
    ledClicked = Signal(int)

    def __init__(self, parent=None, interactive: bool = False, show_leds: bool = True):
        super().__init__(parent)
        self.interactive = interactive
        self.show_leds = show_leds
        self.pressed: set[str] = set()
        self.selected: str | None = None
        self.hovered: str | None = None
        self.led_colors: list[str] | None = None
        self.select_leds = False
        self.selected_led: int | None = None
        self._hovered_led: int | None = None
        self.ls_tilt = (0.0, 0.0)
        self.rs_tilt = (0.0, 0.0)
        self.trigger_level = {"LT": 0.0, "RT": 0.0}
        self.lilac = False
        self.side = "front"              # "front" | "back" (фото-режим)
        self.extra_active: set[str] = set()   # P1..P4, у которых сейчас срабатывает назначенная функция
        self._scale = 1.0
        self._ox = 0.0
        self._oy = 0.0
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumSize(320, 240)

    # ------------------------------------------------------------ API
    def set_pressed(self, names) -> None:
        names = set(names)
        if names != self.pressed:
            self.pressed = names
            self.update()

    def set_selected(self, name: str | None) -> None:
        if name != self.selected:
            self.selected = name
            self.update()

    def set_led_colors(self, colors: list[str] | None) -> None:
        self.led_colors = colors
        self.update()

    def set_tilts(self, ls=(0.0, 0.0), rs=(0.0, 0.0)) -> None:
        if ls != self.ls_tilt or rs != self.rs_tilt:
            self.ls_tilt, self.rs_tilt = ls, rs
            self.update()

    def set_trigger_levels(self, lt: float, rt: float) -> None:
        if (lt, rt) != (self.trigger_level["LT"], self.trigger_level["RT"]):
            self.trigger_level = {"LT": lt, "RT": rt}
            self.update()

    def set_side(self, side: str) -> None:
        side = "back" if side == "back" else "front"
        if side != self.side:
            self.side = side
            self.hovered = None
            self._hovered_led = None
            self.update()

    def supports_back(self) -> bool:
        return (not self.lilac) and _photo_back_pixmap() is not None

    def set_extra_active(self, names) -> None:
        names = set(names)
        if names != self.extra_active:
            self.extra_active = names
            self.update()

    def sizeHint(self) -> QSize:
        return QSize(520, 420)

    # ------------------------------------------------------------ геометрия
    def _use_photo(self) -> bool:
        """Фото-режим: есть подготовленное фото текущей стороны и это не сиреневая редакция."""
        if self.lilac:
            return False
        if self.side == "back":
            return _photo_back_pixmap() is not None
        return _photo_pixmap() is not None

    def _update_transform(self) -> None:
        w, h = self.width(), self.height()
        lw, lh = (LW, LH) if self._use_photo() else (W, H)
        self._scale = min(w / lw, h / lh)
        self._ox = (w - lw * self._scale) / 2
        self._oy = (h - lh * self._scale) / 2

    def _to_logical(self, pos) -> QPointF:
        return QPointF((pos.x() - self._ox) / self._scale, (pos.y() - self._oy) / self._scale)

    def _hit(self, pos) -> str | None:
        p = self._to_logical(pos)
        if self._use_photo():
            if self.side == "back":
                q = QPointF(p.x() - PHOTO_X, p.y() - PHOTO_Y)
                for name in ("P3", "P4", "P1", "P2", "LT", "RT"):
                    if _BACK_PATHS[name].contains(q):
                        return name
                return None
            return self._photo_hit(p)
        for name in ("P1", "P2", "P3", "P4", "Select", "Start", "Star", "Home"):
            if HITS[name].contains(p):
                return name
        for name in ("Y", "A", "X", "B", "L3", "R3", "Up", "Down", "Left", "Right",
                     "LB", "RB", "LT", "RT"):
            if HITS[name].contains(p):
                return name
        return None

    @staticmethod
    def _photo_hit(p: QPointF) -> str | None:
        for name in ("LT", "RT", "P2", "P1"):
            if PHOTO_CHIPS[name].contains(p):
                return name
        for name, rect in FRONT_BADGES.items():
            if rect.contains(p):
                return name
        x, y = p.x() - PHOTO_X, p.y() - PHOTO_Y
        q = QPointF(x, y)
        for name in ("P3", "P4", "LB", "RB"):
            if _PHOTO_POLY_PATHS[name].contains(q):
                return name
        for name, (cx, cy, r) in PHOTO_CIRCLES.items():
            if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                return name
        for name, (cx, cy) in PHOTO_STICKS.items():
            if (x - cx) ** 2 + (y - cy) ** 2 <= PHOTO_STICK_R ** 2:
                return name
        for name, (rx, ry, rw, rh) in PHOTO_DPAD_HIT.items():
            if rx <= x <= rx + rw and ry <= y <= ry + rh:
                return name
        return None

    def _led_at(self, pos) -> int | None:
        p = self._to_logical(pos)
        if self._use_photo():
            if self.side == "back":
                return None
            qx, qy = p.x() - PHOTO_X, p.y() - PHOTO_Y
            for ci, (cx, cy, r) in enumerate(PHOTO_RINGS):
                for k in range(12):
                    ang = math.radians(-90 + k * 30)
                    x, y = cx + r * math.cos(ang), cy + r * math.sin(ang)
                    if math.hypot(qx - x, qy - y) <= 11.5:
                        return ci * 12 + k
            return None
        for ci, (cx, cy, r) in enumerate(RINGS):
            for k in range(12):
                ang = math.radians(-90 + k * 30)
                x, y = cx + r * math.cos(ang), cy + r * math.sin(ang)
                if math.hypot(p.x() - x, p.y() - y) <= 9.5:
                    return ci * 12 + k
        return None

    def mouseMoveEvent(self, event) -> None:
        if self.select_leds:
            led = self._led_at(event.position())
            if led != self._hovered_led:
                self._hovered_led = led
                self.setCursor(Qt.PointingHandCursor if led is not None else Qt.ArrowCursor)
                self.update()
            if led is not None:
                return
        if not self.interactive:
            self.unsetCursor()
            return
        part = self._hit(event.position())
        if part != self.hovered:
            self.hovered = part
            self.setCursor(Qt.PointingHandCursor if part else Qt.ArrowCursor)
            if part:
                QToolTip.showText(event.globalPosition().toPoint(), PART_TOOLTIPS.get(part, part), self)
            else:
                QToolTip.hideText()
            self.update()

    def leaveEvent(self, event) -> None:
        changed = False
        if self.hovered is not None:
            self.hovered = None
            changed = True
        if self._hovered_led is not None:
            self._hovered_led = None
            changed = True
        if self.interactive:
            QToolTip.hideText()
        if changed:
            self.update()

    def mousePressEvent(self, event) -> None:
        if self.select_leds and event.button() == Qt.LeftButton:
            led = self._led_at(event.position())
            if led is not None:
                self.selected_led = led
                self.ledClicked.emit(led)
                self.update()
                event.accept()
                return
        if self.interactive and event.button() == Qt.LeftButton:
            part = self._hit(event.position())
            if part:
                self.partClicked.emit(part)
                event.accept()
                return
        super().mousePressEvent(event)

    # ------------------------------------------------------------ отрисовка
    def paintEvent(self, _event) -> None:
        self._update_transform()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.translate(self._ox, self._oy)
        p.scale(self._scale, self._scale)

        if self._use_photo():
            if self.side == "back":
                self._paint_photo_back(p)
            else:
                self._paint_photo(p)
        else:
            self._paint_triggers(p)
            self._paint_body(p)
            self._paint_shoulders(p)
            self._paint_dpad(p)
            self._paint_leds_and_sticks(p)
            self._paint_face(p)
            self._paint_paddles(p)
            self._paint_details(p)
        p.end()

    # ------------------------------------------------------------ фото-режим
    def _paint_photo(self, p: QPainter) -> None:
        pm = _photo_pixmap()
        if pm is None:
            return
        p.drawPixmap(QRectF(PHOTO_X, PHOTO_Y, PHOTO_W, PHOTO_H), pm, QRectF(pm.rect()))

        def overlay(path: QPainterPath, name: str, pressed_fill: QColor | None = None) -> None:
            if self._is_pressed(name) or name in self.extra_active:
                p.setPen(QPen(QColor("#eadfff"), 3.0))
                p.setBrush(pressed_fill or QColor(124, 92, 255, 150))
                p.drawPath(path)
            elif self.hovered == name and self.interactive:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 30))
                p.drawPath(path)
            if self._is_selected(name):
                p.setPen(QPen(QColor("#c9bcff"), 3.6))
                p.setBrush(Qt.NoBrush)
                p.drawPath(path)

        p.save()
        p.translate(PHOTO_X, PHOTO_Y)
        # плечи и малые верхние бамперы
        for name in ("LB", "RB", "P3", "P4"):
            overlay(_PHOTO_POLY_PATHS[name], name, QColor(124, 92, 255, 140))
        # крестовина
        for name, (rx, ry, rw, rh) in PHOTO_DPAD_SHOW.items():
            path = QPainterPath()
            path.addRoundedRect(QRectF(rx, ry, rw, rh), 15, 15)
            overlay(path, name, QColor(124, 92, 255, 165))
        # стики (нажатие L3/R3)
        for name, (cx, cy) in PHOTO_STICKS.items():
            path = QPainterPath()
            path.addEllipse(QPointF(cx, cy), PHOTO_STICK_R - 2, PHOTO_STICK_R - 2)
            overlay(path, name, QColor(124, 92, 255, 92))
        # лицевые кнопки и центр
        for name, (cx, cy, r) in PHOTO_CIRCLES.items():
            path = QPainterPath()
            path.addEllipse(QPointF(cx, cy), r, r)
            overlay(path, name, QColor(124, 92, 255, 170))
        # LED-кольца поверх приглушённых колец на фото
        if self.show_leds and self.led_colors:
            for ci, (cx, cy, r) in enumerate(PHOTO_RINGS):
                for k in range(12):
                    idx = ci * 12 + k
                    if idx >= len(self.led_colors):
                        continue
                    ang = math.radians(-90 + k * 30)
                    x, y = cx + r * math.cos(ang), cy + r * math.sin(ang)
                    col = QColor(self.led_colors[idx])
                    glow = QColor(col)
                    glow.setAlpha(100)
                    p.setPen(Qt.NoPen)
                    p.setBrush(glow)
                    p.drawEllipse(QPointF(x, y), PHOTO_LED_R + 4.4, PHOTO_LED_R + 4.4)
                    p.setBrush(col)
                    p.drawEllipse(QPointF(x, y), PHOTO_LED_R, PHOTO_LED_R)
                    if self.select_leds and self.selected_led == idx:
                        p.setPen(QPen(QColor("#ffffff"), 2.2))
                        p.setBrush(Qt.NoBrush)
                        p.drawEllipse(QPointF(x, y), PHOTO_LED_R + 5.6, PHOTO_LED_R + 5.6)
                    elif self.select_leds and self._hovered_led == idx:
                        p.setPen(QPen(QColor("#d6ccff"), 1.8))
                        p.setBrush(Qt.NoBrush)
                        p.drawEllipse(QPointF(x, y), PHOTO_LED_R + 4.8, PHOTO_LED_R + 4.8)
        # наклон стиков: светящаяся точка, смещённая по направлению наклона
        for name, tilt in (("L3", self.ls_tilt), ("R3", self.rs_tilt)):
            mag = math.hypot(tilt[0], tilt[1])
            if mag > 0.08:
                cx, cy = PHOTO_STICKS[name]
                px, py = cx + tilt[0] * 42.0, cy - tilt[1] * 42.0
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(150, 128, 255, 105))
                p.drawEllipse(QPointF(px, py), 14, 14)
                p.setBrush(QColor("#f3efff"))
                p.drawEllipse(QPointF(px, py), 5.4, 5.4)
        p.restore()

        # чипы LT/RT (триггеры) и PL/PR (задние лепестки)
        self._paint_photo_chips(p)

    def _paint_photo_chips(self, p: QPainter) -> None:
        f = QFont("Segoe UI")
        f.setPixelSize(24)
        f.setBold(True)
        for name, rect in PHOTO_CHIPS.items():
            pressed = self._is_pressed(name) or name in self.extra_active
            hovered = self.hovered == name and self.interactive
            selected = self._is_selected(name)
            path = QPainterPath()
            path.addRoundedRect(rect, 13, 13)
            if pressed:
                p.setBrush(QColor(124, 92, 255, 235))
            else:
                p.setBrush(QColor(28, 32, 43, 240))
            if selected:
                p.setPen(QPen(QColor("#c9bcff"), 3.0))
            elif pressed:
                p.setPen(QPen(QColor("#eadfff"), 2.0))
            elif hovered:
                p.setPen(QPen(QColor("#8d96a8"), 1.8))
            else:
                p.setPen(QPen(QColor("#3d4558"), 1.5))
            p.drawPath(path)
            if name in ("LT", "RT"):
                lvl = max(0.0, min(1.0, self.trigger_level.get(name, 0.0)))
                if lvl > 0.02 and not pressed:
                    p.save()
                    p.setClipPath(path)
                    hgt = rect.height() * lvl
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(124, 92, 255, 150))
                    p.drawRect(QRectF(rect.x(), rect.y() + rect.height() - hgt, rect.width(), hgt))
                    p.restore()
            p.setFont(f)
            p.setPen(QPen(QColor("#ffffff") if (pressed or selected) else QColor("#c3cbdd")))
            p.drawText(rect, Qt.AlignCenter, PHOTO_CHIP_TEXT[name])
        # подписи L4 / R4 на лицевой стороне
        fb = QFont("Segoe UI")
        fb.setPixelSize(18)
        fb.setBold(True)
        p.setFont(fb)
        for name, rect in FRONT_BADGES.items():
            active = self._is_pressed(name) or name in self.extra_active
            hovered = self.hovered == name and self.interactive
            selected = self._is_selected(name)
            path = QPainterPath()
            path.addRoundedRect(rect, 9, 9)
            p.setBrush(QColor(124, 92, 255, 235) if active else QColor(24, 27, 36, 225))
            if selected:
                p.setPen(QPen(QColor("#c9bcff"), 2.6))
            elif active:
                p.setPen(QPen(QColor("#eadfff"), 1.8))
            elif hovered:
                p.setPen(QPen(QColor("#8d96a8"), 1.6))
            else:
                p.setPen(QPen(QColor("#4a5468"), 1.4))
            p.drawPath(path)
            p.setPen(QPen(QColor("#ffffff") if (active or selected) else QColor("#c6cfe0")))
            p.drawText(rect, Qt.AlignCenter, FRONT_BADGE_TEXT[name])

    # ------------------------------------------------------------ фото: задняя сторона
    def _paint_photo_back(self, p: QPainter) -> None:
        pm = _photo_back_pixmap()
        if pm is None:
            return
        p.drawPixmap(QRectF(PHOTO_X, PHOTO_Y, PHOTO_W, PHOTO_H), pm, QRectF(pm.rect()))

        def active(name: str) -> bool:
            return self._is_pressed(name) or name in self.extra_active

        p.save()
        p.translate(PHOTO_X, PHOTO_Y)
        # триггеры: заливка по уровню нажатия, рамка при нажатии
        for name in ("LT", "RT"):
            path = _BACK_PATHS[name]
            lvl = max(0.0, min(1.0, self.trigger_level.get(name, 0.0)))
            is_on = self._is_pressed(name)
            if is_on or lvl > 0.03:
                alpha = int(80 + 150 * lvl)
                p.setPen(QPen(QColor("#eadfff"), 3.0) if is_on else Qt.NoPen)
                p.setBrush(QColor(124, 92, 255, max(80, min(235, alpha))))
                p.drawPath(path)
            elif self.hovered == name and self.interactive:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 30))
                p.drawPath(path)
            if self._is_selected(name):
                p.setPen(QPen(QColor("#c9bcff"), 3.6))
                p.setBrush(Qt.NoBrush)
                p.drawPath(path)
        # малые бамперы L4/R4 и задние лепестки PR/PL
        for name in ("P3", "P4", "P1", "P2"):
            path = _BACK_PATHS[name]
            if active(name):
                p.setPen(QPen(QColor("#eadfff"), 3.0))
                p.setBrush(QColor(124, 92, 255, 170))
                p.drawPath(path)
            elif self.hovered == name and self.interactive:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 30))
                p.drawPath(path)
            if self._is_selected(name):
                p.setPen(QPen(QColor("#c9bcff"), 3.6))
                p.setBrush(Qt.NoBrush)
                p.drawPath(path)
        p.restore()

        # подписи-бейджи (логические координаты; фото сзади занимает ту же рамку)
        f = QFont("Segoe UI")
        f.setPixelSize(18)
        f.setBold(True)
        p.setFont(f)
        badges = {
            "LT": (QRectF(PHOTO_X + 6, PHOTO_Y + 74, 58, 30), "LT"),
            "RT": (QRectF(PHOTO_X + 1108, PHOTO_Y + 74, 58, 30), "RT"),
            "P3": (QRectF(PHOTO_X + 302, PHOTO_Y + 92, 62, 30), "L4"),
            "P4": (QRectF(PHOTO_X + 808, PHOTO_Y + 92, 62, 30), "R4"),
            "P1": (QRectF(PHOTO_X + 400, PHOTO_Y + 420, 58, 30), "PR"),
            "P2": (QRectF(PHOTO_X + 704, PHOTO_Y + 420, 58, 30), "PL"),
        }
        for name, (rect, text) in badges.items():
            if name in ("LT", "RT"):
                is_on = self._is_pressed(name)
            else:
                is_on = active(name)
            hovered = self.hovered == name and self.interactive
            selected = self._is_selected(name)
            path = QPainterPath()
            path.addRoundedRect(rect, 9, 9)
            p.setBrush(QColor(124, 92, 255, 235) if is_on else QColor(22, 25, 33, 225))
            if selected:
                p.setPen(QPen(QColor("#c9bcff"), 2.6))
            elif is_on:
                p.setPen(QPen(QColor("#eadfff"), 1.8))
            elif hovered:
                p.setPen(QPen(QColor("#8d96a8"), 1.6))
            else:
                p.setPen(QPen(QColor("#556078"), 1.4))
            p.drawPath(path)
            p.setPen(QPen(QColor("#ffffff") if (is_on or selected) else QColor("#c6cfe0")))
            p.drawText(rect, Qt.AlignCenter, text)

    # --- вспомогательные
    def _is_pressed(self, name: str) -> bool:
        return name in self.pressed

    def _is_selected(self, name: str) -> bool:
        return name == self.selected

    def _part_fill(self, name: str, base: str = "#252a35", base2: str | None = None) -> QBrush:
        if self._is_pressed(name):
            g = QLinearGradient(0, 0, 0, H)
            g.setColorAt(0, QColor("#9c86ff"))
            g.setColorAt(1, QColor("#6a4cf0"))
            return QBrush(g)
        bg = QColor(base)
        if self.hovered == name and self.interactive:
            bg = bg.lighter(125)
        if base2:
            g = QLinearGradient(0, 0, 0, H)
            g.setColorAt(0, bg)
            g.setColorAt(1, QColor(base2))
            return QBrush(g)
        return QBrush(bg)

    def _outline_pen(self, name: str, width: float = 1.4, default: str = "#454d60") -> QPen:
        if self._is_selected(name):
            return QPen(QColor("#b9a8ff"), 2.2)
        if self._is_pressed(name):
            return QPen(QColor("#d6ccff"), 1.6)
        return QPen(QColor(default), width)

    def _paint_triggers(self, p: QPainter) -> None:
        for name, pts in (("LT", LT_PTS), ("RT", _mirror(LT_PTS))):
            path = _rounded_poly_path(pts, 7)
            p.setPen(self._outline_pen(name))
            p.setBrush(self._part_fill(name, "#1d212b", "#13161d"))
            p.drawPath(path)
            lvl = self.trigger_level.get(name, 0.0)
            if lvl > 0.02 and name not in self.pressed:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(124, 92, 255, int(40 + 150 * lvl)))
                p.drawPath(path)
            p.setPen(self._outline_pen(name))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)

    def _paint_body(self, p: QPainter) -> None:
        path = _smooth_closed(BODY, 1.0)
        g = QLinearGradient(0, 0, 0, H)
        if self.lilac:
            g.setColorAt(0.0, QColor("#3a3145"))
            g.setColorAt(0.45, QColor("#2c2637"))
            g.setColorAt(1.0, QColor("#1d1a27"))
        else:
            g.setColorAt(0.0, QColor("#2b303d"))
            g.setColorAt(0.5, QColor("#20242e"))
            g.setColorAt(1.0, QColor("#161920"))
        p.setBrush(QBrush(g))
        p.setPen(QPen(QColor("#4a5266" if not self.lilac else "#6d5d80"), 1.6))
        p.drawPath(path)
        # лёгкий блик сверху
        hl = _smooth_closed(BODY, 1.0)
        p.save()
        p.setClipPath(hl)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 8))
        p.drawEllipse(QPointF(220, -70), 240, 120)
        p.restore()

    def _paint_details(self, p: QPainter) -> None:
        pen = QPen(QColor("#343c4d"), 1.4, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        # дуга между рукоятками
        arc = QPainterPath()
        arc.moveTo(84, 306)
        arc.cubicTo(112, 248, 132, 240, 150, 238)
        arc.lineTo(290, 238)
        arc.cubicTo(308, 240, 328, 248, 356, 306)
        p.drawPath(arc)
        # контуры рукояток
        for pts in (((60, 168), (36, 233), (26, 280), (34, 318)), ((380, 168), (404, 233), (414, 280), (406, 318))):
            c = QPainterPath()
            c.moveTo(*pts[0])
            c.cubicTo(*pts[1], *pts[2], *pts[3])
            p.setPen(QPen(QColor("#303748"), 1.2, Qt.SolidLine, Qt.RoundCap))
            p.drawPath(c)

    def _paint_shoulders(self, p: QPainter) -> None:
        for name, pts in (("LB", LB_PTS), ("RB", _mirror(LB_PTS))):
            path = _smooth_closed(pts, 0.8)
            p.setPen(self._outline_pen(name))
            p.setBrush(self._part_fill(name, "#2b3140", "#1d212b"))
            p.drawPath(path)
        for name, pts in (("P3", L4_PTS), ("P4", _mirror(L4_PTS))):
            path = _rounded_poly_path(pts, 3.5)
            p.setPen(self._outline_pen(name))
            p.setBrush(self._part_fill(name, "#323a4c", "#222733"))
            p.drawPath(path)
        f = QFont("Segoe UI", 1)
        f.setPixelSize(9)
        f.setBold(True)
        p.setFont(f)
        for name, (x, y) in _POLY_LABELS.items():
            p.setPen(QPen(QColor("#ffffff" if self._is_pressed(name) else "#aab3c7")))
            p.drawText(QRectF(x - 20, y - 7, 40, 14), Qt.AlignCenter, name if name in ("LT", "RT", "LB", "RB") else PRINTED[name])

    def _paint_dpad(self, p: QPainter) -> None:
        cx, cy = DPAD_CENTER
        h, a = DPAD_HALF, DPAD_ARM
        cross = QPainterPath()
        cross.addRoundedRect(QRectF(cx - h, cy - a, 2 * h, 2 * a), 6, 6)
        cross = cross.united(_rounded_rect_path(QRectF(cx - a, cy - h, 2 * a, 2 * h), 6))
        # тень
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 60))
        p.drawPath(cross.translated(0, 2))
        g = QLinearGradient(0, cy - a, 0, cy + a)
        g.setColorAt(0, QColor("#2e3442"))
        g.setColorAt(1, QColor("#1d212b"))
        p.setBrush(QBrush(g))
        p.setPen(QPen(QColor("#434b5e"), 1.3))
        p.drawPath(cross)
        # нажатые/наведённые плечи
        arm_polys = {"Up": [(-h, -a), (h, -a), (h, 0), (-h, 0)], "Down": [(-h, 0), (h, 0), (h, a), (-h, a)],
                     "Left": [(-a, -h), (0, -h), (0, h), (-a, h)], "Right": [(0, -h), (a, -h), (a, h), (0, h)]}
        for name, pts in arm_polys.items():
            poly = QPainterPath()
            poly.addPolygon(_poly([(cx + x, cy + y) for x, y in pts]))
            poly = poly.intersected(cross)
            if self._is_pressed(name):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#7c5cff"))
                p.drawPath(poly)
            elif self.hovered == name and self.interactive:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 16))
                p.drawPath(poly)
            if self._is_selected(name):
                p.setPen(QPen(QColor("#b9a8ff"), 2.0))
                p.setBrush(Qt.NoBrush)
                p.drawPath(poly)
        # стрелки-уголки на плечах
        p.setBrush(Qt.NoBrush)
        for name, (dx, dy) in DPAD_DIRS.items():
            col = QColor("#ffffff") if self._is_pressed(name) else QColor("#8791a6")
            p.setPen(QPen(col, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            tx, ty = cx + dx * 27, cy + dy * 27
            px, py = -dy, dx      # перпендикуляр
            chev = QPainterPath()
            chev.moveTo(tx - dx * 3 + px * 4.5, ty - dy * 3 + py * 4.5)
            chev.lineTo(tx + dx * 2, ty + dy * 2)
            chev.lineTo(tx - dx * 3 - px * 4.5, ty - dy * 3 - py * 4.5)
            p.drawPath(chev)

    def _paint_leds_and_sticks(self, p: QPainter) -> None:
        colors = self.led_colors
        if self.show_leds:
            for ci, (cx, cy, r) in enumerate(RINGS):
                for k in range(12):
                    idx = ci * 12 + k
                    ang = math.radians(-90 + k * 30)
                    x, y = cx + r * math.cos(ang), cy + r * math.sin(ang)
                    if colors and idx < len(colors):
                        col = QColor(colors[idx])
                        glow = QColor(col)
                        glow.setAlpha(70)
                        p.setPen(Qt.NoPen)
                        p.setBrush(glow)
                        p.drawEllipse(QPointF(x, y), LED_R + 2.4, LED_R + 2.4)
                        p.setBrush(col)
                        p.drawEllipse(QPointF(x, y), LED_R, LED_R)
                    else:
                        p.setPen(Qt.NoPen)
                        p.setBrush(QColor("#343b4c"))
                        p.drawEllipse(QPointF(x, y), LED_R - 0.6, LED_R - 0.6)
                    if self.select_leds and self.selected_led == idx:
                        p.setPen(QPen(QColor("#ffffff"), 1.8))
                        p.setBrush(Qt.NoBrush)
                        p.drawEllipse(QPointF(x, y), LED_R + 3.4, LED_R + 3.4)
                    elif self.select_leds and self._hovered_led == idx:
                        p.setPen(QPen(QColor("#cfc4ff"), 1.4))
                        p.setBrush(Qt.NoBrush)
                        p.drawEllipse(QPointF(x, y), LED_R + 2.8, LED_R + 2.8)

        for name, (cx, cy) in STICKS.items():
            tilt = self.ls_tilt if name == "L3" else self.rs_tilt
            # колодец
            p.setPen(QPen(QColor("#0c0e13"), 2))
            p.setBrush(QColor("#0e1016"))
            p.drawEllipse(QPointF(cx, cy), STICK_WELL_R - 4, STICK_WELL_R - 4)
            p.setPen(QPen(QColor("#2b3140"), 1.2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(cx, cy), STICK_WELL_R - 4, STICK_WELL_R - 4)
            # основание грибка
            p.setPen(QPen(QColor("#3b4355"), 1.2))
            p.setBrush(QColor("#151821"))
            p.drawEllipse(QPointF(cx, cy), 25.5, 25.5)
            # сам стик (смещается при наклоне)
            kx, ky = cx + tilt[0] * 7.0, cy - tilt[1] * 7.0
            if self._is_pressed(name):
                p.setPen(QPen(QColor("#b9a8ff"), 2.0))
                p.setBrush(QColor("#4c3aa0"))
            else:
                p.setPen(QPen(QColor("#59637a" if self.hovered != name or not self.interactive else "#8f9bb5"), 1.4))
                p.setBrush(QColor("#262b36"))
            p.drawEllipse(QPointF(kx, ky), 19.5, 19.5)
            # фактура грибка
            p.setPen(QPen(QColor("#404a5e"), 1.2))
            p.setBrush(QColor("#1b1f28"))
            p.drawEllipse(QPointF(kx, ky), 13.0, 13.0)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#2e3545"))
            p.drawEllipse(QPointF(kx - 3.5, ky - 4.0), 4.2, 3.0)
            if self._is_selected(name):
                p.setPen(QPen(QColor("#b9a8ff"), 2.2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(QPointF(cx, cy), STICK_WELL_R - 2.5, STICK_WELL_R - 2.5)

    def _paint_face(self, p: QPainter) -> None:
        for name, (cx, cy, r) in CIRCLES.items():
            if name in ("L3", "R3"):
                continue
            hover = self.hovered == name and self.interactive
            if self._is_pressed(name):
                p.setPen(QPen(QColor("#d6ccff"), 1.6))
                p.setBrush(QColor("#7c5cff"))
            else:
                p.setPen(QPen(QColor("#4b5468" if not hover else "#7a86a0"), 1.3))
                p.setBrush(QColor("#1b1f28"))
            p.drawEllipse(QPointF(cx, cy), r, r)
            if self._is_selected(name):
                p.setPen(QPen(QColor("#b9a8ff"), 2.2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(QPointF(cx, cy), r + 2.5, r + 2.5)
        # подписи
        for name, (cx, cy) in FACE.items():
            f = QFont("Segoe UI")
            f.setPixelSize(14)
            f.setBold(True)
            p.setFont(f)
            col = QColor("#ffffff") if self._is_pressed(name) else QColor(FACE_COLORS[name])
            p.setPen(QPen(col))
            p.drawText(QRectF(cx - 14, cy - 10, 28, 20), Qt.AlignCenter, name)
        small = QFont("Segoe UI")
        small.setPixelSize(13)
        small.setBold(True)
        p.setFont(small)
        p.setPen(QPen(QColor("#ffffff" if self._is_pressed("Select") else "#9aa4b8")))
        p.drawText(QRectF(162 - 10, 67 - 10, 20, 20), Qt.AlignCenter, "−")
        p.setPen(QPen(QColor("#ffffff" if self._is_pressed("Start") else "#9aa4b8")))
        p.drawText(QRectF(277 - 10, 67 - 10, 20, 20), Qt.AlignCenter, "+")
        heart = QFont("Segoe UI Symbol")
        heart.setPixelSize(12)
        p.setFont(heart)
        p.setPen(QPen(QColor("#ffffff" if self._is_pressed("Home") else "#ff8fb3")))
        p.drawText(QRectF(220 - 12, 67 - 10, 24, 20), Qt.AlignCenter, "♥")
        star = QFont("Segoe UI Symbol")
        star.setPixelSize(10)
        p.setFont(star)
        p.setPen(QPen(QColor("#ffffff" if self._is_pressed("Star") else "#9aa4b8")))
        p.drawText(QRectF(250 - 10, 99 - 9, 20, 18), Qt.AlignCenter, "★")

    def _paint_paddles(self, p: QPainter) -> None:
        f = QFont("Segoe UI")
        f.setPixelSize(9)
        f.setBold(True)
        p.setFont(f)
        for name, rect in (("P2", PAD_PL), ("P1", PAD_PR)):
            r = rect.adjusted(0, 0, 0, 4)
            if self._is_pressed(name):
                p.setPen(QPen(QColor("#d6ccff"), 1.5))
                p.setBrush(QColor("#7c5cff"))
            else:
                p.setPen(QPen(QColor("#566077" if self.hovered != name or not self.interactive else "#95a2bd"), 1.4))
                p.setBrush(QColor("#1d222c"))
            p.drawRoundedRect(r, 7, 7)
            p.setPen(QPen(QColor("#ffffff" if self._is_pressed(name) else "#b3bdd2")))
            p.drawText(r, Qt.AlignCenter, PRINTED[name])
            if self._is_selected(name):
                p.setPen(QPen(QColor("#b9a8ff"), 2.2))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(r.adjusted(-2.5, -2.5, 2.5, 2.5), 9, 9)


def _rounded_rect_path(rect: QRectF, radius: float) -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    return path
