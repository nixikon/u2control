"""Ввод на уровне ОС: SendInput (клавиатура/мышь) и опрос клавиш (GetAsyncKeyState)."""
from __future__ import annotations

import ctypes
from ctypes import wintypes

from .keys import EXTENDED_VKS

user32 = ctypes.WinDLL("user32", use_last_error=True)
winmm = ctypes.WinDLL("winmm", use_last_error=True)

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_XDOWN = 0x0080
MOUSEEVENTF_XUP = 0x0100
MOUSEEVENTF_WHEEL = 0x0800
XBUTTON1 = 0x0001
XBUTTON2 = 0x0002

ULONG_PTR = ctypes.c_size_t


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
user32.MapVirtualKeyW.restype = wintypes.UINT
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short

_scan_cache: dict[int, int] = {}


def _scan_code(vk: int) -> int:
    if vk not in _scan_cache:
        _scan_cache[vk] = user32.MapVirtualKeyW(vk, 0) & 0xFF
    return _scan_cache[vk]


def _send(inp: INPUT) -> bool:
    return user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT)) == 1


def _key_input(vk: int, down: bool) -> INPUT:
    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    scan = _scan_code(vk)
    flags = 0
    if scan:
        flags |= KEYEVENTF_SCANCODE
        inp.ki.wScan = scan
        inp.ki.wVk = 0
    else:
        inp.ki.wVk = vk
        inp.ki.wScan = 0
    if vk in EXTENDED_VKS:
        flags |= KEYEVENTF_EXTENDEDKEY
    if not down:
        flags |= KEYEVENTF_KEYUP
    inp.ki.dwFlags = flags
    return inp


def send_key(vk: int, down: bool) -> bool:
    return _send(_key_input(vk, down))


_MOUSE_BUTTONS = {
    "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP, 0),
    "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP, 0),
    "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP, 0),
    "x1": (MOUSEEVENTF_XDOWN, MOUSEEVENTF_XUP, XBUTTON1),
    "x2": (MOUSEEVENTF_XDOWN, MOUSEEVENTF_XUP, XBUTTON2),
}


def send_mouse_button(button: str, down: bool) -> bool:
    spec = _MOUSE_BUTTONS.get(button)
    if spec is None:
        return False
    inp = INPUT()
    inp.type = INPUT_MOUSE
    inp.mi.dwFlags = spec[0] if down else spec[1]
    inp.mi.mouseData = spec[2]
    return _send(inp)


def send_mouse_move(dx: int, dy: int) -> bool:
    if not dx and not dy:
        return True
    inp = INPUT()
    inp.type = INPUT_MOUSE
    inp.mi.dwFlags = MOUSEEVENTF_MOVE
    inp.mi.dx = int(dx)
    inp.mi.dy = int(dy)
    return _send(inp)


def send_wheel(delta: int) -> bool:
    """delta: число щелчков (+вверх, -вниз), один щелчок = 120."""
    inp = INPUT()
    inp.type = INPUT_MOUSE
    inp.mi.dwFlags = MOUSEEVENTF_WHEEL
    inp.mi.mouseData = ctypes.c_uint32(int(delta) * 120).value
    return _send(inp)


def key_down_async(vk: int) -> bool:
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def begin_high_res_timer() -> None:
    winmm.timeBeginPeriod(1)


def end_high_res_timer() -> None:
    winmm.timeEndPeriod(1)
