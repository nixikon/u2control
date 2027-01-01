"""Живое состояние геймпада через XInput (ctypes) для тестера, записи макросов и ПК-ремапа."""
from __future__ import annotations

import ctypes
import time
from dataclasses import dataclass, field
from ctypes import wintypes

# Маски кнопок XInput -> внутренние имена (как в config.BUTTONS, где это возможно)
XINPUT_BUTTONS = {
    "Up": 0x0001, "Down": 0x0002, "Left": 0x0004, "Right": 0x0008,
    "Start": 0x0010, "Select": 0x0020, "L3": 0x0040, "R3": 0x0080,
    "LB": 0x0100, "RB": 0x0200, "A": 0x1000, "B": 0x2000, "X": 0x4000, "Y": 0x8000,
}
# кнопки, которые реально приходят из XInput (без Home/Star и лепестков P1–P4)
XINPUT_SOURCES = ["A", "B", "X", "Y", "LB", "RB", "LT", "RT", "L3", "R3", "Select", "Start",
                  "Up", "Down", "Left", "Right"]

TRIGGER_THRESHOLD = 0.5


class XINPUT_GAMEPAD(ctypes.Structure):
    _fields_ = [("wButtons", wintypes.WORD), ("bLeftTrigger", ctypes.c_ubyte), ("bRightTrigger", ctypes.c_ubyte),
                ("sThumbLX", ctypes.c_short), ("sThumbLY", ctypes.c_short),
                ("sThumbRX", ctypes.c_short), ("sThumbRY", ctypes.c_short)]


class XINPUT_STATE(ctypes.Structure):
    _fields_ = [("dwPacketNumber", wintypes.DWORD), ("Gamepad", XINPUT_GAMEPAD)]


class XINPUT_VIBRATION(ctypes.Structure):
    _fields_ = [("wLeftMotorSpeed", wintypes.WORD), ("wRightMotorSpeed", wintypes.WORD)]


def _load_xinput():
    for name in ("xinput1_4.dll", "xinput1_3.dll", "xinput9_1_0.dll"):
        try:
            dll = ctypes.WinDLL(name)
            dll.XInputGetState.argtypes = [wintypes.DWORD, ctypes.POINTER(XINPUT_STATE)]
            dll.XInputGetState.restype = wintypes.DWORD
            if hasattr(dll, "XInputSetState"):
                dll.XInputSetState.argtypes = [wintypes.DWORD, ctypes.POINTER(XINPUT_VIBRATION)]
                dll.XInputSetState.restype = wintypes.DWORD
            return dll
        except OSError:
            continue
    return None


_xinput = _load_xinput()

# мёртвая зона стиков XInput (стандартная)
STICK_DEADZONE = 7849
TRIGGER_DEADZONE = 30


def _norm_stick(value: int) -> float:
    """Сырое положение стика в -1..1 (мёртвую зону применяет потребитель: движок ремапа, тестер)."""
    return max(-1.0, min(1.0, value / 32767.0))


def _norm_trigger(value: int) -> float:
    if value <= TRIGGER_DEADZONE:
        return 0.0
    return min(1.0, (value - TRIGGER_DEADZONE) / (255 - TRIGGER_DEADZONE))


@dataclass
class LiveState:
    connected: bool = False
    packet: int = 0
    buttons: frozenset = field(default_factory=frozenset)
    lt: float = 0.0
    rt: float = 0.0
    ls: tuple[float, float] = (0.0, 0.0)      # x вправо +, y вверх +
    rs: tuple[float, float] = (0.0, 0.0)
    raw_lt: int = 0
    raw_rt: int = 0
    raw_ls: tuple[int, int] = (0, 0)
    raw_rs: tuple[int, int] = (0, 0)

    def pressed(self) -> frozenset:
        """Все нажатые источники, включая LT/RT по порогу."""
        out = set(self.buttons)
        if self.lt >= TRIGGER_THRESHOLD:
            out.add("LT")
        if self.rt >= TRIGGER_THRESHOLD:
            out.add("RT")
        return frozenset(out)

    def signature(self) -> tuple:
        """Отпечаток состояния для записи шагов макроса (кнопки, стики, триггеры с шагом)."""
        def q(v: float) -> int:
            return int(round(v * 4))  # 0.25 шага — как у стиков в 8 бит
        return (tuple(sorted(self.pressed())), q(self.ls[0]), q(self.ls[1]), q(self.rs[0]), q(self.rs[1]),
                q(self.lt), q(self.rt))

    def xinput_axes_byte(self) -> dict:
        """Стики в 0..255 (127 — центр) и триггеры 0/255 для шага макроса."""
        def b(v: float) -> int:
            return max(0, min(255, int(round(127 + v * 127))))
        return {"ls": [b(self.ls[0]), b(self.ls[1])], "rs": [b(self.rs[0]), b(self.rs[1])],
                "lt": self.lt >= TRIGGER_THRESHOLD, "rt": self.rt >= TRIGGER_THRESHOLD}


class XInputReader:
    """Опрос первого подключённого геймпада XInput."""

    def __init__(self):
        self.slot: int | None = None

    def _get(self, slot: int):
        if _xinput is None:
            return None
        state = XINPUT_STATE()
        if _xinput.XInputGetState(slot, ctypes.byref(state)) == 0:
            return state
        return None

    def poll(self) -> LiveState:
        if _xinput is None:
            return LiveState()
        state = None
        if self.slot is not None:
            state = self._get(self.slot)
            if state is None:
                self.slot = None
        if state is None:
            for slot in range(4):
                state = self._get(slot)
                if state is not None:
                    self.slot = slot
                    break
        if state is None:
            return LiveState()
        g = state.Gamepad
        buttons = frozenset(name for name, mask in XINPUT_BUTTONS.items() if g.wButtons & mask)
        return LiveState(
            connected=True, packet=state.dwPacketNumber, buttons=buttons,
            lt=_norm_trigger(g.bLeftTrigger), rt=_norm_trigger(g.bRightTrigger),
            ls=(_norm_stick(g.sThumbLX), _norm_stick(g.sThumbLY)),
            rs=(_norm_stick(g.sThumbRX), _norm_stick(g.sThumbRY)),
            raw_lt=g.bLeftTrigger, raw_rt=g.bRightTrigger,
            raw_ls=(g.sThumbLX, g.sThumbLY), raw_rs=(g.sThumbRX, g.sThumbRY),
        )

    def rumble(self, left: float, right: float, duration: float = 0.4) -> bool:
        """Кратковременная вибрация (0..1), блокирующая — вызывать из рабочего потока."""
        if _xinput is None or not hasattr(_xinput, "XInputSetState") or self.slot is None:
            return False
        def _set(l: float, r: float):
            vib = XINPUT_VIBRATION(int(max(0.0, min(1.0, l)) * 65535), int(max(0.0, min(1.0, r)) * 65535))
            return _xinput.XInputSetState(self.slot, ctypes.byref(vib)) == 0
        ok = _set(left, right)
        if ok and duration > 0:
            time.sleep(duration)
            _set(0.0, 0.0)
        return ok


def list_xinput_devices() -> list[int]:
    reader = XInputReader()
    found = []
    for slot in range(4):
        if reader._get(slot) is not None:
            found.append(slot)
    return found


# ---------------------------------------------------------------------------
# Дополнительные кнопки (P1..P4: PR, PL, L4, R4) в XInput не имеют собственных
# кодов — при нажатии они отправляют функцию, назначенную им в профиле.
# Функция ниже определяет по состоянию XInput, какая из них сейчас срабатывает.
# ---------------------------------------------------------------------------
_SIMPLE_FUNCS = {"A", "B", "X", "Y", "LB", "RB", "LT", "RT", "L3", "R3", "Select", "Start",
                 "Up", "Down", "Left", "Right"}
_STICK_FUNCS = {
    "LS_Up": ("ls", 1, 1.0), "LS_Down": ("ls", 1, -1.0), "LS_Left": ("ls", 0, -1.0), "LS_Right": ("ls", 0, 1.0),
    "RS_Up": ("rs", 1, 1.0), "RS_Down": ("rs", 1, -1.0), "RS_Left": ("rs", 0, -1.0), "RS_Right": ("rs", 0, 1.0),
}
EXTRA_SOURCES = ("P1", "P2", "P3", "P4")


def infer_extra_active(mapping: dict | None, state: LiveState | None, threshold: float = 0.55) -> set[str]:
    """Какие из дополнительных кнопок P1..P4 «срабатывают» сейчас (по их функции в XInput).

    ``mapping`` — словарь слотов вида ``{"P1": "A", "P2": "A+B", "P3": "None", ...}``.
    Для функций, которые нельзя увидеть в XInput (Menu, Home, P5, турбо, скриншот,
    направления без движения), кнопка не подсвечивается.
    """
    if not mapping or state is None or not state.connected:
        return set()
    pressed = state.pressed()

    def active(func: str) -> bool:
        if not func or func == "None":
            return False
        for part in str(func).split("+"):
            if part in _SIMPLE_FUNCS:
                if part not in pressed:
                    return False
            elif part in _STICK_FUNCS:
                axis, idx, sign = _STICK_FUNCS[part]
                vec = state.ls if axis == "ls" else state.rs
                if vec[idx] * sign < threshold:
                    return False
            else:
                return False
        return True

    out: set[str] = set()
    for extra in EXTRA_SOURCES:
        val = mapping.get(extra, "None")
        if isinstance(val, str) and active(val):
            out.add(extra)
    return out
