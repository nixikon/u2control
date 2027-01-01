"""Страница «Кнопки»: схема геймпада (вид спереди/сзади) и палитра назначений в стиле драйверов.

Слева — интерактивное изображение геймпада с переключателем сторон; справа — карточка
выбранной кнопки: её текущее назначение и плитки функций, сгруппированные по смыслу
(как панель назначений в Razer Synapse). Ниже — список всех 22 кнопок с их функциями.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout)

from ... import config
from ...live import infer_extra_active
from ..gamepad_widget import GamepadWidget
from ..labels import button_label, func_label
from ..theme import GREEN, MUTED, RED
from ..widgets import Card, Pill, divider, hint
from .base import BasePage

BADGE = {"P1": "PR", "P2": "PL", "P3": "L4", "P4": "R4", "Select": "−", "Start": "+", "Home": "♥", "Star": "★",
         "Up": "↑", "Down": "↓", "Left": "←", "Right": "→"}
EXTRA_PARTS = ("P1", "P2", "P3", "P4")


def badge(part: str) -> str:
    return BADGE.get(part, part)


PALETTE = [
    ("Лицевые кнопки", ["A", "B", "X", "Y"]),
    ("Бамперы и курки", ["LB", "RB", "LT", "RT"]),
    ("Крестовина", ["Up", "Down", "Left", "Right"]),
    ("Служебные кнопки", ["Select", "Start", "Home", "Menu"]),
    ("Нажатия стиков", ["L3", "R3"]),
    ("Наклоны стиков", ["LS_Up", "LS_Down", "LS_Left", "LS_Right", "RS_Up", "RS_Down", "RS_Left", "RS_Right"]),
    ("Дополнительные", ["P1", "P2", "P3", "P4", "P5"]),
    ("Особые", ["Screenshot", "TurboSingle", "TurboAuto"]),
]
PALETTE_TEXT = {
    "Up": "↑ Вверх", "Down": "↓ Вниз", "Left": "← Влево", "Right": "→ Вправо",
    "LS_Up": "LS ↑", "LS_Down": "LS ↓", "LS_Left": "LS ←", "LS_Right": "LS →",
    "RS_Up": "RS ↑", "RS_Down": "RS ↓", "RS_Left": "RS ←", "RS_Right": "RS →",
    "P1": "PR (P1)", "P2": "PL (P2)", "P3": "L4 (P3)", "P4": "R4 (P4)", "P5": "P5",
    "Menu": "Menu", "Home": "Home", "Select": "Select", "Start": "Start",
    "Screenshot": "Скриншот", "TurboSingle": "Турбо", "TurboAuto": "Турбо авто",
}
COMBO_ORDER = list(config.COMBO_KEYS.keys())


def palette_text(name: str) -> str:
    return PALETTE_TEXT.get(name, name)


class ButtonsPage(BasePage):
    needs_live = True

    def __init__(self, window):
        self.selected = "A"
        self._loading = False
        self._side_guard = False
        self._optimistic: dict[str, str] = {}
        super().__init__(window, "Кнопки",
                         "Нажмите кнопку на схеме геймпада или выберите её в списке ниже — затем укажите действие. "
                         "Изменения сразу записываются в геймпад.")

    # ------------------------------------------------------------ построение
    def build(self) -> None:
        row = QHBoxLayout()
        row.setSpacing(16)

        # ======================= слева: схема геймпада
        left = Card(spacing=8)
        head = QHBoxLayout()
        head.setSpacing(6)
        title = QLabel("Схема геймпада")
        title.setObjectName("cardTitle")
        head.addWidget(title)
        head.addStretch(1)
        self.view_group = QButtonGroup(self)
        self.view_group.setExclusive(True)
        self.side_buttons: dict[str, QPushButton] = {}
        for side, text in (("front", "Спереди"), ("back", "Сзади")):
            b = QPushButton(text)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            self.view_group.addButton(b)
            b.clicked.connect(lambda _=False, s=side: self._side_clicked(s))
            self.side_buttons[side] = b
            head.addWidget(b)
        left.body.addLayout(head)

        self.pad = GamepadWidget(interactive=True)
        self.pad.setMinimumHeight(430)
        self.pad.partClicked.connect(self._select)
        left.body.addWidget(self.pad, 1)
        self.side_hint = hint("")
        left.body.addWidget(self.side_hint)
        row.addWidget(left, 5)

        # ======================= справа: карточка назначения
        right = Card(spacing=8)
        hd = QHBoxLayout()
        hd.setSpacing(12)
        self.badge_lbl = QLabel("A")
        self.badge_lbl.setObjectName("selBadge")
        self.badge_lbl.setFixedSize(46, 46)
        self.badge_lbl.setAlignment(Qt.AlignCenter)
        hd.addWidget(self.badge_lbl)
        tv = QVBoxLayout()
        tv.setSpacing(1)
        self.sel_name = QLabel("")
        self.sel_name.setObjectName("cardTitle")
        self.sel_name.setWordWrap(True)
        self.cur_lbl = QLabel("")
        self.cur_lbl.setObjectName("hint")
        tv.addWidget(self.sel_name)
        tv.addWidget(self.cur_lbl)
        hd.addLayout(tv, 1)
        self.state_pill = Pill("не нажата", MUTED)
        hd.addWidget(self.state_pill, 0, Qt.AlignTop)
        right.body.addLayout(hd)
        right.body.addWidget(divider())

        gl = QLabel("НАЗНАЧИТЬ ФУНКЦИЮ")
        gl.setObjectName("groupLabel")
        right.body.addWidget(gl)
        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(6)
        self.chips: dict[str, QPushButton] = {}
        row_i = 0
        cols = 4
        for group_title, names in PALETTE:
            lbl = QLabel(group_title)
            lbl.setObjectName("hint")
            lbl.setStyleSheet("font-size: 8.4pt; padding-top: 3px;")
            grid.addWidget(lbl, row_i, 0, 1, cols)
            row_i += 1
            for i, name in enumerate(names):
                chip = QPushButton(palette_text(name))
                chip.setObjectName("funcChip")
                chip.setCheckable(True)
                chip.setCursor(Qt.PointingHandCursor)
                chip.setToolTip(f"Назначить: {func_label(name)}")
                chip.clicked.connect(lambda _=False, f=name: self._assign(f))
                self.chips[name] = chip
                grid.addWidget(chip, row_i + i // cols, i % cols)
            row_i += (len(names) + cols - 1) // cols
        for c in range(cols):
            grid.setColumnStretch(c, 1)
        right.body.addLayout(grid)

        reset_row = QHBoxLayout()
        reset_chip = QPushButton("Не назначено (кнопка отключена)")
        reset_chip.setObjectName("funcChip")
        reset_chip.setCheckable(True)
        reset_chip.setCursor(Qt.PointingHandCursor)
        reset_chip.clicked.connect(lambda: self._assign("None"))
        self.chips["None"] = reset_chip
        reset_row.addWidget(reset_chip, 1)
        right.body.addLayout(reset_row)

        right.body.addWidget(divider())
        cl = QLabel("КОМБИНАЦИЯ ФУНКЦИЙ (ДЛЯ PR, PL, L4, R4)")
        cl.setObjectName("groupLabel")
        right.body.addWidget(cl)
        cg = QGridLayout()
        cg.setHorizontalSpacing(8)
        cg.setVerticalSpacing(4)
        self.combo_boxes: dict[str, QCheckBox] = {}
        for i, name in enumerate(COMBO_ORDER):
            cb = QCheckBox(badge(name))
            self.combo_boxes[name] = cb
            cg.addWidget(cb, i // 8, i % 8)
        right.body.addLayout(cg)
        crow = QHBoxLayout()
        crow.setSpacing(10)
        self.combo_btn = QPushButton("Назначить комбинацию")
        self.combo_btn.clicked.connect(self._apply_combo)
        crow.addWidget(self.combo_btn)
        crow.addStretch(1)
        right.body.addLayout(crow)
        self.combo_msg = hint("")
        right.body.addWidget(self.combo_msg)
        right.body.addStretch(1)
        row.addWidget(right, 5)
        self.body.addLayout(row)

        # ======================= список всех кнопок
        table = Card(spacing=8)
        tt = QLabel("Все кнопки")
        tt.setObjectName("cardTitle")
        table.body.addWidget(tt)
        tg = QGridLayout()
        tg.setHorizontalSpacing(14)
        tg.setVerticalSpacing(2)
        self.row_buttons: dict[str, QPushButton] = {}
        half = (len(config.BUTTONS) + 1) // 2
        for i, name in enumerate(config.BUTTONS):
            col = 0 if i < half else 2
            r = i if i < half else i - half
            btn = QPushButton("")
            btn.setObjectName("row")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, n=name: self._select(n))
            self.row_buttons[name] = btn
            tg.addWidget(btn, r, col)
            tg.setColumnStretch(col, 1)
        table.body.addLayout(tg)
        self.body.addWidget(table)
        self.body.addStretch(1)

    # ------------------------------------------------------------ сторона (спереди/сзади)
    def _side_clicked(self, side: str) -> None:
        if side == self.pad.side:
            self._sync_side_buttons()
            return
        self.pad.set_side(side)
        self._sync_side_buttons()
        self._update_side_hint()

    def _sync_side_buttons(self) -> None:
        self._side_guard = True
        try:
            for side, b in self.side_buttons.items():
                b.setChecked(side == self.pad.side)
        finally:
            self._side_guard = False

    def _update_side_hint(self) -> None:
        if self.pad.side == "back":
            self.side_hint.setText("Вид сзади: курки LT/RT подсвечиваются по глубине нажатия; L4 и R4 — малые бамперы сверху; "
                                   "PR и PL — задние лепестки (P1 и P2).")
        else:
            self.side_hint.setText("Вид спереди: нажмите кнопку на схеме. L4 и R4 — малые бамперы сверху (подписи L4/R4); "
                                   "курки LT/RT и задние лепестки PL/PR — чипы по краям.")

    # ------------------------------------------------------------ выбор кнопки
    def _select(self, part: str) -> None:
        if part not in config.BUTTONS:
            return
        self.selected = part
        if self.pad.supports_back():
            if part in ("P1", "P2"):
                target = "back"
            elif part in ("P3", "P4", "LT", "RT"):
                target = self.pad.side          # эти кнопки видны с обеих сторон — сторону не меняем
            else:
                target = "front"
            if target != self.pad.side:
                self.pad.set_side(target)
                self._sync_side_buttons()
                self._update_side_hint()
        self.pad.set_selected(part)
        self._update_editor()
        self._update_rows()
        self._update_live_label()

    # ------------------------------------------------------------ назначение
    def _mapping(self) -> dict:
        s, _ = self.slot_data()
        m = dict(s["mapping"])
        if self._optimistic:
            m.update(self._optimistic)
        return m

    def _assign(self, value: str) -> None:
        if value not in config.KEYCODES.values() and "+" not in value:
            return
        part = self.selected
        self._optimistic[part] = value
        self.edit_slot(lambda s: s["mapping"].__setitem__(part, value))
        self._update_editor()
        self._update_rows()
        self._update_live_label()

    def _apply_combo(self) -> None:
        names = [n for n in COMBO_ORDER if self.combo_boxes[n].isChecked()]
        if self.selected not in EXTRA_PARTS:
            self.combo_msg.setText("Комбинации доступны только для PR, PL, L4 и R4.")
            self.combo_msg.setStyleSheet(f"color: {RED};")
            return
        if len(names) < 2:
            self.combo_msg.setText("Отметьте две или более функций (например A и B), затем нажмите кнопку.")
            self.combo_msg.setStyleSheet(f"color: {RED};")
            return
        self._assign("+".join(names))

    # ------------------------------------------------------------ обновление
    def _update_editor(self) -> None:
        if self.doc is None:
            return
        val = self._mapping().get(self.selected, "None")
        self.badge_lbl.setText(badge(self.selected))
        self.sel_name.setText(button_label(self.selected))
        self.cur_lbl.setText(f"Назначено:  {func_label(val)}")
        is_combo = isinstance(val, str) and "+" in val
        parts = val.split("+") if is_combo else []
        extra = self.selected in EXTRA_PARTS
        self._loading = True
        try:
            for name, chip in self.chips.items():
                chip.setChecked(name == val)
            for n, cb in self.combo_boxes.items():
                cb.setEnabled(extra)
                cb.setChecked(n in parts)
            self.combo_btn.setEnabled(extra)
            if is_combo:
                self.combo_msg.setText(f"Назначена комбинация: {func_label(val)}")
                self.combo_msg.setStyleSheet(f"color: {GREEN};")
            elif extra:
                self.combo_msg.setText("Можно назначить несколько функций сразу: отметьте две и более и нажмите «Назначить комбинацию».")
                self.combo_msg.setStyleSheet(f"color: {MUTED};")
            else:
                self.combo_msg.setText("Комбинации доступны только для PR, PL, L4 и R4.")
                self.combo_msg.setStyleSheet(f"color: {MUTED};")
        finally:
            self._loading = False

    def _update_rows(self) -> None:
        if self.doc is None:
            return
        m = self._mapping()
        for name, btn in self.row_buttons.items():
            btn.setText(f"{badge(name)}   →   {func_label(m.get(name, 'None'))}")
            btn.setChecked(name == self.selected)

    def _update_live_label(self) -> None:
        part = self.selected
        if not self.connected:
            text, col = "нет связи", MUTED
        elif part in EXTRA_PARTS:
            if part in self.pad.extra_active:
                text, col = "срабатывает", GREEN
            else:
                text, col = "не срабатывает", MUTED
        elif part in self.pad.pressed:
            text, col = "нажата", GREEN
        else:
            text, col = "не нажата", MUTED
        self.state_pill.set_state(text, col)

    def refresh(self) -> None:
        if self.doc is None:
            return
        self._optimistic.clear()
        has_back = self.pad.supports_back()
        for b in self.side_buttons.values():
            b.setVisible(has_back)
        if not has_back and self.pad.side == "back":
            self.pad.set_side("front")
        self._sync_side_buttons()
        self._update_side_hint()
        self._update_editor()
        self._update_rows()
        self._update_live_label()

    def on_show(self) -> None:
        self._select(self.selected)

    def on_live(self, state) -> None:
        if state.connected:
            self.pad.set_pressed(state.pressed())
            self.pad.set_tilts(state.ls, state.rs)
            self.pad.set_trigger_levels(state.lt, state.rt)
        else:
            self.pad.set_pressed(set())
            self.pad.set_tilts((0.0, 0.0), (0.0, 0.0))
            self.pad.set_trigger_levels(0.0, 0.0)
        mapping = self.window.active_mapping()
        self.pad.set_extra_active(infer_extra_active(mapping, state))
        self._update_live_label()
