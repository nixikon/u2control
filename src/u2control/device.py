"""Устройство 8BitDo Ultimate 2 Wireless на служебном HID-канале (Windows)."""
from __future__ import annotations

import struct
import time

from . import config, protocol
from .hidwin import HidDevice, HidError, HidInfo, enumerate_hid
from .protocol import (ANSWER_PAD, ANSWER_VERSION, CMD_COMMIT, CMD_GET_THEME, CMD_MACRO_ERASE, CMD_MACRO_READ,
                       CMD_MACRO_WRITE, CMD_READ, CMD_REPORT, CMD_SET_THEME, CMD_WRITE, COMMIT_KEY, MACRO_AREA,
                       MACRO_CHUNK, QUERY_PAD, QUERY_VERSION, REPORT_SIZE, VID, build_request, parse_info, parse_reply)

RETRIES = 12
RECV_TIMEOUT = 0.3
RETRY_PAUSE = 0.01

LED_SINGLE_OFFSET = 1292      # начало секции led_single в записи (3 × 100 байт)
LED_SINGLE_SIZE = 100
LED_COLORS_START = 4          # после flag (4 байта) идут 24 цвета по 4 байта


def encode_led_colors(colors) -> bytes:
    """24 цвета ``#rrggbb`` -> 96 байт для led_single.colors (``u32 0x00RRGGBB`` little-endian)."""
    if len(colors) != 24:
        raise ValueError("нужно ровно 24 цвета светодиодов")
    out = bytearray()
    for color in colors:
        s = str(color).strip()
        if s.startswith("#"):
            s = s[1:]
        if len(s) != 6:
            raise ValueError(f"некорректный цвет светодиода: {color!r}")
        try:
            value = int(s, 16)
        except ValueError as err:
            raise ValueError(f"некорректный цвет светодиода: {color!r}") from err
        out += struct.pack("<I", value)
    return bytes(out)


class DeviceError(Exception):
    """Ошибка обмена с геймпадом."""


class DeviceNotFound(DeviceError):
    pass


def is_config_interface(info: HidInfo) -> bool:
    """Служебная (vendor) коллекция Ultimate 2: кабель/донгл в XInput (310B) или донгл (6013)."""
    if info.vid != VID:
        return False
    if info.pid in (protocol.PID_WIRED, protocol.PID_DONGLE):
        return info.usage_page in protocol.CONFIG_USAGE_PAGES
    return False


def find_config_interfaces() -> list[HidInfo]:
    return [i for i in enumerate_hid() if is_config_interface(i)]


class Ultimate2Device:
    """Одно открытое служебное HID-соединение с геймпадом."""

    def __init__(self, info: HidInfo):
        self.hid_info = info
        self.pid = info.pid
        self._hid = HidDevice(info)
        self._drain()

    # ------------------------------------------------------------- lifecycle
    @classmethod
    def connect(cls, info: HidInfo | None = None) -> "Ultimate2Device":
        infos = [info] if info is not None else find_config_interfaces()
        if not infos:
            raise DeviceNotFound("служебный HID-интерфейс геймпада не найден "
                                 "(подключите донгл 2.4G или кабель и включите геймпад)")
        last: Exception | None = None
        for inf in infos:
            try:
                return cls(inf)
            except (HidError, DeviceError) as err:  # попробуем следующий интерфейс
                last = err
        raise DeviceError(f"не удалось открыть HID-интерфейс: {last}")

    def close(self) -> None:
        self._hid.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # ------------------------------------------------------------- raw I/O
    def _drain(self) -> None:
        while self._hid.read(0.004) is not None:
            pass

    def _send(self, cmd: int, sub: int = 0, data: bytes = b"", total: int = 0, offset: int = 0,
              length: int | None = None) -> None:
        self._hid.write(build_request(cmd, sub, data, total, offset, length))

    def _recv(self, cmd: int, timeout: float = RECV_TIMEOUT, offset: int | None = None):
        """Ждать ответ на ``cmd``; вернуть (length, data) или None по таймауту."""
        end = time.monotonic() + timeout
        while True:
            left = end - time.monotonic()
            if left <= 0:
                return None
            report = self._hid.read(min(left, 0.05))
            if report is None:
                continue
            r = parse_reply(report, cmd)
            if r and (offset is None or struct.unpack_from("<I", report, 14)[0] == offset):
                return r

    def query(self, raw: bytes, want: bytes | None = None, timeout: float = 0.5):
        """Отправить фиксированную команду и вернуть первый ответ (с префиксом ``want``)."""
        self._drain()
        self._hid.write(bytes(raw).ljust(REPORT_SIZE, b"\0"))
        end = time.monotonic() + timeout
        while True:
            left = end - time.monotonic()
            if left <= 0:
                return None
            report = self._hid.read(min(left, 0.05))
            if report is not None and (want is None or report.startswith(want)):
                return report

    # ------------------------------------------------------------- status
    def info(self) -> dict | None:
        """Прошивка служебного интерфейса (x100), beta, PID устройства."""
        r = self.query(b"\x81\x04\x00\x01", want=b"\x02\x04\x04\x00\x00\x01")
        return parse_info(r) if r else None

    def edition(self) -> int | None:
        """Редакция (цвет) геймпада, байт 6 ответа на запрос версии."""
        r = self.query(QUERY_VERSION, want=ANSWER_VERSION)
        return r[6] if r else None

    def pad_status(self) -> dict | None:
        """Через донгл: {"battery", "firmware", "edition"} самого геймпада (или None)."""
        r = self.query(QUERY_PAD, want=ANSWER_PAD, timeout=0.3)
        return {"battery": r[18], "firmware": r[19] | r[20] << 8, "edition": r[23]} if r else None

    def get_theme(self) -> int | None:
        self._send(CMD_GET_THEME)
        r = self._recv(CMD_GET_THEME)
        return r[1][0] if r and r[0] else None

    def set_theme(self, theme: int) -> None:
        if theme not in protocol.THEMES:
            raise ValueError(f"неизвестная тема подсветки: {theme}")
        self._send(CMD_SET_THEME, sub=theme)
        if self._recv(CMD_SET_THEME) is None:
            raise DeviceError("геймпад не подтвердил смену темы подсветки")

    def current_slot(self) -> int | None:
        self._send(CMD_READ, total=20, offset=0, length=20)
        r = self._recv(CMD_READ)
        return struct.unpack_from("<H", r[1], 18)[0] if r and r[0] >= 20 else None

    # ------------------------------------------------------------- record
    def _read(self, size: int, cmd: int = CMD_READ, sub: int = 0, base: int = 0, chunk: int = protocol.CHUNK) -> bytes:
        buf = bytearray()
        tries = 0
        while len(buf) < size:
            off = base + len(buf)
            self._send(cmd, sub, total=size, offset=off, length=min(chunk, size - len(buf)))
            r = self._recv(cmd)
            if not r or r[0] == 0:
                tries += 1
                if tries >= RETRIES:
                    raise DeviceError(f"геймпад не ответил при чтении со смещения {off}")
                time.sleep(RETRY_PAUSE)
                continue
            tries = 0
            buf += r[1]
        return bytes(buf[:size])

    def _write(self, data: bytes, start: int, end: int, total: int, cmd: int = CMD_WRITE, sub: int = 0,
               base: int = 0, chunk: int = protocol.CHUNK) -> None:
        off, tries = start, 0
        while off < end:
            at = base + off
            self._send(cmd, sub, data=data[off:min(off + chunk, end)], total=total, offset=at)
            r = self._recv(cmd)
            if not r or r[0] == 0:
                tries += 1
                if tries >= RETRIES:
                    raise DeviceError(f"геймпад не подтвердил запись со смещения {at}")
                time.sleep(RETRY_PAUSE)
                continue
            tries = 0
            off += r[0]

    def _save(self) -> None:
        time.sleep(0.1)
        self._send(CMD_COMMIT, sub=COMMIT_KEY)
        ok = self._recv(CMD_COMMIT, timeout=3.0) is not None
        self.report(True)
        if not ok:
            raise DeviceError("геймпад не подтвердил сохранение во флеш")

    def report(self, on: bool) -> None:
        """Включить/выключить входные отчёты на время записи (как оригинальное приложение)."""
        self._send(CMD_REPORT, sub=1 if on else 0)
        self._recv(CMD_REPORT)

    def read_config(self) -> bytes:
        """Вся запись конфигурации (1592 байта)."""
        return self._read(protocol.CFG_SIZE)

    def write_config(self, data: bytes, start: int = 0, end: int | None = None) -> None:
        """Записать ``data[start:end]`` и сохранить во флеш. Формат ``data`` — вся запись."""
        end = protocol.CFG_SIZE if end is None else end
        if len(data) != protocol.CFG_SIZE or not 0 <= start < end <= protocol.CFG_SIZE:
            raise ValueError("некорректный диапазон записи")
        self.report(False)
        try:
            self._write(data, start, end, protocol.CFG_SIZE)
        except Exception:
            self.report(True)
            raise
        self._save()

    def write_led_stream(self, slot: int, colors) -> None:
        """Записать 24 цвета ``led_single`` слота в RAM без CMD_COMMIT (для анимаций).

        Не выключает input-отчёты и не трогает флеш: приложение может обновлять кадры
        эффекта ~20 раз в секунду, а сохранённые во флеше статические цвета остаются целы.
        """
        if slot not in (0, 1, 2):
            raise ValueError("некорректный слот подсветки")
        payload = encode_led_colors(colors)
        base = LED_SINGLE_OFFSET + LED_SINGLE_SIZE * slot + LED_COLORS_START
        self._write(payload, 0, len(payload), protocol.CFG_SIZE, base=base)

    def read_macro(self, mode: int, slot: int, index: int, size: int) -> bytes:
        """Шаги макроса ``index`` слота ``slot`` (первые ``size`` байт)."""
        if size <= 0:
            return b""
        return self._read(size, CMD_MACRO_READ, mode << 8 | slot, index * MACRO_AREA, MACRO_CHUNK)

    def write_macro(self, mode: int, slot: int, index: int, steps: bytes) -> None:
        """Стереть 4 КБ макроса, записать шаги (дополняя 0xFF до 32 байт) и сохранить."""
        if len(steps) > MACRO_AREA:
            raise ValueError("макрос не помещается в 4 КБ")
        sub, base = mode << 8 | slot, index * MACRO_AREA
        data = steps + b"\xff" * (-len(steps) % MACRO_CHUNK)
        self.report(False)
        try:
            erase = struct.pack("<HHIII", CMD_MACRO_ERASE, sub, MACRO_AREA, 0, base)
            if self.query(b"\x81\x04" + erase, want=struct.pack("<BBHH", 2, 4, 4, CMD_MACRO_ERASE),
                          timeout=3.0) is None:
                raise DeviceError("геймпад не подтвердил стирание области макроса")
            self._write(data, 0, len(data), base + len(data), CMD_MACRO_WRITE, sub, base, MACRO_CHUNK)
        except Exception:
            self.report(True)
            raise
        self._save()

    # ------------------------------------------------------------- helpers
    def read_status(self) -> dict:
        """Сводка для шапки приложения."""
        out: dict = {"pid": self.pid, "path": self.hid_info.path, "instance": self.hid_info.instance}
        try:
            out["info"] = self.info() or {}
        except DeviceError:
            out["info"] = {}
        try:
            out["theme"] = self.get_theme()
        except DeviceError:
            out["theme"] = None
        pad = None
        try:
            pad = self.pad_status()
        except DeviceError:
            pass
        if pad:
            out["firmware"] = pad["firmware"]
            out["edition"] = pad["edition"]
            out["battery"] = pad["battery"]
            out["source"] = "dongle"
        else:
            out["firmware"] = out["info"].get("firmware")
            out["edition"] = self.edition() if self.pid != protocol.PID_DONGLE else None
            out["battery"] = None
            out["source"] = "wired" if self.pid == protocol.PID_WIRED else "dongle"
        out["beta"] = out["info"].get("beta", 0)
        return out

    def read_backup(self) -> dict:
        """Полный снимок: запись конфигурации, тема, шаги всех объявленных макросов."""
        raw = self.read_config()
        doc = config.decode(raw)
        theme = self.get_theme()
        from . import macros
        macro_steps = []
        for s, i, rec in macros.present(doc):
            size = min(rec["max_steps"], macros.MAX_STEPS) * macros.STEP.size
            data = self.read_macro(doc["gamepad_mode"], s, i, size)
            macro_steps.append({"slot": s, "macro": i, "steps_hex": data.hex(),
                                "steps": macros.decode_steps(data)})
        return {"raw_hex": raw.hex(), "theme": theme, "macros": macro_steps}
