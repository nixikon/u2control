"""Таблица клавиш: виртуальные коды Windows (VK) -> русские подписи."""
from __future__ import annotations

# (VK, подпись)
KEYS: list[tuple[int, str]] = []


def _add(vk: int, label: str) -> None:
    if all(v != vk for v, _ in KEYS):
        KEYS.append((vk, label))


for _c in range(ord("A"), ord("Z") + 1):
    _add(_c, chr(_c))
for _d in range(10):
    _add(ord("0") + _d, str(_d))
for _i in range(1, 13):
    _add(0x6F + _i, f"F{_i}")
for _vk, _label in (
    (0x20, "Пробел"), (0x0D, "Enter"), (0x1B, "Esc"), (0x09, "Tab"), (0x08, "Backspace"),
    (0xA0, "Shift"), (0xA2, "Ctrl"), (0xA4, "Alt"), (0x14, "Caps Lock"),
    (0x2D, "Insert"), (0x2E, "Delete"), (0x24, "Home"), (0x23, "End"),
    (0x21, "Page Up"), (0x22, "Page Down"),
    (0x25, "Стрелка влево"), (0x26, "Стрелка вверх"), (0x27, "Стрелка вправо"), (0x28, "Стрелка вниз"),
    (0xBD, "Минус"), (0xBB, "Равно"), (0xDB, "["), (0xDD, "]"), (0xDC, "\\"),
    (0xBA, ";"), (0xDE, "'"), (0xC0, "`"), (0xBC, ","), (0xBE, "."), (0xBF, "/"),
    (0x60, "Num 0"), (0x61, "Num 1"), (0x62, "Num 2"), (0x63, "Num 3"), (0x64, "Num 4"),
    (0x65, "Num 5"), (0x66, "Num 6"), (0x67, "Num 7"), (0x68, "Num 8"), (0x69, "Num 9"),
    (0x6A, "Num *"), (0x6B, "Num +"), (0x6D, "Num -"), (0x6E, "Num ."), (0x6F, "Num /"),
):
    _add(_vk, _label)

_LABELS = dict(KEYS)

# клавиши, которым нужен флаг KEYEVENTF_EXTENDEDKEY
EXTENDED_VKS = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0xA3, 0xA5, 0x90, 0x6F}

# модификаторы для горячей клавиши
MODIFIER_VKS = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12}


def key_label(vk: int | None) -> str:
    if vk is None:
        return "—"
    return _LABELS.get(vk, f"VK 0x{vk:02X}")


def vk_from_qt_key(qt_key: int, native_vk: int = 0) -> int | None:
    """Преобразовать QKeyEvent в VK (сначала nativeVirtualKey, затем распространённые клавиши)."""
    if native_vk:
        # Qt иногда отдаёт 0 или служебные коды; обычные клавиши приходят как есть
        if 0x08 <= native_vk <= 0xFE:
            return native_vk
    table = {
        0x01000000: 0x1B,  # Esc
        0x01000001: 0x09,  # Tab
        0x01000004: 0x0D,  # Return
        0x01000005: 0x0D,  # Enter
        0x01000006: 0x2D,  # Insert
        0x01000007: 0x2E,  # Delete
        0x01000010: 0x24,  # Home
        0x01000011: 0x23,  # End
        0x01000012: 0x25,  # Left
        0x01000013: 0x26,  # Up
        0x01000014: 0x27,  # Right
        0x01000015: 0x28,  # Down
        0x01000016: 0x21,  # PageUp
        0x01000017: 0x22,  # PageDown
        0x01000020: 0xA0, 0x01000021: 0xA2, 0x01000023: 0xA4,
        0x20: 0x20, 0x2D: 0xBD, 0x3D: 0xBB, 0x5B: 0xDB, 0x5D: 0xDD, 0x3B: 0xBA,
    }
    if qt_key in table:
        return table[qt_key]
    if 0x01000030 <= qt_key <= 0x0100003B:   # F1..F12
        return 0x70 + (qt_key - 0x01000030)
    if 0x30 <= qt_key <= 0x39:               # 0..9
        return qt_key
    if 0x41 <= qt_key <= 0x5A:               # A..Z
        return qt_key
    return None
