"""Страницы «Стики», «Триггеры», «Вибрация», «Гироскоп»."""
from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from ... import config
from ..theme import MUTED
from ..widgets import Card, SliderRow, divider, hint
from .base import BasePage

GYRO_KEYS = {"LT": 0x4000, "RT": 0x8000, "LB": 0x400, "RB": 0x800, "L3": 0x2, "R3": 0x4}


class _SlotTuningPage(BasePage):
    """Общий каркас: флаг загрузки и помощники для секций слота."""

    def __init__(self, window, title, subtitle):
        self._loading = False
        super().__init__(window, title, subtitle)

    def set_section_field(self, section: str, field: str, value) -> None:
        if self._loading:
            return
        self.edit_section(section, lambda s: s[section].__setitem__(field, value))

    def toggle_feature(self, name: str, checked: bool, section: str = "special") -> None:
        if self._loading:
            return

        def fn(s):
            sec = s[section]
            feats = sec["features"] if isinstance(sec.get("features"), list) else []
            feats = [f for f in feats if f != name]
            if checked:
                feats.append(name)
            sec["features"] = feats

        self.edit_section(section, fn)

    def feature_on(self, s: dict, name: str, section: str = "special") -> bool:
        feats = s[section]["features"]
        return isinstance(feats, list) and name in feats


def _feature_check(label: str, tip: str = "") -> QCheckBox:
    cb = QCheckBox(label)
    if tip:
        cb.setToolTip(tip)
    return cb


class SticksPage(_SlotTuningPage):
    def __init__(self, window):
        super().__init__(window, "Стики",
                         "Мёртвые зоны и крайние положения стиков. Значения 0–128, как в оригинальном приложении.")

    def build(self) -> None:
        card = Card()
        card.add_title("Диапазон стиков")
        self.sl_ls0 = SliderRow("Левый стик — начало", 0, 128)
        self.sl_ls1 = SliderRow("Левый стик — конец", 0, 128)
        self.sl_rs0 = SliderRow("Правый стик — начало", 0, 128)
        self.sl_rs1 = SliderRow("Правый стик — конец", 0, 128)
        for sl, field in ((self.sl_ls0, "left_start"), (self.sl_ls1, "left_end"),
                          (self.sl_rs0, "right_start"), (self.sl_rs1, "right_end")):
            sl.valueChanged.connect(lambda v, f=field: self.set_section_field("sticks", f, int(v)))
            card.body.addWidget(sl)
        card.body.addWidget(hint("«Начало» — внутренняя мёртвая зона (чем больше, тем раньше стик начинает реагировать), "
                                 "«конец» — предел полного отклонения (128 — полный ход)."))
        reset = QPushButton("Сбросить диапазон стиков")
        reset.clicked.connect(self._reset)
        card.body.addWidget(reset, 0)
        self.body.addWidget(card)

        feats = Card()
        feats.add_title("Инверсия и перестановка")
        self.cb_inv_ls_x = _feature_check("Инверсия левого стика по X")
        self.cb_inv_ls_y = _feature_check("Инверсия левого стика по Y")
        self.cb_inv_rs_x = _feature_check("Инверсия правого стика по X")
        self.cb_inv_rs_y = _feature_check("Инверсия правого стика по Y")
        self.cb_swap_sticks = _feature_check("Поменять стики местами (LS ↔ RS)")
        self.cb_swap_ls_dpad = _feature_check("Крестовина управляет левым стиком")
        self._feat_boxes = {
            "invert_LS_X": self.cb_inv_ls_x, "invert_LS_Y": self.cb_inv_ls_y,
            "invert_RS_X": self.cb_inv_rs_x, "invert_RS_Y": self.cb_inv_rs_y,
            "swap_sticks": self.cb_swap_sticks, "swap_LS_dpad": self.cb_swap_ls_dpad,
        }
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(10)
        for i, (name, cb) in enumerate(self._feat_boxes.items()):
            cb.toggled.connect(lambda on, n=name: self.toggle_feature(n, on))
            grid.addWidget(cb, i // 2, i % 2)
        feats.body.addLayout(grid)
        self.body.addWidget(feats)
        self.body.addStretch(1)

    def _reset(self) -> None:
        if self._loading:
            return

        def fn(s):
            s["sticks"].update(left_start=17, left_end=128, right_start=17, right_end=128)
            feats = s["special"]["features"]
            if isinstance(feats, list):
                s["special"]["features"] = [f for f in feats if f not in
                                            ("invert_LS_X", "invert_LS_Y", "invert_RS_X", "invert_RS_Y",
                                             "swap_sticks", "swap_LS_dpad")]

        self.edit_sections(("sticks", "special"), fn)

    def refresh(self) -> None:
        if self.doc is None:
            return
        s, _ = self.display_slot()
        self._loading = True
        try:
            st = s["sticks"]
            self.sl_ls0.setValue(st["left_start"])
            self.sl_ls1.setValue(st["left_end"])
            self.sl_rs0.setValue(st["right_start"])
            self.sl_rs1.setValue(st["right_end"])
            for name, cb in self._feat_boxes.items():
                cb.setChecked(self.feature_on(s, name))
        finally:
            self._loading = False


class TriggersPage(_SlotTuningPage):
    def __init__(self, window):
        super().__init__(window, "Триггеры", "Диапазон хода триггеров, перестановка и вибрация триггеров.")

    def build(self) -> None:
        card = Card()
        card.add_title("Диапазон триггеров")
        self.sl_ls0 = SliderRow("LT — начало", 0, 255)
        self.sl_ls1 = SliderRow("LT — конец", 0, 255)
        self.sl_rs0 = SliderRow("RT — начало", 0, 255)
        self.sl_rs1 = SliderRow("RT — конец", 0, 255)
        for sl, field in ((self.sl_ls0, "left_start"), (self.sl_ls1, "left_end"),
                          (self.sl_rs0, "right_start"), (self.sl_rs1, "right_end")):
            sl.valueChanged.connect(lambda v, f=field: self.set_section_field("triggers", f, int(v)))
            card.body.addWidget(sl)
        card.body.addWidget(hint("Значения 0–255. «Начало» — порог срабатывания, «конец» — максимальное значение."))
        self.cb_swap = QCheckBox("Поменять триггеры местами (LT ↔ RT)")
        self.cb_swap.toggled.connect(lambda on: self.toggle_feature("swap_triggers", on))
        card.body.addWidget(self.cb_swap)
        reset = QPushButton("Сбросить диапазон триггеров")
        reset.clicked.connect(self._reset)
        card.body.addWidget(reset, 0)
        self.body.addWidget(card)

        rumble = Card()
        rumble.add_title("Вибрация триггеров (Trigger Rumble)",
                         "Дополнительная вибрация при нажатии LT/RT. Диапазон задаёт, при каком ходе триггера она срабатывает.")
        self.cb_tr = QCheckBox("Включить вибрацию триггеров")
        self.cb_tr.toggled.connect(lambda on: self.toggle_feature("trigger_rumble", on))
        rumble.body.addWidget(self.cb_tr)
        self.sl_xr0 = SliderRow("LT — начало диапазона", 1, 100, 1, 0, "%")
        self.sl_xr1 = SliderRow("LT — конец диапазона", 1, 100, 1, 0, "%")
        self.sl_xr2 = SliderRow("RT — начало диапазона", 1, 100, 1, 0, "%")
        self.sl_xr3 = SliderRow("RT — конец диапазона", 1, 100, 1, 0, "%")
        for sl, field in ((self.sl_xr0, "left_start"), (self.sl_xr1, "left_end"),
                          (self.sl_xr2, "right_start"), (self.sl_xr3, "right_end")):
            sl.valueChanged.connect(lambda v, f=field: self.set_section_field("xinput_rumble", f, int(v)))
            rumble.body.addWidget(sl)
        self.body.addWidget(rumble)
        self.body.addStretch(1)

    def _reset(self) -> None:
        if self._loading:
            return

        def fn(s):
            s["triggers"].update(left_start=0, left_end=255, right_start=0, right_end=255)
            feats = s["special"]["features"]
            if isinstance(feats, list) and "swap_triggers" in feats:
                s["special"]["features"] = [f for f in feats if f != "swap_triggers"]

        self.edit_sections(("triggers", "special"), fn)

    def refresh(self) -> None:
        if self.doc is None:
            return
        s, _ = self.display_slot()
        self._loading = True
        try:
            t = s["triggers"]
            self.sl_ls0.setValue(t["left_start"])
            self.sl_ls1.setValue(t["left_end"])
            self.sl_rs0.setValue(t["right_start"])
            self.sl_rs1.setValue(t["right_end"])
            self.cb_swap.setChecked(self.feature_on(s, "swap_triggers"))
            self.cb_tr.setChecked(self.feature_on(s, "trigger_rumble"))
            xr = s["xinput_rumble"]
            for sl, field in ((self.sl_xr0, "left_start"), (self.sl_xr1, "left_end"),
                              (self.sl_xr2, "right_start"), (self.sl_xr3, "right_end")):
                val = xr.get(field)
                sl.setValue(int(val) if isinstance(val, int) and 1 <= val <= 100 else
                            (1 if field.endswith("start") else 100))
        finally:
            self._loading = False


class RumblePage(_SlotTuningPage):
    def __init__(self, window):
        super().__init__(window, "Вибрация", "Сила левого и правого моторов для выбранного профиля.")

    def build(self) -> None:
        card = Card()
        card.add_title("Сила вибрации")
        self.sl_left = SliderRow("Левый мотор", 0, 100, 10, 0, "%")
        self.sl_right = SliderRow("Правый мотор", 0, 100, 10, 0, "%")
        self.sl_left.valueChanged.connect(lambda v: self._set("left", int(v) / 100.0))
        self.sl_right.valueChanged.connect(lambda v: self._set("right", int(v) / 100.0))
        card.body.addWidget(self.sl_left)
        card.body.addWidget(self.sl_right)
        card.body.addWidget(hint("0% — мотор выключен, 100% — полная сила. Значение хранится в профиле и применяется в играх."))
        btn = QPushButton("Проверить вибрацию")
        btn.setProperty("primary", True)
        btn.clicked.connect(self._test)
        card.body.addWidget(btn, 0)
        card.body.addWidget(hint("Кратковременный тест через XInput: левый мотор — выбранная сила, правый — выбранная сила. "
                                 "Проверка не меняет настройки; если геймпад в этот момент не подключён по XInput, вибрации не будет."))
        self.body.addWidget(card)
        self.body.addStretch(1)

    def _set(self, side: str, value: float) -> None:
        if self._loading:
            return
        self.edit_section("rumble", lambda s: s["rumble"].__setitem__(side, round(value, 3)))

    def _test(self) -> None:
        self.window.req.rumble.emit(self.sl_left.value() / 100.0, self.sl_right.value() / 100.0)

    def refresh(self) -> None:
        if self.doc is None:
            return
        s, _ = self.display_slot()
        r = s["rumble"]
        self._loading = True
        try:
            left = r["left"] if isinstance(r["left"], (int, float)) else 1.0
            right = r["right"] if isinstance(r["right"], (int, float)) else 1.0
            self.sl_left.setValue(round(max(0.0, min(1.0, left)) * 100 / 10) * 10)
            self.sl_right.setValue(round(max(0.0, min(1.0, right)) * 100 / 10) * 10)
        finally:
            self._loading = False


class GyroPage(_SlotTuningPage):
    def __init__(self, window):
        super().__init__(window, "Гироскоп", "Шестиосевой гироскоп: включает наклоном стик или назначенную кнопку.")

    def build(self) -> None:
        card = Card()
        card.add_title("Гироскоп (6 осей)")
        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(10)
        g.addWidget(QLabel("Режим"), 0, 0)
        self.type_cb = QComboBox()
        self.type_cb.addItem("Выключен", 0)
        self.type_cb.addItem("Как правый стик", 1)
        self.type_cb.addItem("Как левый стик", 2)
        g.addWidget(self.type_cb, 0, 1)
        g.addWidget(QLabel("Активация"), 1, 0)
        self.mode_cb = QComboBox()
        self.mode_cb.addItem("Удерживать кнопку", 1)
        self.mode_cb.addItem("Нажатие включает / выключает", 2)
        g.addWidget(self.mode_cb, 1, 1)
        g.addWidget(QLabel("Кнопка активации"), 2, 0)
        self.key_cb = QComboBox()
        for name in GYRO_KEYS:
            self.key_cb.addItem(name, name)
        g.addWidget(self.key_cb, 2, 1)
        g.setColumnStretch(1, 1)
        card.body.addLayout(g)
        card.body.addWidget(divider())
        self.sl_sens = SliderRow("Чувствительность", 1, 10)
        self.sl_dead = SliderRow("Компенсация мёртвой зоны", 0, 100, 1, 0, "%")
        card.body.addWidget(self.sl_sens)
        card.body.addWidget(self.sl_dead)
        card.body.addWidget(hint("Чувствительность 1–10 и компенсация 0–100% — как в оригинальном приложении. "
                                 "Включённый гироскоп работает во всех играх, пока выбран этот профиль."))
        reset = QPushButton("Сбросить настройки гироскопа")
        reset.clicked.connect(self._reset)
        card.body.addWidget(reset, 0)
        self.body.addWidget(card)
        self.body.addStretch(1)
        for w in (self.type_cb, self.mode_cb, self.key_cb):
            w.currentIndexChanged.connect(lambda _i: self._apply())
        self.sl_sens.valueChanged.connect(lambda _v: self._apply())
        self.sl_dead.valueChanged.connect(lambda _v: self._apply())

    def _apply(self) -> None:
        if self._loading or self.doc is None:
            return
        typ = self.type_cb.currentData()
        mode = self.mode_cb.currentData()
        key = self.key_cb.currentData()
        sens = int(self.sl_sens.value())
        dead = int(self.sl_dead.value())

        def fn(s):
            s["sixaxis"] = {"flag": "enabled" if typ else "disabled", "keys_map": f"0x{GYRO_KEYS[key]:08x}",
                            "trigger_mode": mode, "sensitivity": sens, "dead_compensate": dead,
                            "mapping_type": typ}

        self.edit_section("sixaxis", fn)

    def _reset(self) -> None:
        if self.doc is None:
            return
        self.edit_section("sixaxis", lambda s: s.__setitem__("sixaxis", {
            "flag": "enabled", "keys_map": "0x00008000", "trigger_mode": 1, "sensitivity": 10,
            "dead_compensate": 40, "mapping_type": 1}))

    def refresh(self) -> None:
        if self.doc is None:
            return
        raw = self.doc["slots"][self.window.edit_slot]
        g = raw["sixaxis"]
        enabled = raw["flag"] == "enabled" and g["flag"] == "enabled"
        typ = g["mapping_type"] if enabled and g["mapping_type"] in (1, 2) else 0
        mode = g["trigger_mode"] if g["trigger_mode"] in (1, 2) else 1
        sens = min(max(g["sensitivity"], 1), 10) if enabled else 10
        dead = min(g["dead_compensate"], 100) if enabled else 40
        try:
            km = int(g["keys_map"], 16)
        except (TypeError, ValueError):
            km = 0
        key = next((k for k, c in GYRO_KEYS.items() if c == km), "RT")
        self._loading = True
        try:
            self.type_cb.setCurrentIndex(self.type_cb.findData(typ))
            self.mode_cb.setCurrentIndex(self.mode_cb.findData(mode))
            self.key_cb.setCurrentIndex(self.key_cb.findData(key))
            self.sl_sens.setValue(sens)
            self.sl_dead.setValue(dead)
        finally:
            self._loading = False
