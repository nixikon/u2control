"""Шаги макросов Ultimate 2, хранящиеся во флеш-памяти отдельно от записи конфигурации.

В секции ``macros`` слота лежат четыре записи макросов (имя, кнопка запуска,
повторы, интервал, число шагов). Сами шаги читаются и пишутся командами
``0x102``–``0x104``; шаг — ``record_content_t``, 10 байт.

Портировано из MIT-проекта 8bitdo-ultimate2-linux (Copyright (c) 2026 Miguel Sanz).
"""
from __future__ import annotations

import struct

from . import config
from .config import KEYCODES
from .protocol import MACRO_AREA

STEP = struct.Struct("<5H")           # мс, кнопки (биты key-code), аналоговые триггеры, LS, RS
MAX_STEPS = MACRO_AREA // STEP.size   # сколько влезает в 4 КБ области макроса
APP_MAX_STEPS = 200                   # оригинальное приложение больше не пишет
LOOP = 0xFFFFFFFF                     # цикл до повторного нажатия кнопки макроса

# кнопки, которые можно назначить запуском макроса
TRIGGERS = ["A", "B", "X", "Y", "Up", "Down", "Left", "Right", "LB", "RB", "LT", "RT", "L3", "R3",
            "Select", "Start", "Menu", "P1", "P2", "P3", "P4", "P5"]
_BUTTON_BITS = {bit: name for bit, name in KEYCODES.items() if 0 < bit <= 0x8000}
CODES = {name: code for code, name in KEYCODES.items()}
# имена кнопок, которые можно записать в шаг (те же биты, что и у триггеров, кроме Menu/P *)
STEP_BUTTONS = [n for n in ("A", "B", "X", "Y", "Up", "Down", "Left", "Right", "LB", "RB", "LT", "RT",
                            "L3", "R3", "Select", "Start") if n in CODES]


def decode_steps(data: bytes) -> list[dict]:
    """Шаги из ``data``: ``{"ms", "buttons": [...], "ls": [x, y], "rs": [x, y]}``; стики 0–255, 127 — центр."""
    steps = []
    for ms, keys, trig, ls, rs in STEP.iter_unpack(data[:len(data) // STEP.size * STEP.size]):
        s = {"ms": ms, "buttons": [n for bit, n in _BUTTON_BITS.items() if keys & bit],
             "ls": [ls & 0xFF, ls >> 8], "rs": [rs & 0xFF, rs >> 8]}
        if trig:
            s["trigger_value"] = trig
        steps.append(s)
    return steps


def _pair(step, key, n):
    v = step.get(key, [127, 127])
    if not (isinstance(v, list) and len(v) == 2 and all(isinstance(x, int) and 0 <= x <= 255 for x in v)):
        raise ValueError(f"шаг {n + 1}: {key} — два числа 0–255")
    return v


def encode_steps(steps: list[dict]) -> bytes:
    """Байты шагов; стики можно не указывать (центр). ``ValueError``, если шаг невалиден."""
    out = bytearray()
    for n, s in enumerate(steps):
        if not isinstance(s, dict):
            raise ValueError(f"шаг {n + 1}: ожидался объект")
        ms, names = s.get("ms"), s.get("buttons", [])
        if not isinstance(ms, int) or not 0 <= ms <= 0xFFFF:
            raise ValueError(f"шаг {n + 1}: длительность должна быть 0–65535 мс")
        if not isinstance(names, list) or not all(isinstance(b, str) and CODES.get(b) in _BUTTON_BITS for b in names):
            raise ValueError(f"шаг {n + 1}: недопустимая кнопка")
        trig = s.get("trigger_value", 0)
        if not isinstance(trig, int) or not 0 <= trig <= 0xFFFF:
            raise ValueError(f"шаг {n + 1}: trigger_value должен быть 0–65535")
        lx, ly = _pair(s, "ls", n)
        rx, ry = _pair(s, "rs", n)
        out += STEP.pack(ms, sum(CODES[b] for b in set(names)), trig, ly << 8 | lx, ry << 8 | rx)
    return bytes(out)


def present(doc: dict) -> list[tuple[int, int, dict]]:
    """[(слот, индекс, запись)] макросов, которые объявлены в записи и реально играются."""
    return [(s, i, r) for s, slot in enumerate(doc["slots"]) if slot["macros"]["flag"] == "enabled"
            for i, r in enumerate(slot["macros"]["records"])
            if KEYCODES.get(int(r["key_map"], 16)) in TRIGGERS and r["max_steps"]]


def _record(e: dict, i: int, n: int, where: str) -> dict:
    trigger, cycles, interval, name = e.get("trigger"), e.get("cycles", 1), e.get("interval_ms", 0), e.get("name", "")
    if trigger not in TRIGGERS:
        raise ValueError(f"{where}: недопустимая кнопка запуска")
    cycles = LOOP if cycles == "loop" else cycles
    if not isinstance(cycles, int) or not 1 <= cycles <= LOOP:
        raise ValueError(f"{where}: число повторов — от 1 или «цикл»")
    if not isinstance(interval, int) or not 0 <= interval <= 0xFFFF:
        raise ValueError(f"{where}: интервал должен быть 0–65535 мс")
    if not isinstance(name, str) or len(name.encode("utf-16-be")) > 32:
        raise ValueError(f"{where}: имя — не длиннее 16 символов")
    return dict(name=name, key_map=f"0x{CODES[trigger]:08x}", max_steps=n, offset=i * MACRO_AREA,
                cycles_num=cycles, interval_ms=interval)


def plan(doc: dict, entries: list[dict]) -> list[tuple[int, int, bytes]]:
    """Прописать в ``doc`` записи макросов ``entries`` (пустые ``steps`` удаляют макрос).

    Возвращает [(слот, индекс, байты шагов)] для записи во флеш. ``ValueError``,
    если контроллер такое не проиграет.
    """
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        raise ValueError("ожидался список макросов")
    import copy as _copy
    work = _copy.deepcopy(doc)          # изменения применяются только после успешной проверки
    jobs: list[tuple[int, int, bytes]] = []
    for e in entries:
        s, i, steps = e.get("slot"), e.get("macro"), e.get("steps")
        where = f"профиль {s + 1 if isinstance(s, int) else s}, макрос {i + 1 if isinstance(i, int) else i}"
        if type(s) is not int or type(i) is not int or s not in (0, 1, 2) or i not in (0, 1, 2, 3):
            raise ValueError(f"{where}: слоты 0–2, макросы 0–3")
        if any(s == js and i == ji for js, ji, _d in jobs):
            raise ValueError(f"{where}: указан дважды")
        if work["slots"][s]["flag"] != "enabled":
            raise ValueError(f"{where}: профиль не создан")
        if not isinstance(steps, list) or len(steps) > APP_MAX_STEPS:
            raise ValueError(f"{where}: шагов должно быть не больше {APP_MAX_STEPS}")
        try:
            data = encode_steps(steps)
        except ValueError as err:
            raise ValueError(f"{where}, {err}") from None
        rec = _record(e, i, len(steps), where) if steps else dict(
            name="", key_map="0x00000000", max_steps=0, offset=0, cycles_num=0, interval_ms=0)
        m = work["slots"][s]["macros"]
        m["records"][i].update(rec, gamepad_mode=work["gamepad_mode"], special_flag=0)
        m["flag"] = "enabled"
        jobs.append((s, i, data))
    for s in {s for s, _i, _d in jobs}:
        used = [(i, r["key_map"]) for slot, i, r in present(work) if slot == s]
        if len({k for _i, k in used}) != len(used):
            raise ValueError(f"профиль {s + 1}: два макроса на одной кнопке")
        # прошивка играет только макросы 0..total_cnt-1
        work["slots"][s]["macros"]["total_cnt"] = max((i + 1 for i, _k in used), default=0)
    doc.clear()
    doc.update(work)
    return jobs
