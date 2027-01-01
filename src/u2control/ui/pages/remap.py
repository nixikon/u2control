"""Страница «ПК-ремап»: геймпад XInput → клавиатура и мышь, пока программа запущена."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QPushButton, QSpinBox, QVBoxLayout, QWidget)

from ...remap.engine import MOUSE_BUTTONS, SOURCES, default_config, normalize_config
from ...remap.keys import key_label
from ..theme import ACCENT, GREEN, MUTED, RED, YELLOW
from ..widgets import BindButton, Card, Pill, SliderRow, ToggleSwitch, divider, hint
from .base import BasePage
from ..labels import short_label

MOUSE_LABELS = {"left": "ЛКМ (левая)", "right": "ПКМ (правая)", "middle": "СКМ (средняя)",
                "x1": "Боковая 1", "x2": "Боковая 2"}
MODE_LABELS = [("hold", "Удерживать"), ("toggle", "Переключатель"), ("turbo", "Турбо (автоповтор)")]
TYPE_LABELS = [("none", "Ничего"), ("key", "Клавиша"), ("mouse_button", "Кнопка мыши"),
               ("wheel", "Колесо прокрутки"), ("macro", "Макро-последовательность")]


def _mouse_label(name: str) -> str:
    return MOUSE_LABELS.get(name, name)


def _fmt_step(st: dict) -> str:
    t = st.get("type")
    if t == "delay":
        return f"Пауза — {st.get('ms', 50)} мс"
    if t == "key":
        return f"Клавиша {key_label(st.get('vk'))} — удерживать {st.get('hold_ms', 40)} мс"
    if t == "mouse_button":
        return f"{_mouse_label(st.get('button'))} — удерживать {st.get('hold_ms', 40)} мс"
    return "?"


def rule_summary(rule: dict) -> str:
    t = rule.get("type")
    if t == "none":
        return "—"
    if t == "key":
        mode = rule.get("mode", "hold")
        extra = {"hold": "", "toggle": " · переключатель", "turbo": f" · турбо {rule.get('rate_hz', 20)} Гц"}[mode]
        return f"{key_label(rule.get('vk'))}{extra}"
    if t == "mouse_button":
        mode = rule.get("mode", "hold")
        extra = {"hold": "", "toggle": " · переключатель", "turbo": f" · турбо {rule.get('rate_hz', 20)} Гц"}[mode]
        return f"{_mouse_label(rule.get('button'))}{extra}"
    if t == "wheel":
        direction = "вверх" if rule.get("delta", 1) > 0 else "вниз"
        return f"Колесо {direction} · {rule.get('rate_hz', 12)} Гц"
    if t == "macro":
        return f"Макро ({len(rule.get('steps', []))} шаг.)"
    return "—"


class RemapMacroDialog(QDialog):
    """Редактор макро-последовательности для ПК-ремапа."""

    def __init__(self, steps: list[dict], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Макро-последовательность ПК-ремапа")
        self.setMinimumWidth(560)
        self.steps = [dict(s) for s in steps]
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(10)
        lay.addWidget(hint("Последовательность нажатий, которая выполняется один раз при нажатии кнопки геймпада. "
                           "Порядок шагов — сверху вниз."))
        self.list = QListWidget()
        self.list.setMinimumHeight(190)
        self.list.currentRowChanged.connect(self._select)
        lay.addWidget(self.list)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel("Шаг:"))
        self.type_cb = QComboBox()
        self.type_cb.addItem("Клавиша", "key")
        self.type_cb.addItem("Кнопка мыши", "mouse_button")
        self.type_cb.addItem("Пауза", "delay")
        row.addWidget(self.type_cb)
        self.bind = BindButton(allow_mouse=False)
        self.bind.setMinimumWidth(130)
        row.addWidget(self.bind)
        self.mouse_cb = QComboBox()
        for b in MOUSE_BUTTONS:
            self.mouse_cb.addItem(_mouse_label(b), b)
        row.addWidget(self.mouse_cb)
        self.dur_lbl = QLabel("Удерживать, мс")
        row.addWidget(self.dur_lbl)
        self.dur_spin = QSpinBox()
        self.dur_spin.setRange(1, 5000)
        self.dur_spin.setSingleStep(10)
        self.dur_spin.setValue(40)
        row.addWidget(self.dur_spin)
        lay.addLayout(row)

        btns = QHBoxLayout()
        btns.setSpacing(8)
        add_btn = QPushButton("Добавить в конец")
        add_btn.clicked.connect(self._append)
        self.upd_btn = QPushButton("Заменить выбранный")
        self.upd_btn.clicked.connect(self._update_selected)
        self.del_btn = QPushButton("Удалить выбранный")
        self.del_btn.clicked.connect(self._delete_selected)
        up_btn = QPushButton("Выше")
        up_btn.clicked.connect(lambda: self._move(-1))
        down_btn = QPushButton("Ниже")
        down_btn.clicked.connect(lambda: self._move(1))
        for b in (add_btn, self.upd_btn, self.del_btn, up_btn, down_btn):
            btns.addWidget(b)
        lay.addLayout(btns)

        bottom = QHBoxLayout()
        bottom.addStretch(1)
        cancel = QPushButton("Отмена")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Готово")
        ok.setProperty("primary", True)
        ok.clicked.connect(self.accept)
        bottom.addWidget(cancel)
        bottom.addWidget(ok)
        lay.addLayout(bottom)

        self.type_cb.currentIndexChanged.connect(self._type_changed)
        self._known_vk = 0x20
        self._syncing = False
        self._type_changed()
        self._refresh_list()

    def _type_changed(self, *_args) -> None:
        t = self.type_cb.currentData()
        self.bind.setVisible(t == "key")
        self.mouse_cb.setVisible(t == "mouse_button")
        self.dur_spin.setVisible(t != "delay")
        self.dur_lbl.setVisible(t != "delay")
        self.dur_lbl.setText("Удерживать, мс" if t != "delay" else "")

    def _current_step(self) -> dict | None:
        t = self.type_cb.currentData()
        if t == "delay":
            return {"type": "delay", "ms": int(self.dur_spin.value())}
        if t == "key":
            kind, vk = self.bind.binding()
            if kind != "key" or not vk:
                return None
            return {"type": "key", "vk": int(vk), "hold_ms": int(self.dur_spin.value())}
        return {"type": "mouse_button", "button": self.mouse_cb.currentData(), "hold_ms": int(self.dur_spin.value())}

    def _refresh_list(self, select: int | None = None) -> None:
        self._syncing = True
        try:
            self.list.clear()
            for i, st in enumerate(self.steps):
                self.list.addItem(QListWidgetItem(f"{i + 1}. {_fmt_step(st)}"))
            if select is not None and 0 <= select < len(self.steps):
                self.list.setCurrentRow(select)
        finally:
            self._syncing = False
        self._update_buttons()

    def _update_buttons(self) -> None:
        has = 0 <= self.list.currentRow() < len(self.steps)
        self.upd_btn.setEnabled(has)
        self.del_btn.setEnabled(has)

    def _select(self, row: int) -> None:
        if self._syncing or not (0 <= row < len(self.steps)):
            self._update_buttons()
            return
        st = self.steps[row]
        t = st.get("type", "key")
        self.type_cb.setCurrentIndex(max(0, self.type_cb.findData(t)))
        if t == "key":
            self.bind.set_binding("key", st.get("vk", 0x20))
            self.dur_spin.setValue(int(st.get("hold_ms", 40)))
        elif t == "mouse_button":
            self.mouse_cb.setCurrentIndex(max(0, self.mouse_cb.findData(st.get("button", "left"))))
            self.dur_spin.setValue(int(st.get("hold_ms", 40)))
        else:
            self.dur_spin.setValue(int(st.get("ms", 50)))
        self._update_buttons()

    def _append(self) -> None:
        st = self._current_step()
        if st is None:
            return
        self.steps.append(st)
        self._refresh_list(len(self.steps) - 1)

    def _update_selected(self) -> None:
        row = self.list.currentRow()
        st = self._current_step()
        if st is None or not (0 <= row < len(self.steps)):
            return
        self.steps[row] = st
        self._refresh_list(row)

    def _delete_selected(self) -> None:
        row = self.list.currentRow()
        if not (0 <= row < len(self.steps)):
            return
        del self.steps[row]
        self._refresh_list(min(row, len(self.steps) - 1))

    def _move(self, delta: int) -> None:
        row = self.list.currentRow()
        to = row + delta
        if not (0 <= row < len(self.steps)) or not (0 <= to < len(self.steps)):
            return
        self.steps[row], self.steps[to] = self.steps[to], self.steps[row]
        self._refresh_list(to)

    def result_steps(self) -> list[dict]:
        return self.steps


class RemapPage(BasePage):
    def __init__(self, window):
        self._loading = False
        self._syncing = False
        self._list_guard = False
        self._switch_guard = False
        self._timer: QTimer | None = None
        super().__init__(window, "ПК-ремап",
                         "Пока программа запущена, нажатия геймпада (XInput) превращаются в клавиши и мышь Windows. "
                         "Настройки хранятся в файле remap.json и не записываются в геймпад.")

    def build(self) -> None:
        self.cfg = normalize_config(self.window.remap_cfg)

        # --- верхняя карточка: включение и горячая клавиша
        top = Card(spacing=10)
        head = QHBoxLayout()
        head.setSpacing(12)
        self.switch = ToggleSwitch()
        self.switch.toggled.connect(self._enabled_toggled)
        self.title_lbl = QLabel("ПК-ремап выключен")
        self.title_lbl.setObjectName("cardTitle")
        self.status_pill = Pill("Выключен", MUTED)
        head.addWidget(self.switch)
        head.addWidget(self.title_lbl)
        head.addStretch(1)
        head.addWidget(self.status_pill)
        top.body.addLayout(head)
        top.body.addWidget(hint("Включайте переключателем или горячей клавишей (работает из любой программы, в том числе в свёрнутом окне). "
                                "При выключении все удерживаемые клавиши и кнопки мыши отпускаются."))
        hk = QHBoxLayout()
        hk.setSpacing(10)
        hk.addWidget(QLabel("Горячая клавиша:"))
        self.hk_ctrl = QCheckBox("Ctrl")
        self.hk_shift = QCheckBox("Shift")
        self.hk_alt = QCheckBox("Alt")
        self.hk_bind = BindButton(allow_mouse=False)
        self.hk_bind.setMinimumWidth(140)
        for w in (self.hk_ctrl, self.hk_shift, self.hk_alt, self.hk_bind):
            hk.addWidget(w)
        hk.addStretch(1)
        top.body.addLayout(hk)
        top.body.addWidget(hint("Кликните по полю клавиши и нажмите нужную клавишу (например F12). Модификаторы слева должны быть "
                                "нажаты ровно в отмеченном сочетании. Если сочетание мешает — снимите лишние галочки."))
        self.body.addWidget(top)

        # --- кнопки -> действия
        row = QHBoxLayout()
        row.setSpacing(16)
        left = Card(spacing=8)
        left.add_title("Кнопки геймпада")
        left.body.addWidget(hint("Выберите кнопку, чтобы настроить её действие. В режиме XInput доступны 16 источников; "
                            "лепестки PR/PL и L4/R4 приходят как функция, назначенная им во вкладке «Кнопки»."))
        self.rule_list = QListWidget()
        self.rule_list.setMinimumWidth(270)
        self.rule_list.setMaximumWidth(320)
        self.rule_list.setMinimumHeight(430)
        self.rule_list.currentRowChanged.connect(self._source_changed)
        left.body.addWidget(self.rule_list)
        row.addWidget(left, 0)

        right = Card(spacing=10)
        self.editor_title = QLabel("Кнопка")
        self.editor_title.setObjectName("cardTitle")
        right.body.addWidget(self.editor_title)
        trow = QHBoxLayout()
        trow.addWidget(QLabel("Действие"))
        self.type_cb = QComboBox()
        for value, label in TYPE_LABELS:
            self.type_cb.addItem(label, value)
        trow.addWidget(self.type_cb, 1)
        right.body.addLayout(trow)

        def opt_row(*widgets):
            w = QWidget()
            lay = QHBoxLayout(w)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(10)
            for x in widgets:
                lay.addWidget(x)
            lay.addStretch(1)
            return w

        self._bind = BindButton(allow_mouse=False)
        self.opt_key = opt_row(QLabel("Клавиша"), self._bind)
        self.mouse_cb = QComboBox()
        for b in MOUSE_BUTTONS:
            self.mouse_cb.addItem(_mouse_label(b), b)
        self.opt_mouse = opt_row(QLabel("Кнопка мыши"), self.mouse_cb)
        self.wheel_cb = QComboBox()
        self.wheel_cb.addItem("Вверх", 1)
        self.wheel_cb.addItem("Вниз", -1)
        self.opt_wheel = opt_row(QLabel("Направление"), self.wheel_cb)
        self.macro_lbl = QLabel("")
        self.macro_btn = QPushButton("Редактировать макрос…")
        self.opt_macro = opt_row(self.macro_lbl, self.macro_btn)
        self.mode_cb = QComboBox()
        for value, label in MODE_LABELS:
            self.mode_cb.addItem(label, value)
        self.opt_mode = opt_row(QLabel("Режим"), self.mode_cb)
        self.rate_lbl = QLabel("Частота, Гц")
        self.rate_spin = QSpinBox()
        self.rate_spin.setRange(1, 60)
        self.opt_rate = opt_row(self.rate_lbl, self.rate_spin)
        for w in (self.opt_key, self.opt_mouse, self.opt_wheel, self.opt_macro, self.opt_mode, self.opt_rate):
            right.body.addWidget(w)
        self.mode_hint = hint("", True)
        right.body.addWidget(self.mode_hint)
        right.body.addStretch(1)
        row.addWidget(right, 1)
        self.body.addLayout(row)

        # --- стики -> мышь
        sticks_row = QHBoxLayout()
        sticks_row.setSpacing(16)
        self._stick_widgets: dict[str, dict] = {}
        for key, title in (("ls", "Левый стик → мышь"), ("rs", "Правый стик → мышь")):
            card = Card(spacing=8)
            hd = QHBoxLayout()
            tl = QLabel(title)
            tl.setObjectName("cardTitle")
            sw = ToggleSwitch()
            hd.addWidget(tl)
            hd.addStretch(1)
            hd.addWidget(sw)
            card.body.addLayout(hd)
            sl_dz = SliderRow("Мёртвая зона", 0, 80, 5, 0, "%")
            sl_sp = SliderRow("Макс. скорость", 50, 2000, 50, 0, " px/с")
            sl_ex = SliderRow("Ускорение (кривая)", 1.0, 4.0, 0.1, 1)
            for sl in (sl_dz, sl_sp, sl_ex):
                card.body.addWidget(sl)
            card.body.addWidget(hint("Чем больше показатель ускорения, тем плавнее начало движения. "
                                     "Скорость — в пикселях в секунду при полном отклонении стика."))
            sticks_row.addWidget(card, 1)
            self._stick_widgets[key] = {"switch": sw, "dz": sl_dz, "speed": sl_sp, "exp": sl_ex}
            sw.toggled.connect(lambda on, k=key: self._stick_changed(k, "enabled", on))
            sl_dz.valueChanged.connect(lambda v, k=key: self._stick_changed(k, "deadzone", v / 100.0))
            sl_sp.valueChanged.connect(lambda v, k=key: self._stick_changed(k, "max_speed", int(v)))
            sl_ex.valueChanged.connect(lambda v, k=key: self._stick_changed(k, "exponent", round(float(v), 2)))
        self.body.addLayout(sticks_row)

        note = Card()
        note.add_title("Что важно знать")
        note.body.addWidget(hint(
            "• Ремап использует только XInput: кнопки A/B/X/Y, LB/RB, LT/RT, L3/R3, Select/Start, крестовина и оба стика. "
            "Кнопки Home/Star и лепестки P1–P4 в XInput отдельными не приходят.\n"
            "• Ввод отправляется через SendInput. В окнах, запущенных от имени администратора, и в играх с античитом "
            "синтетический ввод может игнорироваться (нужен запуск программы от администратора, но античиты это всё равно не обходит).\n"
            "• Включение ремапа не отключает встроенные настройки геймпада: маппинг, макросы и подсветка продолжают работать.\n"
            "• После закрытия программы ремап перестаёт работать; при следующем запуске он выключен — включите вручную."))
        self.body.addWidget(note)
        self.body.addStretch(1)

        # --- обработчики
        self.type_cb.currentIndexChanged.connect(self._type_changed)
        self._bind.captured.connect(self._key_captured)
        self.mouse_cb.currentIndexChanged.connect(lambda _i: self._param_changed())
        self.wheel_cb.currentIndexChanged.connect(lambda _i: self._param_changed())
        self.mode_cb.currentIndexChanged.connect(lambda _i: self._param_changed())
        self.rate_spin.valueChanged.connect(lambda _v: self._param_changed())
        self.macro_btn.clicked.connect(self._edit_macro)
        for w in (self.hk_ctrl, self.hk_shift, self.hk_alt):
            w.toggled.connect(lambda _on: self._hotkey_changed())
        self.hk_bind.captured.connect(self._hotkey_captured)

    # ------------------------------------------------------------ жизненный цикл
    def on_show(self) -> None:
        self.cfg = normalize_config(self.window.remap_cfg)
        self._refresh_all()
        self._poll_status()
        if self._timer is None:
            self._timer = QTimer(self)
            self._timer.timeout.connect(self._poll_status)
        self._timer.start(250)

    def on_hide(self) -> None:
        if self._timer is not None:
            self._timer.stop()

    def _blocked(self) -> bool:
        return self._loading or self._syncing or self._list_guard

    def _status(self) -> dict:
        return self.window.remap_status()

    def _poll_status(self) -> None:
        st = self._status()
        enabled, connected = bool(st.get("enabled")), bool(st.get("connected"))
        if enabled and connected:
            self.status_pill.set_state("Активен", GREEN)
        elif enabled:
            self.status_pill.set_state("Включён · нет XInput", YELLOW)
        elif connected:
            self.status_pill.set_state("Выключен · геймпад найден", MUTED)
        else:
            self.status_pill.set_state("Выключен", MUTED)
        self.title_lbl.setText("ПК-ремап включён" if enabled else "ПК-ремап выключен")
        self._switch_guard = True
        try:
            self.switch.setChecked(enabled)
        finally:
            self._switch_guard = False

    # ------------------------------------------------------------ общие изменения
    def _commit(self) -> None:
        self.cfg = normalize_config(self.cfg)
        self.window.save_remap_cfg(self.cfg)
        self._refresh_rule_list()

    def _enabled_toggled(self, checked: bool) -> None:
        if self._switch_guard:
            return
        self.window.remap_service.set_enabled(checked)
        self.title_lbl.setText("ПК-ремап включён" if checked else "ПК-ремап выключен")
        QTimer.singleShot(60, self._poll_status)

    # ------------------------------------------------------------ горячая клавиша
    def _hotkey_changed(self) -> None:
        if self._blocked():
            return
        hk = self.cfg["hotkey"]
        hk["ctrl"] = self.hk_ctrl.isChecked()
        hk["shift"] = self.hk_shift.isChecked()
        hk["alt"] = self.hk_alt.isChecked()
        self._commit()

    def _hotkey_captured(self, kind: str, value) -> None:
        if kind != "key":
            return
        self.cfg["hotkey"]["vk"] = int(value)
        self._commit()

    # ------------------------------------------------------------ список кнопок
    def _selected_source(self) -> str:
        row = self.rule_list.currentRow()
        return SOURCES[row] if 0 <= row < len(SOURCES) else "A"

    def _refresh_rule_list(self) -> None:
        row = self.rule_list.currentRow()
        self._list_guard = True
        try:
            self.rule_list.clear()
            for src in SOURCES:
                rule = self.cfg["rules"].get(src) or {"type": "none"}
                self.rule_list.addItem(f"{short_label(src)}   →   {rule_summary(rule)}")
            self.rule_list.setCurrentRow(row if 0 <= row < len(SOURCES) else 0)
        finally:
            self._list_guard = False

    def _source_changed(self, row: int) -> None:
        if self._blocked() or not (0 <= row < len(SOURCES)):
            return
        self._load_rule_editor()

    def _rule(self) -> dict:
        return self.cfg["rules"][self._selected_source()]

    def _refresh_all(self) -> None:
        self._syncing = True
        try:
            hk = self.cfg["hotkey"]
            self.hk_ctrl.setChecked(bool(hk.get("ctrl")))
            self.hk_shift.setChecked(bool(hk.get("shift")))
            self.hk_alt.setChecked(bool(hk.get("alt")))
            self.hk_bind.set_binding("key", hk.get("vk"))
            for key, w in self._stick_widgets.items():
                sm = self.cfg["stick_mouse"][key]
                w["switch"].setChecked(bool(sm["enabled"]))
                w["dz"].setValue(round(sm["deadzone"] * 100))
                w["speed"].setValue(int(sm["max_speed"]))
                w["exp"].setValue(float(sm["exponent"]))
            row = self.rule_list.currentRow()
            self._refresh_rule_list()
            self.rule_list.setCurrentRow(row if 0 <= row < len(SOURCES) else 0)
            self._load_rule_editor()
        finally:
            self._syncing = False

    def _load_rule_editor(self) -> None:
        src = self._selected_source()
        rule = self._rule()
        typ = rule.get("type", "none")
        was_loading = self._loading
        self._loading = True
        try:
            self.rate_lbl.setText("Частота турбо, Гц" if typ in ("key", "mouse_button") else "Частота, Гц")
            self.editor_title.setText(f"{short_label(src)}  →  {rule_summary(rule)}")
            self.type_cb.setCurrentIndex(max(0, self.type_cb.findData(typ)))
            self.opt_key.setVisible(typ == "key")
            self.opt_mouse.setVisible(typ == "mouse_button")
            self.opt_wheel.setVisible(typ == "wheel")
            self.opt_macro.setVisible(typ == "macro")
            self.opt_mode.setVisible(typ in ("key", "mouse_button"))
            self.opt_rate.setVisible(typ in ("wheel", "key", "mouse_button") and
                                     (typ == "wheel" or rule.get("mode") == "turbo"))
            if typ == "key":
                self._bind.set_binding("key", rule.get("vk", 0x20))
                self.mode_cb.setCurrentIndex(max(0, self.mode_cb.findData(rule.get("mode", "hold"))))
                self.rate_spin.setValue(int(rule.get("rate_hz", 20)))
            elif typ == "mouse_button":
                self.mouse_cb.setCurrentIndex(max(0, self.mouse_cb.findData(rule.get("button", "left"))))
                self.mode_cb.setCurrentIndex(max(0, self.mode_cb.findData(rule.get("mode", "hold"))))
                self.rate_spin.setValue(int(rule.get("rate_hz", 20)))
            elif typ == "wheel":
                self.wheel_cb.setCurrentIndex(max(0, self.wheel_cb.findData(rule.get("delta", 1))))
                self.rate_spin.setValue(int(rule.get("rate_hz", 12)))
            elif typ == "macro":
                steps = rule.get("steps", [])
                self.macro_lbl.setText(f"Шагов: {len(steps)}")
            hints = {
                "none": "Кнопка ничего не делает в ПК-ремапе (геймпад при этом работает как обычно).",
                "key": "Удерживать — клавиша нажата, пока кнопка геймпада зажата. Переключатель — каждое нажатие включает/выключает "
                       "клавишу. Турбо — клавиша повторно нажимается с выбранной частотой, пока кнопка зажата.",
                "mouse_button": "Удерживать — кнопка мыши нажата, пока кнопка геймпада зажата. Переключатель — включение/выключение "
                                "по нажатию. Турбо — повторные клики с выбранной частотой.",
                "wheel": "Прокрутка колеса мыши, пока кнопка зажата: первое событие сразу, далее с выбранной частотой.",
                "macro": "Один раз при нажатии кнопки выполняет последовательность клавиш, кнопок мыши и пауз.",
            }
            self.mode_hint.setText(hints.get(typ, ""))
        finally:
            self._loading = was_loading

    # ------------------------------------------------------------ изменение правила
    def _type_changed(self, _idx: int) -> None:
        if self._blocked():
            return
        typ = self.type_cb.currentData()
        old = self._rule()
        if typ == "none":
            new = {"type": "none"}
        elif typ == "key":
            new = {"type": "key", "vk": old.get("vk", 0x20) if old.get("type") == "key" else 0x20,
                   "mode": "hold", "rate_hz": old.get("rate_hz", 20) if isinstance(old.get("rate_hz"), (int, float)) else 20}
        elif typ == "mouse_button":
            new = {"type": "mouse_button", "button": "left", "mode": "hold", "rate_hz": 20}
        elif typ == "wheel":
            new = {"type": "wheel", "delta": 1, "rate_hz": 12}
        else:
            steps = old.get("steps", []) if old.get("type") == "macro" else []
            new = {"type": "macro", "steps": steps}
        self.cfg["rules"][self._selected_source()] = new
        self._commit()
        self._load_rule_editor()

    def _param_changed(self) -> None:
        if self._blocked():
            return
        rule = self._rule()
        typ = rule.get("type")
        if typ == "key":
            kind, vk = self._bind.binding()
            if kind != "key" or not vk:
                return
            rule["vk"] = int(vk)
            rule["mode"] = self.mode_cb.currentData()
            rule["rate_hz"] = int(self.rate_spin.value())
        elif typ == "mouse_button":
            rule["button"] = self.mouse_cb.currentData()
            rule["mode"] = self.mode_cb.currentData()
            rule["rate_hz"] = int(self.rate_spin.value())
        elif typ == "wheel":
            rule["delta"] = int(self.wheel_cb.currentData())
            rule["rate_hz"] = int(self.rate_spin.value())
        self._commit()
        self._load_rule_editor()

    def _key_captured(self, kind: str, value) -> None:
        if kind != "key" or self._rule().get("type") != "key":
            return
        self._rule()["vk"] = int(value)
        self._commit()
        self._load_rule_editor()

    def _edit_macro(self) -> None:
        rule = self._rule()
        if rule.get("type") != "macro":
            return
        dlg = RemapMacroDialog(rule.get("steps", []), self)
        if dlg.exec() == QDialog.Accepted:
            rule["steps"] = dlg.result_steps()
            self._commit()
            self._load_rule_editor()

    # ------------------------------------------------------------ стики
    def _stick_changed(self, key: str, field: str, value) -> None:
        if self._blocked():
            return
        sm = self.cfg["stick_mouse"][key]
        sm[field] = value
        self.cfg = normalize_config(self.cfg)
        self.window.save_remap_cfg(self.cfg)
