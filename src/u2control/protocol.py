"""Протокол служебного HID-канала 8BitDo Ultimate 2.

Портировано для Windows из MIT-проекта 8bitdo-ultimate2-linux
(Copyright (c) 2026 Miguel Sanz), протокол которого восстановлен по
8BitDoAdvance.dll и проверен на реальном Ultimate 2 Wireless.

Каждый отчёт — 64 байта. Запрос: ``81 04 | u16 cmd | u16 sub | u16 len |
u16 crc16(data) | u32 total | u32 offset | data[<=45]``. Ответ: ``02 04 |
u16 4 | u16 cmd | u16 len | u16 crc | u32 total | u32 offset | data``.
"""
from __future__ import annotations

import struct

VID = 0x2DC8
PID_WIRED = 0x310B          # геймпад по кабелю или донгл 2.4G в режиме XInput
PID_DONGLE = 0x6013         # 2.4G-донгл (Ultimate2RR)
PID_DINPUT = 0x6012         # геймпад в режиме DInput на донгле
CONFIG_USAGE_PAGES = (0xFF7A, 0xFFA0)   # служебная коллекция: кабель / донгл

CFG_SIZE = 1592             # sizeof(custom_config_record_t_u2)
CHUNK = 45                  # максимум данных в одном пакете
REPORT_SIZE = 64

CMD_WRITE, CMD_READ, CMD_COMMIT, CMD_REPORT = 1, 2, 6, 7
CMD_SET_THEME, CMD_GET_THEME = 0x40, 0x41
CMD_MACRO_READ, CMD_MACRO_WRITE, CMD_MACRO_ERASE = 0x102, 0x103, 0x104
MACRO_AREA = 4096           # область флеш-памяти на один макрос
MACRO_CHUNK = 32            # максимум байт за пакет при работе с макросами
COMMIT_KEY = 0x123          # sub команды CMD_COMMIT — сохранить запись во флеш

THEMES = {2: "dynamic", 3: "hotwheel", 4: "custom", 5: "off"}

QUERY_VERSION = b"\x81\x05\x00\x21\x01"     # ответ начинается с 02 22; байт 6 — редакция (цвет)
ANSWER_VERSION = b"\x02\x22"
QUERY_PAD = b"\x81\x04\x21\x01\x00\x00\x06"  # через донгл: состояние самого геймпада
ANSWER_PAD = b"\x02\x04\x04\x00\x21\x01"

# Отчёт DInput (проводной режим / режим D на донгле, PID 0x6012): кнопки и оси.
DINPUT_BUTTONS = (("A", "B", "P1", "X", "Y", "P2", "LB", "RB"),
                  (None, None, "Select", "Start", "Home", "L3", "R3"), ("P3", "P4"))
DINPUT_HATS = ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1))


def parse_dinput(report: bytes):
    """Разобрать отчёт DInput: (кнопки, оси, крестовина, заряд % или None)."""
    if len(report) not in (12, 34) or report[0] not in (0x01, 0x03, 0x04):
        return None
    hat = report[1] & 0x0F
    buttons = {name for names, bits in zip(DINPUT_BUTTONS, report[8:11])
               for bit, name in enumerate(names) if name and bits & (1 << bit)}
    battery = report[14] & 0x7F if len(report) == 34 else None
    return (buttons, report[2:8], DINPUT_HATS[hat] if hat < 8 else (0, 0),
            battery if battery is not None and battery <= 100 else None)


def crc16(data) -> int:
    """CRC-16/MODBUS (0xA001, init 0xFFFF) — пакеты и запись конфигурации."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
    return crc


def build_request(cmd: int, sub: int = 0, data: bytes = b"", total: int = 0, offset: int = 0,
                  length: int | None = None) -> bytes:
    """64-байтный запрос. ``length`` дополняет ``data`` нулями (чтение шлёт пустой блок)."""
    length = len(data) if length is None else length
    data = bytes(data).ljust(length, b"\0")
    body = b"\x04" + struct.pack("<HHHHII", cmd, sub, length, crc16(data), total, offset) + data
    return (b"\x81" + body).ljust(REPORT_SIZE, b"\0")


def parse_reply(report: bytes, cmd: int):
    """``(length, data)``, если отчёт — ответ на ``cmd``, иначе ``None``."""
    if len(report) >= 18 and report[0] == 2 and report[1] == 4 and struct.unpack_from("<HH", report, 2) == (4, cmd):
        n = struct.unpack_from("<H", report, 6)[0]
        return n, report[18:18 + n]
    return None


def parse_info(report: bytes) -> dict:
    """Ответ CMD_INFO: прошивка (x100), beta-флаг и PID, который сообщает геймпад."""
    return {"firmware": report[18] | report[19] << 8, "beta": report[20],
            "device_pid": report[22] | report[23] << 8}
