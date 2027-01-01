"""Русские подписи, названия кнопок/функций и предпросмотр подсветки."""
from __future__ import annotations

from .. import config

PRINTED = {"P1": "PR", "P2": "PL", "P3": "L4", "P4": "R4"}

BUTTON_LABELS = {
    "A": "A", "B": "B", "X": "X", "Y": "Y", "LB": "LB", "RB": "RB", "LT": "LT", "RT": "RT",
    "L3": "L3 (нажатие левого стика)", "R3": "R3 (нажатие правого стика)",
    "Select": "Select (−)", "Start": "Start (+)", "Star": "Star (★, доп. кнопка)",
    "Home": "Home (♥)", "Up": "Крестовина ↑", "Down": "Крестовина ↓", "Left": "Крестовина ←",
    "Right": "Крестовина →", "P1": "PR — правый задний лепесток (P1)", "P2": "PL — левый задний лепесток (P2)",
    "P3": "L4 — малая кнопка слева сверху (P3)", "P4": "R4 — малая кнопка справа сверху (P4)",
}

FUNC_LABELS = {
    "None": "Не назначено", "Start": "Start", "L3": "L3", "R3": "R3", "Select": "Select", "X": "X", "Y": "Y",
    "Right": "Крестовина →", "Left": "Крестовина ←", "Down": "Крестовина ↓", "Up": "Крестовина ↑",
    "LB": "LB", "RB": "RB", "B": "B", "A": "A", "LT": "LT", "RT": "RT", "Menu": "Menu", "Home": "Home",
    "P5": "P5", "P3": "L4 (P3)", "Screenshot": "Скриншот", "TurboSingle": "Турбо (одиночное нажатие)",
    "TurboAuto": "Турбо (автоповтор)", "P1": "PR (P1)", "P2": "PL (P2)", "P4": "R4 (P4)",
    "RS_Up": "Правый стик ↑", "RS_Down": "Правый стик ↓", "RS_Left": "Правый стик ←", "RS_Right": "Правый стик →",
    "LS_Up": "Левый стик ↑", "LS_Down": "Левый стик ↓", "LS_Left": "Левый стик ←", "LS_Right": "Левый стик →",
}

# порядок в выпадающем списке назначений
FUNC_ORDER = ["None", "A", "B", "X", "Y", "Up", "Down", "Left", "Right", "LB", "RB", "LT", "RT", "L3", "R3",
              "Select", "Start", "Home", "Menu", "P5", "P1", "P2", "P3", "P4",
              "TurboSingle", "TurboAuto", "Screenshot",
              "LS_Up", "LS_Down", "LS_Left", "LS_Right", "RS_Up", "RS_Down", "RS_Left", "RS_Right"]

FEATURE_LABELS = {
    "invert_LS_X": "Инверсия левого стика по X",
    "invert_LS_Y": "Инверсия левого стика по Y",
    "invert_RS_X": "Инверсия правого стика по X",
    "invert_RS_Y": "Инверсия правого стика по Y",
    "swap_sticks": "Поменять стики местами (LS ↔ RS)",
    "swap_triggers": "Поменять триггеры местами (LT ↔ RT)",
    "swap_LS_dpad": "Крестовина управляет левым стиком",
    "trigger_rumble": "Вибрация триггеров (Trigger Rumble)",
}

THEME_LABELS = {2: "Динамическая", 3: "Колесо", 4: "Пользовательская", 5: "Выключена"}
THEME_DESCRIPTIONS = {
    2: "Плавный перелив между основным и фоновым цветом.",
    3: "Цвета сменяются по кругу; скорость регулируется.",
    4: "Каждый из 24 светодиодов (по 12 вокруг каждого стика) светится своим цветом.",
    5: "Кольца вокруг стиков не светятся.",
}

EDITION_NAMES = {1: "Стандартная", 3: "Lilac (сиреневая)"}


SHORT_NAMES = {
    "Up": "Крестовина ↑", "Down": "Крестовина ↓", "Left": "Крестовина ←", "Right": "Крестовина →",
    "Select": "Select (−)", "Start": "Start (+)", "Star": "Star (★)", "Home": "Home (♥)",
    "P1": "PR — задний правый (P1)", "P2": "PL — задний левый (P2)",
    "P3": "L4 — малый слева (P3)", "P4": "R4 — малый справа (P4)",
}


def short_label(name: str) -> str:
    return SHORT_NAMES.get(name, PRINTED.get(name, name))


def button_label(name: str) -> str:
    return BUTTON_LABELS.get(name, name)


def func_label(value: str) -> str:
    if value is None:
        return "Не назначено"
    if value in FUNC_LABELS:
        return FUNC_LABELS[value]
    if "+" in str(value):
        return " + ".join(FUNC_LABELS.get(p, p) for p in str(value).split("+"))
    if isinstance(value, str) and value.startswith("0x"):
        return f"неизвестный код {value}"
    return str(value)


def edition_label(edition) -> str:
    if edition is None:
        return "—"
    return EDITION_NAMES.get(edition, f"редакция {edition}")


def firmware_label(value) -> str:
    if not value:
        return "—"
    return f"{value / 100:.2f}"


def _mix(c1: str, c2: str, t: float) -> str:
    from PySide6.QtGui import QColor
    a, b = QColor(c1 if len(c1) == 7 else "#" + c1[-6:]), QColor(c2 if len(c2) == 7 else "#" + c2[-6:])
    t = max(0.0, min(1.0, t))
    return QColor(int(a.red() + (b.red() - a.red()) * t), int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t)).name()


def _hex(color: str) -> str:
    s = str(color or "#000000")
    if s.startswith("#") and len(s) >= 7:
        return s[:7]
    if s.startswith("#") and len(s) == 9:
        return "#" + s[3:9]
    return "#000000"


def led_preview(slot: dict, theme: int | None) -> list[str] | None:
    """24 цвета подсветки для предпросмотра на рисунке (None — выключено)."""
    if theme == 2:
        c1, c2 = _hex(slot["led_dynamic"]["color"]), _hex(slot["led_dynamic"]["bg_color"])
        return [_mix(c1, c2, (i % 12) / 11.0) for i in range(24)]
    if theme == 3:
        c1, c2 = _hex(slot["led_hotwheel"]["color"]), _hex(slot["led_hotwheel"]["bg_color"])
        return [_mix(c1, c2, (i % 12) / 11.0) for i in range(24)]
    if theme == 4:
        return [_hex(c) for c in slot["led_single"]["colors"]]
    return None


def custom_led_colors(slot: dict) -> list[str]:
    return [_hex(c) for c in slot["led_single"]["colors"]]
