"""Страница «Макросы»: 4 макроса на профиль, редактор шагов и запись с геймпада."""
from __future__ import annotations

import copy
import re
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QListWidget, QMessageBox, QPushButton, QSpinBox, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from ... import config, macros
from ..labels import button_label, func_label
from ..theme import ACCENT, GREEN, MUTED, RED
from ..widgets import Card, divider, hint
from .base import BasePage

TRIGGER_ORDER = ["P1", "P2", "P3", "P4", "P5", "A", "B", "X", "Y", "Up", "Down", "Left", "Right", "LB", "RB", "LT",
                 "RT", "L3", "R3", "Select", "Start", "Menu"]
assert set(TRIGGER_ORDER) == set(macros.TRIGGERS)
TRIGGER_CODES = {name: code for code, name in config.KEYCODES.items() if name in macros.TRIGGERS}


def _axis_byte(v: float) -> int:
    """-1..1 -> 0..255 с мёртвой зоной 0.08 и шагом 4 (меньше дребезга при записи)."""
    if abs(v) < 0.08:
        return 127
    q = int(round(max(0.0, min(255.0, 127 + v * 127)) / 4.0)) * 4
    return max(0, min(252, q))


def _step_from_live(state) -> dict:
    """Снимок текущего состояния XInput как шаг макроса (стик Y: 0 — вверх, 255 — вниз)."""
    ls = [_axis_byte(state.ls[0]), max(0, min(255, 254 - _axis_byte(state.ls[1])))]
    rs = [_axis_byte(state.rs[0]), max(0, min(255, 254 - _axis_byte(state.rs[1])))]
    pressed = state.pressed()
    buttons = [b for b in macros.STEP_BUTTONS if b in pressed]
    return {"ms": 0, "buttons": buttons, "ls": ls, "rs": rs}


class MacrosPage(BasePage):
    needs_live = True

    def __init__(self, window):
        self.sel = 0
        self.dirty = False
        self.recording = False
        self.cache: dict[tuple[int, int], tuple] = {}
        self._last_slot: int | None = None
        self._form_loading = False
        self._list_loading = False
        self._pending_entry: dict | None = None
        self._rec_steps: list[dict] = []
        self._rec_cur: dict | None = None
        self._rec_cur_sig = None
        self._rec_start = 0.0
        super().__init__(window, "Макросы",
                         "До 4 макросов в каждом профиле. Шаги хранятся во флеш-памяти геймпада; кнопка запуска и параметры — в профиле.")

    # ------------------------------------------------------------ построение
    def build(self) -> None:
        top = Card(margins=(18, 14, 18, 14), spacing=6)
        self.slot_lbl = QLabel("")
        self.slot_lbl.setObjectName("cardTitle")
        top.body.addWidget(self.slot_lbl)
        top.body.addWidget(hint(
            "Макрос проигрывается при нажатии кнопки запуска: шаги идут по порядку, у каждого своя длительность в мс. "
            "Кнопки LT/RT в шаге нажимаются полностью. Запись с геймпада работает в режиме Windows/XInput."))
        self.body.addWidget(top)

        row = QHBoxLayout()
        row.setSpacing(16)

        # слева — список макросов
        left = Card(spacing=8)
        left.add_title("Макросы профиля")
        self.list = QListWidget()
        self.list.setMinimumWidth(240)
        self.list.setMaximumWidth(280)
        self.list.setSpacing(3)
        for i in range(4):
            self.list.addItem(f"Макрос {i + 1}")
        self.list.setMinimumHeight(220)
        self.list.currentRowChanged.connect(self._select_macro)
        left.body.addWidget(self.list)
        self.list_status = hint("")
        left.body.addWidget(self.list_status)
        left.body.addStretch(1)
        row.addWidget(left, 0)

        # справа — редактор
        right = Card(spacing=10)
        right.add_title("Настройки макроса")
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        grid.addWidget(QLabel("Имя"), 0, 0)
        self.name_edit = QLineEdit()
        self.name_edit.setMaxLength(16)
        self.name_edit.setPlaceholderText("Например, «Комбо»")
        grid.addWidget(self.name_edit, 0, 1)
        grid.addWidget(QLabel("Кнопка запуска"), 0, 2)
        self.trigger_cb = QComboBox()
        for t in TRIGGER_ORDER:
            self.trigger_cb.addItem(func_label(t) if t in ("P1", "P2", "P3", "P4", "P5") else t, t)
        grid.addWidget(self.trigger_cb, 0, 3)
        grid.addWidget(QLabel("Повторы"), 1, 0)
        cyc = QHBoxLayout()
        cyc.setSpacing(10)
        self.cycles_spin = QSpinBox()
        self.cycles_spin.setRange(1, 9999)
        self.cycles_spin.setValue(1)
        self.loop_cb = QCheckBox("Бесконечно (до повторного нажатия)")
        cyc.addWidget(self.cycles_spin)
        cyc.addWidget(self.loop_cb)
        cyc.addStretch(1)
        grid.addLayout(cyc, 1, 1, 1, 3)
        grid.addWidget(QLabel("Интервал между циклами, мс"), 2, 0)
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(0, 60000)
        self.interval_spin.setSingleStep(50)
        self.interval_spin.setValue(0)
        grid.addWidget(self.interval_spin, 2, 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        right.body.addLayout(grid)

        right.body.addWidget(divider())
        steps_head = QHBoxLayout()
        sl = QLabel("Шаги")
        sl.setObjectName("cardTitle")
        steps_head.addWidget(sl)
        steps_head.addStretch(1)
        self.record_state = QLabel("")
        self.record_state.setObjectName("hint")
        steps_head.addWidget(self.record_state)
        right.body.addLayout(steps_head)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["№", "мс", "Кнопки", "Левый стик (X, Y)", "Правый стик (X, Y)"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setMinimumHeight(210)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        hh.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.itemChanged.connect(self._table_changed)
        right.body.addWidget(self.table)
        right.body.addWidget(hint(
            "Кнопки в шаге — через «+» (например «A + Up» или «B»), пусто — без кнопок. Стики: X, Y (0–255; 127 — центр; "
            "для Y 0 — вверх, 255 — вниз). Длительность — от 0 до 65535 мс."))

        btns = QHBoxLayout()
        btns.setSpacing(8)
        self.add_btn = QPushButton("Добавить шаг")
        self.del_btn = QPushButton("Удалить шаг")
        self.up_btn = QPushButton("Выше")
        self.down_btn = QPushButton("Ниже")
        self.clear_btn = QPushButton("Очистить")
        self.add_btn.clicked.connect(self._add_step)
        self.del_btn.clicked.connect(self._delete_step)
        self.up_btn.clicked.connect(lambda: self._move_step(-1))
        self.down_btn.clicked.connect(lambda: self._move_step(1))
        self.clear_btn.clicked.connect(self._clear_steps)
        for b in (self.add_btn, self.del_btn, self.up_btn, self.down_btn, self.clear_btn):
            btns.addWidget(b)
        btns.addStretch(1)
        right.body.addLayout(btns)

        rec_row = QHBoxLayout()
        rec_row.setSpacing(10)
        self.record_btn = QPushButton("● Записать с геймпада")
        self.record_btn.setCheckable(True)
        self.record_btn.clicked.connect(self._record_clicked)
        rec_row.addWidget(self.record_btn)
        rhint = hint("Нажмите, затем нажимайте кнопки и двигайте стики — каждый переход станет шагом.", False)
        rhint.setMinimumWidth(160)
        rec_row.addWidget(rhint, 1)
        right.body.addLayout(rec_row)

        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        right.body.addWidget(self.msg)

        save_row = QHBoxLayout()
        save_row.setSpacing(10)
        self.save_btn = QPushButton("Сохранить в геймпад")
        self.save_btn.setProperty("primary", True)
        self.save_btn.clicked.connect(self._save)
        self.delete_macro_btn = QPushButton("Удалить макрос")
        self.delete_macro_btn.setProperty("danger", True)
        self.delete_macro_btn.clicked.connect(self._delete_macro)
        save_row.addWidget(self.save_btn)
        save_row.addWidget(self.delete_macro_btn)
        save_row.addStretch(1)
        right.body.addLayout(save_row)
        row.addWidget(right, 1)
        self.body.addLayout(row)
        self.body.addStretch(1)

        # сигналы формы
        self.name_edit.textEdited.connect(lambda _t: self._form_changed())
        self.trigger_cb.currentIndexChanged.connect(lambda _i: self._form_changed())
        self.loop_cb.toggled.connect(self._loop_toggled)
        self.cycles_spin.valueChanged.connect(lambda _v: self._form_changed())
        self.interval_spin.valueChanged.connect(lambda _v: self._form_changed())

    # ------------------------------------------------------------ утилиты
    def _slot(self) -> int:
        return self.window.edit_slot

    def _rec(self, slot: int | None = None, macro: int | None = None) -> dict:
        s = self._slot() if slot is None else slot
        i = self.sel if macro is None else macro
        return self.doc["slots"][s]["macros"]["records"][i]

    @staticmethod
    def _sig(rec: dict) -> tuple:
        return (rec["max_steps"], rec["name"], rec["key_map"], rec["cycles_num"], rec["interval_ms"])

    def _rec_exists(self) -> bool:
        if self.doc is None:
            return False
        return bool(self._rec()["max_steps"])

    def _trigger_of(self, rec: dict) -> str | None:
        try:
            km = int(rec["key_map"], 16)
        except (TypeError, ValueError):
            return None
        name = config.KEYCODES.get(km)
        return name if name in macros.TRIGGERS else None

    def _default_trigger(self) -> str:
        used = set()
        for s, i, r in (macros.present(self.doc) if self.doc else []):
            if s == self._slot() and i != self.sel:
                try:
                    used.add(int(r["key_map"], 16))
                except (TypeError, ValueError):
                    pass
        for t in TRIGGER_ORDER:
            if TRIGGER_CODES.get(t) not in used:
                return t
        return "P1"

    # ------------------------------------------------------------ список макросов
    def _update_list(self) -> None:
        self._list_loading = True
        try:
            for i in range(4):
                if self.doc is None:
                    text = f"Макрос {i + 1}\n—"
                else:
                    rec = self._rec(macro=i)
                    if rec["max_steps"]:
                        trig = self._trigger_of(rec) or "?"
                        cyc = "цикл" if rec["cycles_num"] == macros.LOOP else f"×{rec['cycles_num']}"
                        nm = re.sub(r"\s+", " ", rec["name"]).strip()
                        title = f"Макрос {i + 1}" + (f" · {nm}" if nm else "")
                        text = f"{title}\n{rec['max_steps']} шаг. · {func_label(trig)} · {cyc}"
                    else:
                        text = f"Макрос {i + 1}\n— не задан —"
                item = self.list.item(i)
                item.setText(text)
                item.setData(Qt.UserRole, i)
            self.list.setCurrentRow(self.sel)
        finally:
            self._list_loading = False
        name = "—"
        if self.doc is not None:
            slot = self.doc["slots"][self._slot()]
            name = slot["name"] or f"Профиль {self._slot() + 1}"
            if slot["flag"] != "enabled":
                name += " (ещё не создан — сохранение макроса создаст его)"
        self.slot_lbl.setText(f"Профиль для макросов: {self._slot() + 1} · {name}")

    # ------------------------------------------------------------ выбор макроса
    def _select_macro(self, row: int) -> None:
        if self._list_loading or row < 0 or row == self.sel:
            return
        if self.recording:
            self._stop_recording()
        if self.dirty:
            ans = QMessageBox.question(self, "Несохранённые изменения",
                                       "Изменения текущего макроса не сохранены. Перейти к другому макросу и потерять их?",
                                       QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if ans != QMessageBox.Yes:
                self._list_loading = True
                self.list.setCurrentRow(self.sel)
                self._list_loading = False
                return
            self.dirty = False
        self.sel = row
        self._set_msg("")
        self.record_state.setText("")
        self._load_current()

    def _load_current(self, force: bool = False) -> None:
        if self.doc is None:
            return
        slot, sel = self._slot(), self.sel
        rec = self._rec()
        key = (slot, sel)
        if not rec["max_steps"]:
            if not self.dirty or force:
                self.cache[key] = (None, [])
                self._fill_form(rec, [])
            return
        sig = self._sig(rec)
        cached = self.cache.get(key)
        if not force and cached is not None:
            if cached[1] is not None and cached[0] == sig:
                if not self.dirty:
                    self._fill_form(rec, cached[1])
                return
            if cached[1] is None and cached[0] == sig:
                return      # чтение уже запрошено
        self.cache[key] = (sig, None)
        self.record_state.setText("Чтение шагов из геймпада…")
        self._form_loading = True
        try:
            self._set_form_enabled(False)
        finally:
            self._form_loading = False
        self.window.req.readMacro.emit(slot, sel)

    # ------------------------------------------------------------ форма
    def _set_form_enabled(self, on: bool) -> None:
        for w in (self.name_edit, self.trigger_cb, self.cycles_spin, self.loop_cb, self.interval_spin, self.table,
                  self.add_btn, self.del_btn, self.up_btn, self.down_btn, self.clear_btn):
            w.setEnabled(on)

    def _fill_form(self, rec: dict, steps: list[dict]) -> None:
        self._form_loading = True
        try:
            self.name_edit.setText(rec.get("name") or "")
            trig = self._trigger_of(rec) or self._default_trigger()
            idx = self.trigger_cb.findData(trig)
            self.trigger_cb.setCurrentIndex(idx if idx >= 0 else 0)
            loops = rec.get("cycles_num") == macros.LOOP
            self.loop_cb.setChecked(loops)
            cyc = rec.get("cycles_num")
            self.cycles_spin.setValue(cyc if isinstance(cyc, int) and 1 <= cyc <= 9999 else 1)
            self.cycles_spin.setEnabled(not loops)
            interval = rec.get("interval_ms")
            self.interval_spin.setValue(interval if isinstance(interval, int) and 0 <= interval <= 60000 else 0)
            self._set_table_steps(steps)
            self.dirty = False
            self.record_state.setText(f"Шагов: {len(steps)}" if steps else "")
            self.msg.setText("")
        finally:
            self._form_loading = False
        self._load_error = False
        self._set_form_enabled(True)
        self.cycles_spin.setEnabled(not loops)
        self._update_controls()

    def _set_table_steps(self, steps: list[dict]) -> None:
        was = self._form_loading
        self._form_loading = True
        try:
            self.table.setRowCount(0)
            self.table.setRowCount(len(steps))
            for r, st in enumerate(steps):
                self._fill_row(r, st)
        finally:
            self._form_loading = was

    def _fill_row(self, r: int, st: dict) -> None:
        idx = QTableWidgetItem(str(r + 1))
        idx.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        idx.setTextAlignment(Qt.AlignCenter)
        self.table.setItem(r, 0, idx)
        btns = " + ".join(st.get("buttons", []))
        ls = st.get("ls", [127, 127])
        rs = st.get("rs", [127, 127])
        vals = [str(st.get("ms", 50)), btns, f"{ls[0]}, {ls[1]}", f"{rs[0]}, {rs[1]}"]
        for c, val in enumerate(vals, start=1):
            self.table.setItem(r, c, QTableWidgetItem(val))

    def _renumber(self) -> None:
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            if it is not None:
                it.setText(str(r + 1))

    def _read_row(self, r: int) -> list[str]:
        return [(self.table.item(r, c).text() if self.table.item(r, c) else "").strip() for c in range(1, 5)]

    def _parse_table(self) -> list[dict]:
        steps: list[dict] = []
        for r in range(self.table.rowCount()):
            txt = self._read_row(r)
            try:
                ms = int(txt[0])
            except ValueError:
                raise ValueError(f"Шаг {r + 1}: длительность должна быть целым числом от 0 до 65535 мс")
            if not 0 <= ms <= 65535:
                raise ValueError(f"Шаг {r + 1}: длительность должна быть от 0 до 65535 мс")
            names: list[str] = []
            for tok in re.split(r"[\s+,;]+", txt[1]):
                if not tok:
                    continue
                match = next((b for b in macros.STEP_BUTTONS if b.lower() == tok.lower()), None)
                if match is None:
                    raise ValueError(f"Шаг {r + 1}: неизвестная кнопка «{tok}». Допустимы: {', '.join(macros.STEP_BUTTONS)}")
                if match not in names:
                    names.append(match)

            def pair(s: str, what: str) -> list[int]:
                nums = re.findall(r"-?\d+", s)
                if len(nums) != 2:
                    raise ValueError(f"Шаг {r + 1}: {what} — два числа 0–255 через запятую, например «127, 127»")
                x, y = int(nums[0]), int(nums[1])
                if not (0 <= x <= 255 and 0 <= y <= 255):
                    raise ValueError(f"Шаг {r + 1}: {what} — числа от 0 до 255")
                return [x, y]

            steps.append({"ms": ms, "buttons": names, "ls": pair(txt[2], "левый стик"),
                          "rs": pair(txt[3], "правый стик")})
        if len(steps) > macros.APP_MAX_STEPS:
            raise ValueError(f"Не больше {macros.APP_MAX_STEPS} шагов")
        return steps

    def _form_changed(self) -> None:
        if self._form_loading or self.recording:
            return
        if not self.dirty:
            self.dirty = True
            self._update_controls()

    def _table_changed(self, _item) -> None:
        if self._form_loading or self.recording:
            return
        self._renumber()
        self._form_changed()

    def _loop_toggled(self, checked: bool) -> None:
        self.cycles_spin.setEnabled(not checked)
        self._form_changed()

    # ------------------------------------------------------------ шаги: кнопки
    def _add_step(self) -> None:
        if self._form_loading or self.recording:
            return
        r = self.table.rowCount()
        self._form_loading = True
        try:
            self.table.insertRow(r)
            self._fill_row(r, {"ms": 50, "buttons": [], "ls": [127, 127], "rs": [127, 127]})
            self.table.selectRow(r)
        finally:
            self._form_loading = False
        self._form_changed()

    def _delete_step(self) -> None:
        if self.recording:
            return
        r = self.table.currentRow()
        if r < 0:
            r = self.table.rowCount() - 1
        if r < 0:
            return
        self._form_loading = True
        try:
            self.table.removeRow(r)
            self._renumber()
        finally:
            self._form_loading = False
        self._form_changed()

    def _move_step(self, delta: int) -> None:
        if self.recording:
            return
        r = self.table.currentRow()
        to = r + delta
        if r < 0 or not (0 <= to < self.table.rowCount()):
            return
        a, b = self._read_row(r), self._read_row(to)
        self._form_loading = True
        try:
            self._write_row(r, b)
            self._write_row(to, a)
            self.table.selectRow(to)
        finally:
            self._form_loading = False
        self._form_changed()

    def _write_row(self, r: int, txt: list[str]) -> None:
        for c, val in enumerate(txt, start=1):
            it = self.table.item(r, c)
            if it is None:
                it = QTableWidgetItem()
                self.table.setItem(r, c, it)
            it.setText(val)

    def _clear_steps(self) -> None:
        if self.recording or self.table.rowCount() == 0:
            return
        ans = QMessageBox.question(self, "Очистить шаги?", "Удалить все шаги из редактора? Изменение попадёт в геймпад только после сохранения.",
                                   QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if ans != QMessageBox.Yes:
            return
        self._form_loading = True
        try:
            self.table.setRowCount(0)
        finally:
            self._form_loading = False
        self._form_changed()

    # ------------------------------------------------------------ запись с геймпада
    def _record_clicked(self) -> None:
        if self.recording:
            self._stop_recording()
        else:
            self._start_recording()

    def _start_recording(self) -> None:
        if not self.connected or self.doc is None or self._load_error:
            self.record_btn.setChecked(False)
            return
        self.recording = True
        self._rec_steps = []
        self._rec_cur = None
        self._rec_cur_sig = None
        self._rec_start = time.monotonic()
        self.record_btn.setChecked(True)
        self.record_btn.setText("■ Остановить запись")
        self.record_state.setText("Запись… нажимайте кнопки и двигайте стики")
        self._set_msg("")
        self._update_controls()

    def _stop_recording(self) -> None:
        if not self.recording:
            return
        now = time.monotonic()
        if self._rec_cur is not None:
            dur = max(10, min(65535, int(round((now - self._rec_start) * 1000))))
            self._rec_steps.append(dict(self._rec_cur, ms=dur))
            self._rec_cur = None
        self.recording = False
        self.record_btn.setChecked(False)
        self.record_btn.setText("● Записать с геймпада")
        steps = self._rec_steps[:macros.APP_MAX_STEPS]
        self._rec_steps = []
        if steps:
            self._set_table_steps(steps)
            self.dirty = True
            self.record_state.setText(f"Шагов: {len(steps)}")
            self._set_msg(f"Записано шагов: {len(steps)}. Проверьте шаги и нажмите «Сохранить в геймпад».", GREEN)
        else:
            self.record_state.setText("")
            self._set_msg("Ничего не записано: нажимайте кнопки или двигайте стики во время записи.", MUTED)
        self._update_controls()

    def on_live(self, state) -> None:
        if not self.recording:
            return
        now = time.monotonic()
        if not state.connected:
            self._stop_recording()
            self._set_msg("XInput-геймпад не найден — запись остановлена.", RED)
            return
        step = _step_from_live(state)
        sig = (tuple(step["buttons"]), tuple(step["ls"]), tuple(step["rs"]))
        if self._rec_cur is None:
            self._rec_cur = step
            self._rec_cur_sig = sig
            self._rec_start = now
            return
        if sig == self._rec_cur_sig:
            self.record_state.setText(f"Запись… шагов: {len(self._rec_steps)} · {int((now - self._rec_start) * 1000)} мс")
            return
        dur = max(10, min(65535, int(round((now - self._rec_start) * 1000))))
        self._rec_steps.append(dict(self._rec_cur, ms=dur))
        self._rec_cur = step
        self._rec_cur_sig = sig
        self._rec_start = now
        self.record_state.setText(f"Запись… шагов: {len(self._rec_steps)}")
        if len(self._rec_steps) >= macros.APP_MAX_STEPS:
            self._stop_recording()
            self._set_msg(f"Достигнут предел {macros.APP_MAX_STEPS} шагов — запись остановлена и перенесена в таблицу.", GREEN)

    def on_hide(self) -> None:
        if self.recording:
            self._stop_recording()

    # ------------------------------------------------------------ сохранение / удаление
    def _collect_entry(self) -> dict:
        name = self.name_edit.text().strip()[:16]
        trigger = self.trigger_cb.currentData()
        cycles = "loop" if self.loop_cb.isChecked() else int(self.cycles_spin.value())
        interval = int(self.interval_spin.value())
        steps = self._parse_table()
        return {"slot": self._slot(), "macro": self.sel, "name": name, "trigger": trigger, "cycles": cycles,
                "interval_ms": interval, "steps": steps}

    def _save(self) -> None:
        if self.doc is None or not self.connected or self.recording:
            return
        if self._load_error:
            self._set_msg("Шаги этого макроса не удалось прочитать с геймпада — сохранение отключено, чтобы не потерять их.", RED)
            return
        try:
            entry = self._collect_entry()
            if not entry["steps"]:
                raise ValueError("Нет шагов. Добавьте шаги или запишите с геймпада; чтобы удалить макрос, нажмите «Удалить макрос».")
            test_doc = copy.deepcopy(self.doc)
            if test_doc["slots"][entry["slot"]]["flag"] != "enabled":
                config.default_slot(test_doc, entry["slot"], f"Профиль {entry['slot'] + 1}")
            macros.plan(test_doc, [entry])
        except ValueError as err:
            self._set_msg(str(err), RED)
            return
        self._pending_entry = entry
        self._set_msg("Запись макроса в геймпад…", MUTED)
        self._update_controls()
        self.window.req.applyMacro.emit(entry)

    def _delete_macro(self) -> None:
        if self.doc is None or not self.connected or self.recording:
            return
        if not self._rec_exists():
            return
        ans = QMessageBox.question(self, "Удалить макрос?",
                                   f"Удалить макрос {self.sel + 1} из профиля {self._slot() + 1}? Его шаги будут стёрты из памяти геймпада.",
                                   QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if ans != QMessageBox.Yes:
            return
        self._pending_entry = {"slot": self._slot(), "macro": self.sel, "steps": [], "_delete": True}
        self._set_msg("Удаление макроса…", MUTED)
        self._update_controls()
        self.window.req.applyMacro.emit({"slot": self._slot(), "macro": self.sel, "steps": []})

    def on_macro_applied(self, ok: bool, msg: str) -> None:
        entry = self._pending_entry
        self._pending_entry = None
        if entry is not None and ok:
            slot, macro = entry["slot"], entry["macro"]
            key = (slot, macro)
            if entry.get("_delete") or not entry.get("steps"):
                self.cache[key] = (None, [])
                if self.doc is not None and slot < 3:
                    self._fill_form(self._rec(slot, macro), [])
                self._set_msg(msg or "Макрос удалён", GREEN)
            else:
                rec = self._rec(slot, macro) if self.doc is not None else None
                sig = self._sig(rec) if rec else None
                self.cache[key] = (sig, entry["steps"])
                self.dirty = False
                self.record_state.setText(f"Шагов: {len(entry['steps'])}")
                self._set_msg(msg or "Макрос записан в геймпад", GREEN)
        else:
            self._set_msg(msg or "Не удалось сохранить макрос", RED)
        self._update_controls()

    # ------------------------------------------------------------ обновление / состояние
    def on_macro_read(self, slot: int, macro: int, ok: bool, steps, err: str) -> None:
        key = (slot, macro)
        is_current = self.doc is not None and slot == self._slot() and macro == self.sel
        if ok:
            sig = self._sig(self.doc["slots"][slot]["macros"]["records"][macro]) if self.doc is not None and slot < 3 else None
            self.cache[key] = (sig, list(steps or []))
            if is_current and not self.dirty and not self.recording:
                self._fill_form(self._rec(), list(steps or []))
        else:
            self.cache.pop(key, None)
            if is_current:
                self._load_error = True
                self.record_state.setText("Шаги не прочитаны")
                self._set_msg(f"Не удалось прочитать шаги макроса: {err}", RED)
                self._set_form_enabled(False)
                self._update_controls()

    def _update_controls(self) -> None:
        on = self.connected and not self.recording and not self._form_loading
        self.list.setEnabled(self.connected and not self.recording)
        self.record_btn.setEnabled(self.connected and self.doc is not None)
        self.record_btn.setText("■ Остановить запись" if self.recording else "● Записать с геймпада")
        editable = on and not getattr(self, "_load_error", False)
        self.save_btn.setEnabled(editable and self.dirty and self.table.rowCount() > 0)
        self.delete_macro_btn.setEnabled(on and self._rec_exists())

    def _set_msg(self, text: str, color: str = MUTED) -> None:
        self.msg.setText(text)
        self.msg.setStyleSheet(f"color: {color};")

    def connection_changed(self) -> None:
        if not self.connected and self.recording:
            self.recording = False
            self.record_btn.setChecked(False)
            self.record_btn.setText("● Записать с геймпада")
            self._set_msg("Связь с геймпадом потеряна — запись остановлена.", RED)
        if not self.connected:
            self._set_form_enabled(False)
        self._update_controls()
        self.refresh()

    def refresh(self) -> None:
        if self.doc is None:
            return
        slot = self._slot()
        if slot != self._last_slot:
            if self.recording:
                self._stop_recording()
            self._last_slot = slot
            self.dirty = False
            self._load_error = False
            self._set_msg("")
        self._update_list()
        if not self.dirty and not self.recording:
            self._load_current()
        self._update_controls()
