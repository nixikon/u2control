"""Страница «Подсветка»: три режима — Выключена, Статическая, Динамическая.

* Выключена (тема геймпада 5) — кольца не светятся.
* Статическая (тема 4) — 24 светодиода (по 12 вокруг каждого стика) своим цветом:
  готовые шаблоны с настраиваемыми цветами A/B/C, заливка и точечная правка; можно
  применять шаблон к обоим кольцам, только к левому или только к правому.
* Динамическая — программные эффекты-анимации как на клавиатурах (дыхание, плавный
  перелив, волна, радуга, бегущий огонёк, пульс, мерцание, мигание, перемигивание).
  У левого и правого кольца свои основной и второй цвета, скорость и яркость общие.
  Кадры эффекта пишутся в RAM геймпада (тема 4) без износа флеша, пока программа
  запущена; флеш хранит статические цвета профиля.
"""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QColorDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from ... import lighting
from ... import settings as app_settings
from ..gamepad_widget import GamepadWidget
from ..labels import custom_led_colors, led_preview
from ..theme import YELLOW
from ..widgets import Card, ColorButton, SliderRow, divider, hint
from .base import BasePage

MODES = [
    ("off", "Выключена"),
    ("static", "Статическая"),
    ("dynamic", "Динамическая"),
]
MODE_HINTS = {
    "off": "Кольца вокруг стиков не светятся.",
    "static": "24 светодиода светятся выбранными цветами: готовые шаблоны и своя раскраска каждого светодиода.",
    "dynamic": "Эффекты-анимации как на клавиатурах: у левого и правого кольца свои цвета, скорость и яркость.",
}
MODE_TO_THEME = {"off": 5, "static": 4}


def _mode_icon(mode: str, tpl: dict) -> QIcon:
    """Иконка режима: точки, показывающие, как выглядит подсветка."""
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

    a, b, c = tpl["A"], tpl["B"], tpl["C"]
    if mode == "off":
        for x, y in ((9, 12), (17, 9), (25, 12), (17, 23)):
            dot(x, y, 4.6, "#333a48")
    elif mode == "static":
        dot(8.5, 11, 5.0, a)
        dot(18.5, 8.5, 5.0, b)
        dot(25.5, 16, 5.0, c)
        dot(13, 22, 5.0, lighting.mix(a, b, 0.5))
    else:
        pts = [(8.5, 13), (17, 8), (25.5, 13), (17, 25)]
        for i, (x, y) in enumerate(pts):
            dot(x, y, 5.2, lighting.mix(a, b, i / 3.0))
    p.end()
    pm.setDevicePixelRatio(2.0)
    return QIcon(pm)


def _ring_icon(colors12: list[str], size: int = 26) -> QIcon:
    """Иконка: 12 точек кольца, раскрашенных как светодиоды вокруг стика."""
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.scale(2.0 * size / 26.0, 2.0 * size / 26.0)
    p.setPen(Qt.NoPen)
    for k in range(12):
        a = math.radians(-90 + k * 30)
        p.setBrush(QColor(colors12[k] if k < len(colors12) else "#333a48"))
        p.drawEllipse(QPointF(13 + 9.6 * math.cos(a), 13 + 9.6 * math.sin(a)), 2.7, 2.7)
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
        border = "#ffffff" if self.isChecked() else "rgba(255,255,255,0.16)"
        self.setStyleSheet(
            f"QPushButton {{ background: {self._color}; border: 2px solid {border}; border-radius: 7px; }}"
            f"QPushButton:hover {{ border: 2px solid #b9a8ff; }}")


class LedsPage(BasePage):
    def __init__(self, window):
        self.selected_led = 0
        self._loading = False
        self._pending_theme: int | None = None
        self._pending_since = 0.0
        self.scope = "both"            # куда применять шаблоны/заливку: both | left | right
        self.tpl_colors = dict(lighting.DEFAULT_TEMPLATE_COLORS)
        saved = window.settings.get("led_templates")
        if isinstance(saved, list) and len(saved) == 3 and all(isinstance(x, str) and lighting.HEX_RE.match(x) for x in saved):
            self.tpl_colors = {"A": saved[0], "B": saved[1], "C": saved[2]}
        self.effect_cfg = lighting.normalize_effect(window.settings.get("led_effect"))
        self.effect_enabled = bool(self.effect_cfg.get("enabled"))
        self.mode = "dynamic" if self.effect_enabled else "off"
        self._preview_phase = 0.0
        self._preview_last: float | None = None
        super().__init__(window, "Подсветка",
                         "Три режима: выключена, статическая (цвета и шаблоны для каждого кольца) и динамическая "
                         "(эффекты-анимации с отдельными цветами левого и правого кольца).")
        self._preview_timer = QTimer(self)
        self._preview_timer.setInterval(50)
        self._preview_timer.timeout.connect(self._preview_tick)
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(300)
        self._save_timer.timeout.connect(self._save_effect_now)

    # ------------------------------------------------------------ построение
    def build(self) -> None:
        row = QHBoxLayout()
        row.setSpacing(16)

        # ======================= слева: фото геймпада
        left = Card(margins=(10, 10, 10, 8), spacing=6)
        self.pad = GamepadWidget(interactive=False)
        self.pad.setMinimumHeight(400)
        self.pad.ledClicked.connect(self._led_clicked)
        left.body.addWidget(self.pad, 1)
        self.led_hint = hint("В статическом режиме кликните по светодиоду на кольце, чтобы выбрать его.")
        left.body.addWidget(self.led_hint)
        row.addWidget(left, 5)

        # ======================= справа: режим и настройки
        col = QVBoxLayout()
        col.setSpacing(14)

        mode_card = Card()
        ml = QLabel("РЕЖИМ ПОДСВЕТКИ")
        ml.setObjectName("groupLabel")
        mode_card.body.addWidget(ml)
        mg = QGridLayout()
        mg.setHorizontalSpacing(8)
        mg.setVerticalSpacing(8)
        self.mode_buttons: dict[str, QPushButton] = {}
        for i, (key, title) in enumerate(MODES):
            b = QPushButton(" " + title)
            b.setObjectName("effectTile")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setIconSize(QSize(26, 26))
            b.setMinimumHeight(46)
            b.clicked.connect(lambda _=False, k=key: self._mode_clicked(k))
            self.mode_buttons[key] = b
            mg.addWidget(b, 0, i)
            mg.setColumnStretch(i, 1)
        mode_card.body.addLayout(mg)
        self.mode_hint = hint("")
        mode_card.body.addWidget(self.mode_hint)
        col.addWidget(mode_card)

        # Предупреждение о неактивном профиле — справа, прямо под режимами, чтобы было видно без прокрутки.
        self.active_note = QLabel("")
        self.active_note.setWordWrap(True)
        self.active_note.setStyleSheet(
            f"color: {YELLOW}; background: rgba(251,191,36,0.09); border: 1px solid rgba(251,191,36,0.35);"
            "border-radius: 9px; padding: 8px 10px; font-size: 9pt;")
        self.active_note.hide()
        col.addWidget(self.active_note)
        self.activate_btn = QPushButton("Сделать профиль активным")
        self.activate_btn.setProperty("primary", True)
        self.activate_btn.setCursor(Qt.PointingHandCursor)
        self.activate_btn.clicked.connect(self._activate_edit_profile)
        self.activate_btn.hide()
        col.addWidget(self.activate_btn)

        settings_card = Card(spacing=10)
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_off_page())
        self.stack.addWidget(self._build_static_page())
        self.stack.addWidget(self._build_dynamic_page())
        settings_card.body.addWidget(self.stack)
        col.addWidget(settings_card)
        col.addStretch(1)
        row.addLayout(col, 5)
        self.body.addLayout(row)
        self.body.addStretch(1)

        self._refresh_pattern_icons()
        self._refresh_effect_icons()
        self._refresh_mode_icons()
        self._update_effect_desc()
        self._sync_effect_color_widgets()

    def _build_off_page(self) -> QWidget:
        p = QWidget()
        lay = QVBoxLayout(p)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        t = QLabel("Подсветка выключена")
        t.setObjectName("cardTitle")
        lay.addWidget(t)
        lay.addWidget(hint("Кольца вокруг стиков не светятся. Выберите «Статическая» или «Динамическая» в режиме подсветки — "
                           "сохранённые цвета останутся на месте."))
        lay.addStretch(1)
        return p

    def _build_static_page(self) -> QWidget:
        p = QWidget()
        lay = QVBoxLayout(p)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        sl = QLabel("КУДА ПРИМЕНЯТЬ ШАБЛОНЫ И ЗАЛИВКУ")
        sl.setObjectName("groupLabel")
        lay.addWidget(sl)
        srow = QHBoxLayout()
        srow.setSpacing(6)
        self.scope_buttons: dict[str, QPushButton] = {}
        for key, text, tip in (("both", "Оба кольца", "Шаблон применяется и к левому, и к правому кольцу вокруг стиков."),
                               ("left", "Левое кольцо", "Меняется только кольцо вокруг левого стика; правое остаётся как было."),
                               ("right", "Правое кольцо", "Меняется только кольцо вокруг правого стика; левое остаётся как было.")):
            b = QPushButton(text)
            b.setObjectName("funcChip")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setMinimumHeight(34)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, k=key: self._scope_clicked(k))
            self.scope_buttons[key] = b
            srow.addWidget(b, 1)
        lay.addLayout(srow)

        gl = QLabel("ПРЕСЕТЫ (ЦВЕТА A / B / C)")
        gl.setObjectName("groupLabel")
        lay.addWidget(gl)
        trow = QHBoxLayout()
        trow.setSpacing(6)
        self.tpl_btns: dict[str, ColorButton] = {}
        for key, caption in (("A", "Цвет A"), ("B", "Цвет B"), ("C", "Цвет C")):
            box = QVBoxLayout()
            box.setSpacing(3)
            lab = QLabel(caption)
            lab.setObjectName("hint")
            lab.setAlignment(Qt.AlignCenter)
            btn = ColorButton(self.tpl_colors[key])
            btn.setMinimumWidth(96)
            btn.colorChanged.connect(lambda c, k=key: self._tpl_color_changed(k, c))
            self.tpl_btns[key] = btn
            box.addWidget(lab)
            box.addWidget(btn)
            trow.addLayout(box)
        trow.addStretch(1)
        lay.addLayout(trow)
        pg = QGridLayout()
        pg.setHorizontalSpacing(6)
        pg.setVerticalSpacing(6)
        self.pattern_btns: dict[str, QPushButton] = {}
        for i, (key, title, needs, desc) in enumerate(lighting.CUSTOM_PATTERNS):
            b = QPushButton(" " + title)
            b.setObjectName("funcChip")
            b.setCursor(Qt.PointingHandCursor)
            b.setIconSize(QSize(26, 26))
            b.setMinimumHeight(36)
            uses = (" Использует цвета: " + ", ".join(needs) + ".") if needs else ""
            b.setToolTip(desc + uses)
            b.clicked.connect(lambda _=False, k=key: self._apply_pattern(k))
            self.pattern_btns[key] = b
            pg.addWidget(b, i // 2, i % 2)
        for c in range(2):
            pg.setColumnStretch(c, 1)
        lay.addLayout(pg)
        lay.addWidget(hint("Шаблон применяется к выбранным кольцам (оба / только левое / только правое). Цвета A, B и C "
                           "можно менять — иконки шаблонов обновятся."))

        lay.addWidget(divider())
        gl2 = QLabel("СВОИ ЦВЕТА СВЕТОДИОДОВ")
        gl2.setObjectName("groupLabel")
        lay.addWidget(gl2)
        self.led_label = QLabel("Светодиод 1")
        self.led_label.setObjectName("value")
        lay.addWidget(self.led_label)
        self.custom_color = ColorButton()
        row5 = QHBoxLayout()
        row5.addWidget(QLabel("Цвет выбранного светодиода"))
        row5.addStretch(1)
        row5.addWidget(self.custom_color)
        lay.addLayout(row5)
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
            sw_grid.addWidget(sw, i // 8, i % 8)
        lay.addLayout(sw_grid)
        self.fill_btn = QPushButton("Залить выбранным цветом: оба кольца")
        self.fill_btn.clicked.connect(self._fill_scope)
        lay.addWidget(self.fill_btn, 0)
        lay.addWidget(hint("Номера 1–12 — левое кольцо (по часовой стрелке от верха), 13–24 — правое кольцо. "
                           "Кнопка выше заливает одним цветом выбранное кольцо или оба сразу."))
        self.custom_color.colorChanged.connect(self._set_custom_color)
        lay.addStretch(1)
        return p

    def _build_dynamic_page(self) -> QWidget:
        p = QWidget()
        lay = QVBoxLayout(p)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        self.hardware_note = QLabel("")
        self.hardware_note.setWordWrap(True)
        self.hardware_note.setStyleSheet(
            f"color: {YELLOW}; background: rgba(251,191,36,0.09); border: 1px solid rgba(251,191,36,0.35);"
            "border-radius: 9px; padding: 8px 10px; font-size: 9pt;")
        self.hardware_note.hide()
        lay.addWidget(self.hardware_note)

        gl = QLabel("ЭФФЕКТ АНИМАЦИИ")
        gl.setObjectName("groupLabel")
        lay.addWidget(gl)
        eg = QGridLayout()
        eg.setHorizontalSpacing(6)
        eg.setVerticalSpacing(6)
        self.effect_btns: dict[str, QPushButton] = {}
        for i, (key, title, desc) in enumerate(lighting.EFFECTS):
            b = QPushButton(" " + title)
            b.setObjectName("funcChip")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setIconSize(QSize(24, 24))
            b.setMinimumHeight(36)
            b.setToolTip(desc)
            b.clicked.connect(lambda _=False, k=key: self._effect_selected(k))
            self.effect_btns[key] = b
            eg.addWidget(b, i // 3, i % 3)
        for c in range(3):
            eg.setColumnStretch(c, 1)
        lay.addLayout(eg)
        self.effect_desc = hint("")
        lay.addWidget(self.effect_desc)

        lay.addWidget(divider())
        # --- цвета колец: для «Дыхания», «Волны», «Пульса» и «Мерцания»
        self.ring_colors_widget = QWidget()
        rc = QVBoxLayout(self.ring_colors_widget)
        rc.setContentsMargins(0, 0, 0, 0)
        rc.setSpacing(8)
        gc = QLabel("ЦВЕТА КОЛЕЦ — ДЛЯ КАЖДОГО СТИКА СВОИ")
        gc.setObjectName("groupLabel")
        rc.addWidget(gc)
        cg = QGridLayout()
        cg.setHorizontalSpacing(14)
        cg.setVerticalSpacing(6)
        for col, title in ((0, "ЛЕВОЕ КОЛЬЦО"), (1, "ПРАВОЕ КОЛЬЦО")):
            h = QLabel(title)
            h.setObjectName("groupLabel")
            cg.addWidget(h, 0, col)
        self.color_btns: dict[str, ColorButton] = {}
        for r, (suffix, label) in enumerate((("main", "Основной цвет"), ("alt", "Второй цвет")), start=1):
            for c, side in enumerate(("left", "right")):
                key = f"{side}_{suffix}"
                box = QHBoxLayout()
                box.setSpacing(8)
                lab = QLabel(label)
                lab.setObjectName("hint")
                btn = ColorButton(self.effect_cfg[key])
                btn.setMinimumWidth(104)
                btn.setToolTip(f"{'Левое' if side == 'left' else 'Правое'} кольцо: {'основной' if suffix == 'main' else 'второй'} цвет эффекта")
                btn.colorChanged.connect(lambda col, k=key: self._effect_color_changed(k, col))
                self.color_btns[key] = btn
                box.addWidget(lab)
                box.addStretch(1)
                box.addWidget(btn)
                cg.addLayout(box, r, c)
        rc.addLayout(cg)
        rc.addWidget(hint("У левого и правого кольца свои основной и второй цвета. Второй цвет — второй цвет перехода или "
                          "фона; чёрный (#000000) даёт затухание в темноту. В «Дыхании» используется основной цвет."))
        lay.addWidget(self.ring_colors_widget)

        # --- цвета радуги: для эффекта «Радуга»
        self.rainbow_colors_widget = QWidget()
        rw = QVBoxLayout(self.rainbow_colors_widget)
        rw.setContentsMargins(0, 0, 0, 0)
        rw.setSpacing(8)
        gr = QLabel("ЦВЕТА РАДУГИ")
        gr.setObjectName("groupLabel")
        rw.addWidget(gr)
        rg = QGridLayout()
        rg.setHorizontalSpacing(6)
        rg.setVerticalSpacing(4)
        self.rainbow_btns: list[ColorButton] = []
        for i in range(len(lighting.DEFAULT_RAINBOW_COLORS)):
            box = QVBoxLayout()
            box.setSpacing(3)
            lab = QLabel(f"Цвет {i + 1}")
            lab.setObjectName("hint")
            lab.setAlignment(Qt.AlignCenter)
            btn = ColorButton(self.effect_cfg["rainbow_colors"][i])
            btn.setMinimumWidth(76)
            btn.setToolTip(f"Цвет радуги №{i + 1}")
            btn.colorChanged.connect(lambda col, idx=i: self._rainbow_color_changed(idx, col))
            self.rainbow_btns.append(btn)
            box.addWidget(lab)
            box.addWidget(btn)
            rg.addLayout(box, 0, i)
        for i in range(len(lighting.DEFAULT_RAINBOW_COLORS)):
            rg.setColumnStretch(i, 1)
        rw.addLayout(rg)
        rw.addWidget(hint("Радуга плавно переходит между этими цветами по кольцу и вращается — цвета можно менять, "
                          "она обновится сразу. Правое кольцо идёт со сдвигом на пол-палитры."))
        lay.addWidget(self.rainbow_colors_widget)

        lay.addWidget(divider())
        gs = QLabel("СКОРОСТЬ И ЯРКОСТЬ")
        gs.setObjectName("groupLabel")
        lay.addWidget(gs)
        self.effect_speed = SliderRow("Скорость (1–15)", 1, 15)
        self.effect_speed.setValue(self.effect_cfg["speed"])
        self.effect_speed.valueChanged.connect(self._effect_speed_changed)
        lay.addWidget(self.effect_speed)
        self.effect_brightness = SliderRow("Яркость (%)", 5, 100, step=5)
        self.effect_brightness.setValue(self.effect_cfg["brightness"])
        self.effect_brightness.valueChanged.connect(self._effect_brightness_changed)
        lay.addWidget(self.effect_brightness)
        lay.addWidget(hint("Эффект воспроизводится программой, пока она запущена (можно свернуть в трей): кадры пишутся "
                           "в память геймпада без износа флеша. При выходе подсветка вернётся к статическим цветам профиля. "
                           "Для эффекта нужен активный профиль — он включится автоматически."))
        lay.addStretch(1)
        return p

    # ------------------------------------------------------------ режимы
    def _mode_clicked(self, key: str) -> None:
        if self._loading or not self.connected:
            return
        if key == "dynamic":
            if self.effect_enabled and self.mode == "dynamic":
                self._send_effect(activate=True)
            else:
                self._enable_dynamic(activate=True)
            return
        self._disable_effect()
        self.mode = key
        self._sync_mode_buttons()
        target = MODE_TO_THEME[key]
        if self.window.theme_value != target:
            self._pending_theme = target
            self._pending_since = time.monotonic()
            self.window.req.setTheme.emit(target)
        if key == "static":
            self._auto_activate()
        self.refresh()

    def _sync_mode_buttons(self) -> None:
        was = self._loading
        self._loading = True
        try:
            for key, btn in self.mode_buttons.items():
                btn.setChecked(key == self.mode)
        finally:
            self._loading = was

    def _ensure_theme(self, target: int) -> None:
        if self.connected and self.window.theme_value != target:
            self._pending_theme = target
            self._pending_since = time.monotonic()
            self.window.req.setTheme.emit(target)

    def _auto_activate(self) -> None:
        """Если на геймпаде нет активного пользовательского профиля (стандартный режим),
        автоматически активируем редактируемый профиль — иначе подсветка не применится."""
        if self.doc is None or not self.connected:
            return
        cur = self.doc.get("cur_slot", 3)
        cur_ok = cur in (0, 1, 2) and self.doc["slots"][cur]["flag"] == "enabled"
        if not cur_ok:
            self.window.req.setActiveSlot.emit(self.window.edit_slot)

    def _activate_edit_profile(self) -> None:
        if self.connected and self.doc is not None:
            self.window.req.setActiveSlot.emit(self.window.edit_slot)

    # ------------------------------------------------------------ динамика: эффекты
    def _save_effect_now(self) -> None:
        self._save_timer.stop()
        self.effect_cfg = lighting.normalize_effect(self.effect_cfg)
        self.effect_cfg["enabled"] = bool(self.effect_enabled)
        self.window.settings["led_effect"] = dict(self.effect_cfg)
        app_settings.save_settings(self.window.settings)

    def _schedule_save_effect(self) -> None:
        self._save_timer.start()

    def _send_effect(self, activate: bool = False) -> None:
        cfg = lighting.normalize_effect(self.effect_cfg)
        cfg["enabled"] = bool(self.effect_enabled)
        cfg["slot"] = self.window.edit_slot
        payload = dict(cfg)
        payload["activate"] = bool(activate)
        self.window.req.setEffect.emit(payload)

    def _reset_preview_phase(self) -> None:
        self._preview_phase = 0.0
        self._preview_last = None

    def _enable_dynamic(self, activate: bool = True) -> None:
        self.mode = "dynamic"
        self.effect_enabled = True
        self._sync_mode_buttons()
        self._reset_preview_phase()
        self._save_effect_now()
        self._send_effect(activate=activate)
        self.refresh()

    def _disable_effect(self) -> None:
        self.effect_enabled = False
        self._preview_timer.stop()
        self._reset_preview_phase()
        self._save_effect_now()
        self._send_effect(activate=False)

    def on_effect_active(self, on: bool) -> None:
        """Воркер сообщил, что эффект включён или выключен (в т.ч. автоотключение при восстановлении бэкапа)."""
        on = bool(on)
        self.effect_enabled = on
        self.effect_cfg["enabled"] = on
        if on:
            self.mode = "dynamic"
        else:
            self._preview_timer.stop()
            self._reset_preview_phase()
        self._sync_mode_buttons()
        if self.doc is not None:
            self.refresh()

    def _effect_selected(self, key: str) -> None:
        if self._loading or key not in lighting.EFFECT_KEYS:
            return
        self.effect_cfg = lighting.normalize_effect({**self.effect_cfg, "effect": key})
        self._refresh_effect_icons()
        self._update_effect_desc()
        self._reset_preview_phase()
        if not self.effect_enabled:
            self._enable_dynamic(activate=True)
            return
        self._save_effect_now()
        self._send_effect(activate=False)
        self.refresh()

    def _effect_color_changed(self, key: str, color: str) -> None:
        if self._loading or key not in ("left_main", "left_alt", "right_main", "right_alt"):
            return
        self.effect_cfg = lighting.normalize_effect({**self.effect_cfg, key: color})
        self._refresh_effect_icons()
        self._save_effect_now()
        if self.effect_enabled:
            self._send_effect(activate=False)
            self.refresh()

    def _rainbow_color_changed(self, idx: int, color: str) -> None:
        if self._loading:
            return
        colors = list(self.effect_cfg.get("rainbow_colors") or lighting.DEFAULT_RAINBOW_COLORS)
        if not 0 <= idx < len(colors):
            return
        colors[idx] = color
        self.effect_cfg = lighting.normalize_effect({**self.effect_cfg, "rainbow_colors": colors})
        self._refresh_effect_icons()
        self._save_effect_now()
        if self.effect_enabled:
            self._send_effect(activate=False)
        self.refresh()

    def _sync_effect_color_widgets(self) -> None:
        """Показать цвета колец или палитру радуги в зависимости от выбранного эффекта."""
        is_rainbow = self.effect_cfg.get("effect") == "rainbow"
        self.ring_colors_widget.setVisible(not is_rainbow)
        self.rainbow_colors_widget.setVisible(is_rainbow)

    def _effect_speed_changed(self, value) -> None:
        if self._loading:
            return
        self.effect_cfg = lighting.normalize_effect({**self.effect_cfg, "speed": int(value)})
        self._schedule_save_effect()
        if self.effect_enabled:
            self._send_effect(activate=False)

    def _effect_brightness_changed(self, value) -> None:
        if self._loading:
            return
        self.effect_cfg = lighting.normalize_effect({**self.effect_cfg, "brightness": int(value)})
        self._schedule_save_effect()
        if self.effect_enabled:
            self._send_effect(activate=False)

    def _update_effect_desc(self) -> None:
        title = lighting.EFFECT_TITLES.get(self.effect_cfg["effect"], "")
        desc = ""
        for key, t, d in lighting.EFFECTS:
            if key == self.effect_cfg["effect"]:
                desc = d
                break
        self.effect_desc.setText(f"<b>{title}.</b> {desc}" if desc else "")

    def _refresh_effect_icons(self) -> None:
        probe = dict(self.effect_cfg)
        probe["brightness"] = 100
        for key, title, _desc in lighting.EFFECTS:
            try:
                cols = lighting.render_effect(key, 0.31, probe)
            except (KeyError, ValueError):
                cols = ["#222630"] * 24
            self.effect_btns[key].setIcon(_ring_icon(cols[:12], 24))

    def _sync_preview_timer(self) -> None:
        show = (self.effect_enabled and self.mode == "dynamic" and self.connected
                and self.doc is not None and self.isVisible())
        if show:
            if not self._preview_timer.isActive():
                self._preview_last = None
                self._preview_timer.start()
        else:
            self._preview_timer.stop()

    def _preview_tick(self) -> None:
        if not self.effect_enabled or self.mode != "dynamic" or self.doc is None or not self.isVisible():
            self._preview_timer.stop()
            return
        now = time.monotonic()
        if self._preview_last is not None:
            dt = max(0.0, min(0.25, now - self._preview_last))
            self._preview_phase = (self._preview_phase + dt * lighting.effect_rate(self.effect_cfg["speed"])) % 1.0
        self._preview_last = now
        try:
            colors = lighting.render_effect(self.effect_cfg["effect"], self._preview_phase, self.effect_cfg)
        except (KeyError, ValueError):
            return
        self.pad.set_led_colors(colors)
        self.pad.lilac = (self.window.status_data.get("edition") == 3)
        self.pad.update()

    # ------------------------------------------------------------ статика: кольца
    def _scope_clicked(self, key: str) -> None:
        if self._loading:
            return
        self.scope = key if key in ("both", "left", "right") else "both"
        self._sync_scope_buttons()

    def _sync_scope_buttons(self) -> None:
        was = self._loading
        self._loading = True
        try:
            for key, btn in self.scope_buttons.items():
                btn.setChecked(key == self.scope)
            self._update_fill_btn()
        finally:
            self._loading = was

    def _update_fill_btn(self) -> None:
        names = {"both": "оба кольца", "left": "левое кольцо", "right": "правое кольцо"}
        self.fill_btn.setText(f"Залить выбранным цветом: {names.get(self.scope, 'оба кольца')}")

    # ------------------------------------------------------------ статика
    def _tpl_color_changed(self, key: str, color: str) -> None:
        self.tpl_colors[key] = color
        self.window.settings["led_templates"] = [self.tpl_colors["A"], self.tpl_colors["B"], self.tpl_colors["C"]]
        app_settings.save_settings(self.window.settings)
        self._refresh_pattern_icons()
        self._refresh_mode_icons()

    def _refresh_pattern_icons(self) -> None:
        for key, _title, _needs, _desc in lighting.CUSTOM_PATTERNS:
            try:
                cols = lighting.custom_pattern(key, self.tpl_colors["A"], self.tpl_colors["B"], self.tpl_colors["C"])
            except (KeyError, ValueError):
                cols = ["#222630"] * 24
            self.pattern_btns[key].setIcon(_ring_icon(cols[:12]))

    def _refresh_mode_icons(self) -> None:
        for key, btn in self.mode_buttons.items():
            btn.setIcon(_mode_icon(key, self.tpl_colors))

    def _apply_pattern(self, key: str) -> None:
        if self._loading or self.doc is None:
            return
        try:
            cols = lighting.custom_pattern(key, self.tpl_colors["A"], self.tpl_colors["B"], self.tpl_colors["C"])
        except (KeyError, ValueError):
            return
        self.mode = "static"
        existing = custom_led_colors(self.display_slot()[0])
        new_colors = lighting.apply_scope_colors(cols, existing, self.scope)
        self.edit_section("led_single", lambda s: s["led_single"].__setitem__("colors", new_colors))
        self._ensure_theme(4)
        self._auto_activate()

    def _set_custom_color(self, color: str) -> None:
        if self._loading or self.doc is None:
            return
        idx = self.selected_led
        self.mode = "static"
        self.edit_section("led_single", lambda s: s["led_single"]["colors"].__setitem__(idx, color))
        self._ensure_theme(4)
        self._auto_activate()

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

    def _fill_scope(self) -> None:
        """Залить выбранным цветом кольца согласно области: оба кольца / левое / правое."""
        if self._loading or self.doc is None:
            return
        s, _ = self.display_slot()
        existing = custom_led_colors(s)
        titles = {"both": "Цвет для обоих колец", "left": "Цвет для левого кольца", "right": "Цвет для правого кольца"}
        c = QColorDialog.getColor(QColor(existing[self.selected_led]), self, titles.get(self.scope, "Цвет подсветки"))
        if not c.isValid():
            return
        name = c.name()
        new_colors = lighting.fill_scope_colors(name, existing, self.scope)
        self.mode = "static"
        self.edit_section("led_single", lambda s: s["led_single"].__setitem__("colors", new_colors))
        self._ensure_theme(4)
        self._auto_activate()

    def _update_selected_led(self) -> None:
        idx = self.selected_led
        ring = "левое кольцо" if idx < 12 else "правое кольцо"
        self.led_label.setText(f"Светодиод {idx + 1} ({ring})")
        if self.doc is None:
            return
        s, _ = self.display_slot()
        colors = custom_led_colors(s)
        old_loading = self._loading
        self._loading = True
        try:
            self.custom_color.setColor(colors[idx])
        finally:
            self._loading = old_loading

    # ------------------------------------------------------------ обновление
    def _slot_name(self, n: int) -> str:
        s = self.doc["slots"][n]
        return f"{n + 1} · {s['name'] or ('Профиль ' + str(n + 1))}"

    def _update_active_note(self) -> None:
        if self.doc is None:
            self.active_note.hide()
            self.activate_btn.hide()
            return
        cur = self.doc.get("cur_slot", 3)
        cur_ok = cur in (0, 1, 2) and self.doc["slots"][cur]["flag"] == "enabled"
        n = self.window.edit_slot
        edit_ok = self.doc["slots"][n]["flag"] == "enabled"
        if cur_ok and (cur == n or (self.mode == "dynamic" and self.effect_enabled)):
            # эффект-анимация пишет кадры в активный профиль, поэтому при активном пользовательском профиле
            # предупреждать не о чем; для статики важнее, что редактируется именно активный профиль
            self.active_note.hide()
            self.activate_btn.hide()
            return
        if not edit_ok:
            self.active_note.setText(
                f"Профиль {n + 1} ещё не создан. Измените любую настройку подсветки — профиль создастся и станет "
                "активным автоматически, цвета сразу заработают.")
            self.active_note.show()
            self.activate_btn.hide()
            return
        if cur_ok:
            text = (f"Сейчас активен профиль {self._slot_name(cur)}, а подсветка настраивается для профиля "
                    f"{self._slot_name(n)}. Изменения сохраняются в профиль {n + 1}, но геймпад показывает цвета "
                    f"активного профиля — сделайте профиль {n + 1} активным, чтобы увидеть их.")
        else:
            text = (f"На геймпаде сейчас стандартный профиль (без пользовательских настроек), поэтому подсветка из профиля "
                    f"{n + 1} не применяется. Нажмите кнопку ниже или просто измените подсветку — профиль включится сам.")
        self.active_note.setText(text)
        self.active_note.show()
        self.activate_btn.setText(f"Сделать профиль {n + 1} активным")
        self.activate_btn.show()

    def refresh(self) -> None:
        if self.doc is None:
            self._sync_preview_timer()
            return
        wt = self.window.theme_value
        if self._pending_theme is not None:
            if wt == self._pending_theme or (time.monotonic() - self._pending_since) > 3.0:
                self._pending_theme = None
        theme = self._pending_theme if self._pending_theme is not None else wt
        if self.effect_enabled:
            self.mode = "dynamic"
        elif self._pending_theme is None:
            if theme == 5:
                self.mode = "off"
            elif theme == 4:
                self.mode = "static"
            elif theme in (2, 3):
                self.mode = "dynamic"        # встроенный аппаратный эффект геймпада
        if self.mode not in ("off", "static", "dynamic"):
            self.mode = "off"

        s, _ = self.display_slot()
        colors = custom_led_colors(s)
        self.effect_cfg = lighting.normalize_effect(self.effect_cfg)
        legacy = self.mode == "dynamic" and not self.effect_enabled and theme in (2, 3)

        self._loading = True
        try:
            for key, btn in self.mode_buttons.items():
                btn.setChecked(key == self.mode)
                btn.setIcon(_mode_icon(key, self.tpl_colors))
            self.mode_hint.setText(MODE_HINTS.get(self.mode, ""))
            self.stack.setCurrentIndex({"off": 0, "static": 1, "dynamic": 2}[self.mode])
            for key, btn in self.scope_buttons.items():
                btn.setChecked(key == self.scope)
            self._update_fill_btn()
            # статика
            self.selected_led = max(0, min(23, self.selected_led))
            for i, sw in enumerate(self.swatches):
                sw.set_color(colors[i])
                sw.setToolTip(f"Светодиод {i + 1} ({'левое' if i < 12 else 'правое'} кольцо): {colors[i]}")
            self.swatches[self.selected_led].setChecked(True)
            self.custom_color.setColor(colors[self.selected_led])
            # динамика: эффект и цвета колец
            active_effect = self.effect_cfg["effect"] if (self.effect_enabled or legacy) else ""
            for key, btn in self.effect_btns.items():
                btn.setChecked(key == active_effect)
            self._update_effect_desc()
            for key, btn in self.color_btns.items():
                btn.setColor(self.effect_cfg[key])
            for i, btn in enumerate(self.rainbow_btns):
                btn.setColor(self.effect_cfg["rainbow_colors"][i])
            self._sync_effect_color_widgets()
            self.effect_speed.setValue(int(self.effect_cfg["speed"]))
            self.effect_brightness.setValue(int(self.effect_cfg["brightness"]))
            if legacy:
                self.hardware_note.setText(
                    f"Сейчас на геймпаде включён встроенный эффект (тема {theme}). Нажмите на эффект выше — U2 Control "
                    "включит свою анимацию с отдельными цветами левого и правого кольца.")
                self.hardware_note.show()
            else:
                self.hardware_note.hide()
            # предпросмотр на фото
            if self.mode == "static":
                preview = colors
            elif self.mode == "dynamic" and self.effect_enabled:
                preview = lighting.render_effect(self.effect_cfg["effect"], self._preview_phase, self.effect_cfg)
            elif self.mode == "dynamic" and legacy:
                preview = led_preview(s, theme)
            else:
                preview = None
            self.pad.select_leds = (self.mode == "static")
            self.pad.selected_led = self.selected_led if self.mode == "static" else None
            self.pad.set_led_colors(preview)
            self.pad.lilac = (self.window.status_data.get("edition") == 3)
            self._update_active_note()
        finally:
            self._loading = False
        self._update_selected_led()
        self._sync_preview_timer()

    def on_show(self) -> None:
        self._refresh_pattern_icons()
        self._refresh_effect_icons()
        self._refresh_mode_icons()
        self.refresh()
        self._sync_preview_timer()

    def on_hide(self) -> None:
        self._preview_timer.stop()
        if self._save_timer.isActive():
            self._save_effect_now()
