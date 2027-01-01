"""Страница «Подсветка»: тема, цвета динамической/колеса и 24 отдельного цвета."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QColorDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from ..gamepad_widget import GamepadWidget
from ..labels import THEME_DESCRIPTIONS, THEME_LABELS, custom_led_colors, led_preview
from ..theme import ACCENT, MUTED
from ..widgets import Card, ColorButton, SliderRow, divider, hint
from .base import BasePage

THEME_CHOICES = [
    (2, "Динамическая\nПлавный перелив двух цветов"),
    (3, "Колесо\nЦвета сменяются по кругу"),
    (4, "Пользовательская\nСвой цвет для каждого из 24 LED"),
    (5, "Выключена\nКольца не светятся"),
]


def _effect_icon(theme: int, slot: dict) -> QIcon:
    """Маленькая иконка эффекта: цветные точки, показывающие палитру темы."""
    import math
    size = 34
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.scale(2.0, 2.0)
    p.setPen(Qt.NoPen)

    def dot(x, y, r, color):
        p.setBrush(QColor(color))
        p.drawEllipse(QPointF(x, y), r, r)

    def mix(c1, c2, t):
        a, b = QColor(c1), QColor(c2)
        return QColor(int(a.red() + (b.red() - a.red()) * t), int(a.green() + (b.green() - a.green()) * t),
                      int(a.blue() + (b.blue() - a.blue()) * t)).name()

    colors = custom_led_colors(slot)
    if theme == 2:
        c1, c2 = slot["led_dynamic"]["color"], slot["led_dynamic"]["bg_color"]
        pts = [(9, 13), (17, 9), (25, 13), (17, 23)]
        for i, (x, y) in enumerate(pts):
            dot(x, y, 5.2, mix(c1, c2, i / 3.0))
    elif theme == 3:
        c1, c2 = slot["led_hotwheel"]["color"], slot["led_hotwheel"]["bg_color"]
        for i in range(6):
            a = math.radians(i * 60 - 90)
            dot(17 + 9 * math.cos(a), 17 + 9 * math.sin(a), 4.2, mix(c1, c2, i / 5.0))
    elif theme == 4:
        pts = [(8, 10), (17, 7), (26, 10), (8, 21), (17, 24), (26, 21)]
        for i, (x, y) in enumerate(pts):
            dot(x, y, 4.0, colors[(i * 4) % 24])
    else:
        for x, y in ((9, 12), (17, 9), (25, 12), (17, 23)):
            dot(x, y, 4.6, "#333a48")
    p.end()
    pm.setDevicePixelRatio(2.0)
    return QIcon(pm)


class SwatchButton(QPushButton):
    """Маленький образец цвета светодиода."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(38, 28)
        self.setCursor(Qt.PointingHandCursor)
        self._color = "#000000"

    def set_color(self, color: str) -> None:
        c = QColor(color)
        self._color = c.name() if c.isValid() else "#000000"
        lum = 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
        border = "#ffffff" if self.isChecked() else "rgba(255,255,255,0.16)"
        if self.isChecked():
            border = "#ffffff"
        self.setStyleSheet(
            f"QPushButton {{ background: {self._color}; border: 2px solid {border}; border-radius: 7px; }}"
            f"QPushButton:hover {{ border: 2px solid #b9a8ff; }}")


class LedsPage(BasePage):
    def __init__(self, window):
        super().__init__(window, "Подсветка",
                         "Тема подсветки — общая для геймпада, цвета хранятся в выбранном профиле (переключается в шапке).")
        self.selected_led = 0
        self._loading = False

    def build(self) -> None:
        row = QHBoxLayout()
        row.setSpacing(16)
        left = Card(margins=(10, 10, 10, 8), spacing=4)
        self.pad = GamepadWidget(interactive=False)
        self.pad.setMinimumHeight(400)
        self.pad.ledClicked.connect(self._led_clicked)
        left.body.addWidget(self.pad, 1)
        self.led_hint = hint("Светодиоды по 12 вокруг каждого стика. Кликните по светодиоду, чтобы выбрать его в пользовательской теме.")
        left.body.addWidget(self.led_hint)
        row.addWidget(left, 5)

        col = QVBoxLayout()
        col.setSpacing(14)
        theme_card = Card()
        el = QLabel("ЭФФЕКТ ПОДСВЕТКИ")
        el.setObjectName("groupLabel")
        theme_card.body.addWidget(el)
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        self.theme_group = QButtonGroup(self)
        self.theme_group.setExclusive(True)
        self.theme_buttons: dict[int, QPushButton] = {}
        for i, (value, label) in enumerate(THEME_CHOICES):
            btn = QPushButton(" " + label)
            btn.setObjectName("effectTile")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setIconSize(QSize(32, 32))
            btn.setMinimumHeight(62)
            btn.setToolTip(THEME_DESCRIPTIONS.get(value, ""))
            self.theme_group.addButton(btn, value)
            self.theme_buttons[value] = btn
            grid.addWidget(btn, i // 2, i % 2)
        self.theme_group.idClicked.connect(self._theme_clicked)
        theme_card.body.addLayout(grid)
        col.addWidget(theme_card)

        colors_card = Card()
        colors_card.add_title("Цвета")
        self.stack = QStackedWidget()
        # --- страница 0: динамическая
        p_dyn = QWidget()
        l_dyn = QVBoxLayout(p_dyn)
        l_dyn.setContentsMargins(0, 0, 0, 0)
        l_dyn.setSpacing(10)
        self.dyn_color = ColorButton()
        self.dyn_bg = ColorButton()
        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Основной цвет"))
        row1.addStretch(1)
        row1.addWidget(self.dyn_color)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Фоновый цвет"))
        row2.addStretch(1)
        row2.addWidget(self.dyn_bg)
        l_dyn.addLayout(row1)
        l_dyn.addLayout(row2)
        l_dyn.addWidget(hint("Изменение цвета автоматически включает динамическую тему на геймпаде."))
        l_dyn.addStretch(1)
        # --- страница 1: колесо
        p_hot = QWidget()
        l_hot = QVBoxLayout(p_hot)
        l_hot.setContentsMargins(0, 0, 0, 0)
        l_hot.setSpacing(10)
        self.hot_color = ColorButton()
        self.hot_bg = ColorButton()
        row3 = QHBoxLayout()
        row3.addWidget(QLabel("Основной цвет"))
        row3.addStretch(1)
        row3.addWidget(self.hot_color)
        row4 = QHBoxLayout()
        row4.addWidget(QLabel("Фоновый цвет"))
        row4.addStretch(1)
        row4.addWidget(self.hot_bg)
        l_hot.addLayout(row3)
        l_hot.addLayout(row4)
        self.hot_speed = SliderRow("Скорость (1–15)", 1, 15)
        l_hot.addWidget(self.hot_speed)
        l_hot.addWidget(hint("Изменение цвета или скорости автоматически включает тему «Колесо»."))
        l_hot.addStretch(1)
        # --- страница 2: пользовательская
        p_custom = QWidget()
        l_custom = QVBoxLayout(p_custom)
        l_custom.setContentsMargins(0, 0, 0, 0)
        l_custom.setSpacing(10)
        self.led_label = QLabel("Светодиод 1")
        self.led_label.setObjectName("value")
        l_custom.addWidget(self.led_label)
        self.custom_color = ColorButton()
        row5 = QHBoxLayout()
        row5.addWidget(QLabel("Цвет выбранного светодиода"))
        row5.addStretch(1)
        row5.addWidget(self.custom_color)
        l_custom.addLayout(row5)
        self.swatch_group = QButtonGroup(self)
        self.swatch_group.setExclusive(True)
        sw_grid = QGridLayout()
        sw_grid.setHorizontalSpacing(6)
        sw_grid.setVerticalSpacing(6)
        self.swatches: list[SwatchButton] = []
        for i in range(24):
            sw = SwatchButton()
            sw.clicked.connect(lambda _=False, idx=i: self._select_led(idx, from_swatch=True))
            self.swatch_group.addButton(sw, i)
            self.swatches.append(sw)
            sw_grid.addWidget(sw, i // 6, i % 6)
        l_custom.addLayout(sw_grid)
        self.apply_all_btn = QPushButton("Задать один цвет всем 24…")
        self.apply_all_btn.clicked.connect(self._pick_all)
        l_custom.addWidget(self.apply_all_btn, 0)
        l_custom.addWidget(hint("Номера 1–12 — левое кольцо (по часовой стрелке от верха), 13–24 — правое кольцо."))
        l_custom.addStretch(1)
        # --- страница 3: выключено
        p_off = QWidget()
        l_off = QVBoxLayout(p_off)
        l_off.setContentsMargins(0, 0, 0, 0)
        l_off.addWidget(hint("Подсветка выключена. Выберите тему выше — цвета останутся сохранёнными."))
        l_off.addStretch(1)
        for w in (p_dyn, p_hot, p_custom, p_off):
            self.stack.addWidget(w)
        colors_card.body.addWidget(self.stack)
        col.addWidget(colors_card)
        col.addStretch(1)
        row.addLayout(col, 4)
        self.body.addLayout(row)
        self.body.addStretch(1)

        self.dyn_color.colorChanged.connect(lambda c: self._set_color("led_dynamic", "color", c, 2))
        self.dyn_bg.colorChanged.connect(lambda c: self._set_color("led_dynamic", "bg_color", c, 2))
        self.hot_color.colorChanged.connect(lambda c: self._set_color("led_hotwheel", "color", c, 3))
        self.hot_bg.colorChanged.connect(lambda c: self._set_color("led_hotwheel", "bg_color", c, 3))
        self.custom_color.colorChanged.connect(self._set_custom_color)
        self.hot_speed.valueChanged.connect(self._set_speed)

    # ------------------------------------------------------------ действия
    def _theme_clicked(self, value: int) -> None:
        if self._loading or not self.connected:
            return
        self.window.req.setTheme.emit(value)

    def _ensure_theme(self, target: int) -> None:
        if self.connected and self.window.theme_value != target:
            self.window.req.setTheme.emit(target)

    def _set_color(self, section: str, field: str, color: str, theme: int) -> None:
        if self._loading:
            return
        self.edit_section(section, lambda s: s[section].__setitem__(field, color))
        self._ensure_theme(theme)

    def _set_speed(self, value) -> None:
        if self._loading:
            return
        self.edit_section("led_hotwheel", lambda s: s["led_hotwheel"].__setitem__("speed", int(value)))
        self._ensure_theme(3)

    def _set_custom_color(self, color: str) -> None:
        if self._loading:
            return
        idx = self.selected_led
        self.edit_section("led_single", lambda s: s["led_single"]["colors"].__setitem__(idx, color))
        self._ensure_theme(4)

    def _select_led(self, idx: int, from_swatch: bool = False) -> None:
        if self._loading:
            return
        self.selected_led = max(0, min(23, idx))
        self.pad.selected_led = self.selected_led
        self._loading = True
        try:
            self.swatches[self.selected_led].setChecked(True)
        finally:
            self._loading = False
        self._update_selected_led()
        self.pad.update()

    def _led_clicked(self, idx: int) -> None:
        if self._loading:
            return
        self._select_led(idx)

    def _pick_all(self) -> None:
        if self._loading or self.doc is None:
            return
        s, _ = self.display_slot()
        cur = custom_led_colors(s)[self.selected_led]
        c = QColorDialog.getColor(QColor(cur), self, "Цвет для всех 24 светодиодов")
        if not c.isValid():
            return
        name = c.name()
        self.edit_section("led_single", lambda s: s["led_single"]["colors"].__setitem__(slice(0, 24), [name] * 24))
        self._ensure_theme(4)

    def _update_selected_led(self) -> None:
        if self.doc is None:
            return
        s, _ = self.display_slot()
        colors = custom_led_colors(s)
        idx = self.selected_led
        ring = "левое кольцо" if idx < 12 else "правое кольцо"
        self.led_label.setText(f"Светодиод {idx + 1} ({ring})")
        old_loading = self._loading
        self._loading = True
        try:
            self.custom_color.setColor(colors[idx])
        finally:
            self._loading = old_loading

    # ------------------------------------------------------------ обновление
    def refresh(self) -> None:
        if self.doc is None:
            return
        theme = self.window.theme_value
        s, _ = self.display_slot()
        colors = custom_led_colors(s)
        self._loading = True
        try:
            for value, btn in self.theme_buttons.items():
                btn.setChecked(value == theme)
                btn.setIcon(_effect_icon(value, s))
            self.stack.setCurrentIndex({2: 0, 3: 1, 4: 2, 5: 3}.get(theme, 3))
            dyn = s["led_dynamic"]
            self.dyn_color.setColor(dyn["color"])
            self.dyn_bg.setColor(dyn["bg_color"])
            hot = s["led_hotwheel"]
            self.hot_color.setColor(hot["color"])
            self.hot_bg.setColor(hot["bg_color"])
            speed = hot.get("speed")
            self.hot_speed.setValue(int(speed) if isinstance(speed, int) and 1 <= speed <= 15 else 7)
            for i, sw in enumerate(self.swatches):
                sw.set_color(colors[i])
                sw.setToolTip(f"Светодиод {i + 1} ({'левое' if i < 12 else 'правое'} кольцо): {colors[i]}")
            self.selected_led = max(0, min(23, self.selected_led))
            self.swatches[self.selected_led].setChecked(True)
            self.pad.select_leds = (theme == 4)
            self.pad.selected_led = self.selected_led if theme == 4 else None
            self.pad.set_led_colors(colors if theme == 4 else led_preview(s, theme))
            self.pad.lilac = (self.window.status_data.get("edition") == 3)
        finally:
            self._loading = False
        self._update_selected_led()

    def on_show(self) -> None:
        self.pad.selected_led = self.selected_led if self.window.theme_value == 4 else None
