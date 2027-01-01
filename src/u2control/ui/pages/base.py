"""Базовый класс страницы: заголовок, область прокрутки, хуки состояния."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QVBoxLayout, QWidget

from ... import config


class BasePage(QWidget):
    needs_live = False
    allow_disconnected = False

    def __init__(self, window, title: str, subtitle: str = ""):
        super().__init__()
        self.window = window
        self.doc: dict | None = None
        self.connected = False
        self.status: dict = {}
        self.theme: int | None = None
        root = QVBoxLayout(self)
        root.setContentsMargins(30, 22, 30, 16)
        root.setSpacing(12)
        self.title_lbl = QLabel(title)
        self.title_lbl.setObjectName("pageTitle")
        root.addWidget(self.title_lbl)
        if subtitle:
            self.subtitle_lbl = QLabel(subtitle)
            self.subtitle_lbl.setObjectName("pageSubtitle")
            self.subtitle_lbl.setWordWrap(True)
            root.addWidget(self.subtitle_lbl)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.content = QWidget()
        self.content.setObjectName("pageContent")
        self.body = QVBoxLayout(self.content)
        self.body.setContentsMargins(0, 4, 8, 12)
        self.body.setSpacing(14)
        self.scroll.setWidget(self.content)
        root.addWidget(self.scroll, 1)
        self.build()

    # ------------------------------------------------------------ переопределяемое
    def build(self) -> None:
        pass

    def refresh(self) -> None:
        pass

    def connection_changed(self) -> None:
        pass

    def on_show(self) -> None:
        pass

    # ------------------------------------------------------------ хуки окна
    def on_connection(self, connected: bool, status: dict) -> None:
        self.connected = connected
        self.status = status or {}
        self.content.setEnabled(connected or self.allow_disconnected)
        self.connection_changed()

    def on_record(self, doc: dict) -> None:
        self.doc = doc
        self.refresh()

    def on_theme(self, theme: int | None) -> None:
        self.theme = theme
        self.refresh()

    def on_live(self, state) -> None:
        pass

    def on_info(self, status: dict) -> None:
        self.status = status

    # ------------------------------------------------------------ помощники
    def edit_slot(self, fn, slot: int | None = None) -> None:
        """Изменить слот (по умолчанию — редактируемый профиль); пустой слот создаётся автоматически."""
        n = self.window.edit_slot if slot is None else slot

        def wrapped(doc):
            s = doc["slots"][n]
            if s["flag"] != "enabled":
                config.default_slot(doc, n, f"Профиль {n + 1}")
            fn(doc["slots"][n])

        self.window.edit(wrapped)

    def slot_data(self, slot: int | None = None) -> tuple[dict, bool]:
        return self.window.slot_data(slot)

    def display_slot(self) -> tuple[dict, bool]:
        """Слот для показа: у включённого профиля выключенные секции заменены значениями по умолчанию."""
        import copy as _copy
        n = self.window.edit_slot
        s, is_new = self.window.slot_data(n)
        if is_new or self.doc is None:
            return s, is_new
        dflt = config.default_slot(_copy.deepcopy(self.doc), n, s["name"] or f"Профиль {n + 1}")["slots"][n]
        out = _copy.deepcopy(s)
        for key, val in out.items():
            if isinstance(val, dict) and "flag" in val and val.get("flag") != "enabled" and key in dflt:
                out[key] = dflt[key]
        return out, False

    def edit_section(self, key: str | None, fn, slot: int | None = None) -> None:
        """Изменить секцию слота ``key`` (или слот целиком при None); выключенные секции сначала заполняются значениями по умолчанию."""
        self.edit_sections((key,) if key is not None else (), fn, slot)

    def edit_sections(self, keys, fn, slot: int | None = None) -> None:
        import copy as _copy
        n = self.window.edit_slot if slot is None else slot

        def wrapped(doc):
            s = doc["slots"][n]
            if s["flag"] != "enabled":
                config.default_slot(doc, n, f"Профиль {n + 1}")
                s = doc["slots"][n]
            for key in keys:
                if key == "sixaxis":
                    if s.get("sixaxis", {}).get("flag") != "enabled":
                        # у стёртого слота в sixaxis лежат 0xFF — заменяем разумными значениями по умолчанию
                        s["sixaxis"] = {"flag": "enabled", "keys_map": "0x00008000", "trigger_mode": 1,
                                        "sensitivity": 10, "dead_compensate": 40, "mapping_type": 1}
                elif isinstance(s.get(key), dict) and s[key].get("flag") != "enabled":
                    dflt = config.default_slot(_copy.deepcopy(doc), n, s["name"] or f"Профиль {n + 1}")["slots"][n]
                    if key in ("led_dynamic", "led_hotwheel", "led_single") and isinstance(s[key].get("colors"), list):
                        pass
                    s[key] = dict(dflt[key], flag="enabled")
            fn(s)

        self.window.edit(wrapped)

    def edit_doc(self, fn) -> None:
        """Изменить запись целиком (не слот)."""
        self.window.edit(fn)
