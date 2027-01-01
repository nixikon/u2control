"""Страница «Обзор» и страница «Профили»."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QProgressBar, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)

from ... import config, lighting
from ...live import infer_extra_active
from ..icons import icon as nav_icon
from ..gamepad_widget import GamepadWidget
from ..labels import (THEME_LABELS, button_label, edition_label, firmware_label, func_label, led_preview)
from ..theme import ACCENT, GREEN, MUTED, RED, YELLOW
from ..widgets import Card, Pill, divider, hint
from .base import BasePage

MODE_LABELS = {0: "Switch", 1: "Android", 3: "Windows / XInput"}

TILES = [
    ("Кнопки и назначения", "buttons", "buttons"),
    ("Подсветка", "light", "leds"),
    ("Стики и триггеры", "sticks", "sticks"),
    ("Макросы", "macros", "macros"),
    ("Профили", "profiles", "profiles"),
    ("ПК-ремап", "remap", "remap"),
]


def _kv_grid(pairs) -> QGridLayout:
    grid = QGridLayout()
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(14)
    grid.setVerticalSpacing(8)
    grid.setColumnStretch(1, 1)
    for row, (key, val) in enumerate(pairs):
        k = QLabel(key)
        k.setObjectName("hint")
        grid.addWidget(k, row, 0, Qt.AlignLeft | Qt.AlignVCenter)
        if isinstance(val, QWidget):
            grid.addWidget(val, row, 1, Qt.AlignLeft | Qt.AlignVCenter)
        else:
            v = QLabel(str(val))
            v.setObjectName("value")
            v.setWordWrap(True)
            grid.addWidget(v, row, 1, Qt.AlignLeft | Qt.AlignVCenter)
    return grid


class HomePage(BasePage):
    needs_live = True

    def __init__(self, window):
        super().__init__(window, "Обзор",
                         "8BitDo Ultimate 2 Wireless: состояние геймпада, живой тестер и быстрый переход к разделам.")

    def build(self) -> None:
        row = QHBoxLayout()
        row.setSpacing(16)
        # --- левая колонка: фото геймпада с живой подсветкой
        card = Card(margins=(12, 12, 12, 8), spacing=4)
        self.pad = GamepadWidget(interactive=False)
        self.pad.setMinimumHeight(400)
        self.live_hint = hint("Нажимайте кнопки и двигайте стики — на схеме видно, что нажато сейчас. "
                              "Дополнительные кнопки (PR, PL, L4, R4) подсвечиваются, когда срабатывает их функция.", True)
        self.live_hint.setAlignment(Qt.AlignCenter)
        card.body.addWidget(self.pad, 1)
        card.body.addWidget(self.live_hint)
        row.addWidget(card, 5)

        # --- правая колонка: состояние и разделы
        col = QVBoxLayout()
        col.setSpacing(14)

        state = Card(margins=(18, 14, 18, 14), spacing=8)
        state.add_title("Устройство")
        self.conn_pill = Pill("Нет связи", RED)
        self.battery_lbl = QLabel("—")
        self.battery_lbl.setObjectName("bigValue")
        self.battery_bar = QProgressBar()
        self.battery_bar.setRange(0, 100)
        self.battery_bar.setFixedHeight(8)
        self.battery_bar.setTextVisible(False)
        bat_box = QVBoxLayout()
        bat_box.setSpacing(4)
        bat_box.addWidget(self.battery_lbl)
        bat_box.addWidget(self.battery_bar)
        bat_wrap = QWidget()
        bat_wrap.setLayout(bat_box)
        bat_wrap.setMinimumWidth(130)
        self.state_grid = _kv_grid([
            ("Соединение", self.conn_pill),
            ("Заряд", bat_wrap),
            ("Прошивка геймпада", "—"),
            ("Прошивка донгла", "—"),
            ("Редакция", "—"),
            ("Активный профиль", "—"),
            ("Тема подсветки", "—"),
            ("Режим", "—"),
        ])
        state.body.addLayout(self.state_grid)
        col.addWidget(state)

        tiles = Card(margins=(18, 14, 18, 14), spacing=8)
        tiles.add_title("Разделы")
        tg = QGridLayout()
        tg.setHorizontalSpacing(8)
        tg.setVerticalSpacing(8)
        for i, (title, icon_name, key) in enumerate(TILES):
            btn = QPushButton(" " + title)
            btn.setObjectName("tile")
            btn.setIcon(nav_icon(icon_name, "#c3cbdd", 18))
            btn.setIconSize(QSize(18, 18))
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=key: self.window.navigate(k))
            tg.addWidget(btn, i // 2, i % 2)
        tiles.body.addLayout(tg)
        act = QHBoxLayout()
        act.setSpacing(8)
        b1 = QPushButton("Перечитать с геймпада")
        b1.clicked.connect(lambda: self.window.req.refresh.emit())
        b2 = QPushButton("Резервная копия")
        b2.clicked.connect(lambda: self.window.req.makeBackup.emit(""))
        act.addWidget(b1)
        act.addWidget(b2)
        tiles.body.addLayout(act)
        col.addWidget(tiles)
        col.addStretch(1)

        row.addLayout(col, 5)
        self.body.addLayout(row)
        self.body.addStretch(1)

    # ------------------------------------------------------------ обновление
    def _set_state_value(self, row: int, value) -> None:
        item = self.state_grid.itemAtPosition(row, 1)
        if item is None:
            return
        w = item.widget()
        if w is not None and not isinstance(value, QWidget):
            if isinstance(w, QLabel):
                w.setText(str(value))
                return
        new = value if isinstance(value, QWidget) else QLabel(str(value))
        if not isinstance(value, QWidget):
            new.setObjectName("value")
            new.setWordWrap(True)
        self.state_grid.replaceWidget(w, new)
        if w is not None:
            w.hide()
            w.setParent(None)
            w.deleteLater()

    def connection_changed(self) -> None:
        self.status = self.window.status_data
        self.refresh()

    def on_info(self, status: dict) -> None:
        self.status = status
        self.refresh()

    def refresh(self) -> None:
        st = self.window.status_data
        connected = self.window.connected
        self.conn_pill = Pill("Подключён" if connected else "Нет связи", GREEN if connected else RED)
        self._set_state_value(0, self.conn_pill)
        battery = st.get("battery")
        if connected and isinstance(battery, int) and 0 <= battery <= 100:
            self.battery_lbl.setText(f"{battery}%")
            self.battery_bar.setValue(battery)
            col = GREEN if battery > 40 else (YELLOW if battery > 15 else RED)
            self.battery_bar.setStyleSheet(f"QProgressBar::chunk {{ background: {col}; border-radius: 4px; }}")
        else:
            self.battery_lbl.setText("—")
            self.battery_bar.setValue(0)
        self._set_state_value(2, firmware_label(st.get("firmware")) if connected else "—")
        info = st.get("info") or {}
        self._set_state_value(3, firmware_label(info.get("firmware")) if connected else "—")
        self._set_state_value(4, edition_label(st.get("edition")) if connected else "—")
        if self.doc:
            cur = self.doc.get("cur_slot", 3)
            if cur in (0, 1, 2) and self.doc["slots"][cur]["flag"] == "enabled":
                nm = self.doc["slots"][cur]["name"] or f"Профиль {cur + 1}"
                active_txt = f"{cur + 1} · {nm}"
                led_slot = self.doc["slots"][cur]
            else:
                active_txt = "Стандартный (без профиля)" if cur == 3 else f"Слот {cur + 1} (не создан)"
                led_slot, _ = self.window.slot_data()
            self._set_state_value(5, active_txt)
            theme = self.window.theme_value
            theme_text = THEME_LABELS.get(theme, "—")
            if theme == 4:
                leds_page = self.window.pages.get("leds")
                if leds_page is not None and getattr(leds_page, "effect_enabled", False):
                    title = lighting.EFFECT_TITLES.get(leds_page.effect_cfg.get("effect"), "")
                    if title:
                        theme_text = f"Эффект «{title}»"
            self._set_state_value(6, theme_text)
            self._set_state_value(7, MODE_LABELS.get(self.doc.get("gamepad_mode"), str(self.doc.get("gamepad_mode"))))
            self.pad.set_led_colors(led_preview(led_slot, theme))
            self.pad.lilac = (st.get("edition") == 3)
        else:
            for r, txt in ((5, "—"), (6, "—"), (7, "—")):
                self._set_state_value(r, txt)
            self.pad.set_led_colors(None)
        if not connected:
            self.pad.set_pressed(set())
            self.pad.set_tilts((0, 0), (0, 0))
            self.pad.set_trigger_levels(0, 0)
            self.pad.set_extra_active(set())
        self.pad.update()

    def on_live(self, state) -> None:
        if state.connected:
            self.pad.set_pressed(state.pressed())
            self.pad.set_tilts(state.ls, state.rs)
            self.pad.set_trigger_levels(state.lt, state.rt)
        else:
            self.pad.set_pressed(set())
            self.pad.set_tilts((0, 0), (0, 0))
            self.pad.set_trigger_levels(0, 0)
        self.pad.set_extra_active(infer_extra_active(self.window.active_mapping(), state))


class ProfilesPage(BasePage):
    def __init__(self, window):
        super().__init__(window, "Профили",
                         "Три встроенных профиля в памяти геймпада. Активный профиль переключается кнопкой профиля на геймпаде "
                         "или кнопкой «Сделать активным».")

    def build(self) -> None:
        self.cards: list[dict] = []
        row = QHBoxLayout()
        row.setSpacing(14)
        for n in range(3):
            card = Card()
            title_row = QHBoxLayout()
            t = QLabel(f"Профиль {n + 1}")
            t.setObjectName("cardTitle")
            self._set_title_font(t)
            pill = Pill("Не создан", MUTED)
            title_row.addWidget(t)
            title_row.addStretch(1)
            title_row.addWidget(pill)
            card.body.addLayout(title_row)
            name = QLineEdit()
            name.setMaxLength(16)
            name.setPlaceholderText(f"Профиль {n + 1}")
            card.body.addWidget(name)
            info = QLabel("")
            info.setObjectName("hint")
            info.setWordWrap(True)
            card.body.addWidget(info)
            card.body.addWidget(divider())
            activate_btn = QPushButton("Сделать активным")
            activate_btn.setProperty("primary", True)
            activate_btn.setToolTip("Переключить геймпад на этот профиль (запишется в память геймпада)")
            activate_btn.clicked.connect(lambda _=False, n=n: self.window.req.setActiveSlot.emit(n))
            card.body.addWidget(activate_btn)
            btn_row = QHBoxLayout()
            edit_btn = QPushButton("Редактировать")
            create_btn = QPushButton("Создать профиль")
            create_btn.setProperty("primary", True)
            delete_btn = QPushButton("Удалить")
            delete_btn.setProperty("danger", True)
            btn_row.addWidget(edit_btn)
            btn_row.addWidget(create_btn)
            btn_row.addWidget(delete_btn)
            card.body.addLayout(btn_row)
            card.body.addStretch(1)
            row.addWidget(card, 1)

            w = {"card": card, "pill": pill, "name": name, "info": info, "edit": edit_btn,
                 "create": create_btn, "delete": delete_btn, "activate": activate_btn, "n": n, "loading": False}
            self.cards.append(w)
            name.editingFinished.connect(lambda n=n: self._rename(n))
            edit_btn.clicked.connect(lambda _=False, n=n: self._edit(n))
            create_btn.clicked.connect(lambda _=False, n=n: self._create(n))
            delete_btn.clicked.connect(lambda _=False, n=n: self._delete(n))
        self.body.addLayout(row)
        self.body.addWidget(hint(
            "Пустой профиль заполняется значениями по умолчанию, как в оригинальном приложении, при первом изменении или по кнопке "
            "«Создать профиль». Удаление очищает слот (флаг профиля сбрасывается) — активный профиль на геймпаде лучше перед этим "
            "переключить кнопкой профиля."))
        self.body.addStretch(1)

    @staticmethod
    def _set_title_font(lbl: QLabel) -> None:
        lbl.setStyleSheet("font-size: 12pt; font-weight: 700;")

    def _rename(self, n: int) -> None:
        if self.doc is None:
            return
        w = self.cards[n]
        if w["loading"]:
            return
        slot = self.doc["slots"][n]
        if slot["flag"] != "enabled":
            return
        text = w["name"].text().strip()[:16]
        if text != slot["name"]:
            self.window.edit(lambda d: d["slots"][n].__setitem__("name", text))

    def _edit(self, n: int) -> None:
        self.window.set_edit_slot(n)
        self.window.navigate("buttons")

    def _create(self, n: int) -> None:
        self.window.edit(lambda d: config.default_slot(d, n, f"Профиль {n + 1}"))
        self.window.set_edit_slot(n)

    def _delete(self, n: int) -> None:
        if self.doc is None:
            return
        slot = self.doc["slots"][n]
        if slot["flag"] != "enabled":
            return
        nm = slot["name"] or f"Профиль {n + 1}"
        cur = self.doc.get("cur_slot")
        extra = "\n\nВнимание: это активный профиль. После удаления переключите профиль кнопкой на геймпаде." if cur == n else ""
        ans = QMessageBox.question(self, "Удалить профиль?",
                                   f"Удалить профиль «{nm}» (слот {n + 1})? Настройки слота и его макросов будут очищены.{extra}",
                                   QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if ans == QMessageBox.Yes:
            self.window.edit(lambda d: d["slots"][n].__setitem__("flag", "off"))

    def refresh(self) -> None:
        if self.doc is None:
            return
        cur = self.doc.get("cur_slot")
        mode = self.doc.get("gamepad_mode")
        for w in self.cards:
            n = w["n"]
            slot = self.doc["slots"][n]
            enabled = slot["flag"] == "enabled"
            w["loading"] = True
            if enabled:
                w["name"].setText(slot["name"])
                w["name"].setEnabled(True)
                w["create"].hide()
                w["delete"].show()
                w["edit"].setEnabled(True)
                w["activate"].setVisible(cur != n)
                if cur == n:
                    w["pill"].set_state("Активен", GREEN)
                else:
                    w["pill"].set_state("Включён", ACCENT)
                changes = 0
                base_keys = (["B", "A", "Y", "X"] if mode == 0 else ["A", "B", "X", "Y"]) + \
                            ["LB", "RB", "LT", "RT", "L3", "R3", "Select", "Start",
                             "Screenshot" if mode == 0 else "Menu", "Home", "Up", "Down", "Left", "Right"] + ["None"] * 4
                for b, default in zip(config.BUTTONS, base_keys):
                    if slot["mapping"].get(b) != default:
                        changes += 1
                macro_cnt = sum(1 for r in slot["macros"]["records"] if r["max_steps"])
                feats = slot["special"]["features"] if isinstance(slot["special"]["features"], list) else []
                info = (f"Переназначено кнопок: {changes} · макросов: {macro_cnt} · "
                        f"вибрация: {int(round((slot['rumble']['left'] or 0) * 100))}% / "
                        f"{int(round((slot['rumble']['right'] or 0) * 100))}%")
                if slot["sixaxis"]["flag"] == "enabled":
                    info += " · гироскоп включён"
                if "trigger_rumble" in feats:
                    info += " · вибрация триггеров"
                w["info"].setText(info)
            else:
                w["name"].setText("")
                w["name"].setEnabled(False)
                w["create"].show()
                w["delete"].hide()
                w["edit"].setEnabled(False)
                w["activate"].setVisible(False)
                if cur == n:
                    w["pill"].set_state("Активен, но пуст", YELLOW)
                elif slot["flag"] in ("disabled", "off", "0x00000000"):
                    w["pill"].set_state("Не создан", MUTED)
                else:
                    w["pill"].set_state("Пустой слот", MUTED)
                w["info"].setText("Слот пуст. При создании применяются настройки по умолчанию: обычная раскладка, "
                                  "мёртвые зоны стиков 17–128, триггеры 0–255, вибрация 100%.")
            w["loading"] = False
