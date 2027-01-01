"""Сквозной тест на реальном геймпаде через приложение (offscreen): правки -> запись -> проверка -> восстановление.

Запуск: U2CONTROL_HOME=<временная папка> QT_QPA_PLATFORM=offscreen python tools/e2e_device.py <исходный backup.json>
"""
from __future__ import annotations

import copy
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtWidgets import QApplication  # noqa: E402

from u2control import config  # noqa: E402
from u2control.app import _apply_palette  # noqa: E402
from u2control.ui.main_window import MainWindow  # noqa: E402

ORIG_PATH = Path(sys.argv[1])
ORIG = json.loads(ORIG_PATH.read_text(encoding="utf-8"))
ORIG_RAW = bytes.fromhex(ORIG["raw_hex"])
ORIG_THEME = ORIG["theme"]

app = QApplication(sys.argv[:1])
app.setQuitOnLastWindowClosed(False)
_apply_palette(app)
win = MainWindow()
win.resize(1240, 820)
win.show()

events: list[tuple[str, str]] = []
backup_done: list[tuple[str, bool, str]] = []
macro_applied: list[tuple[bool, str]] = []
macro_reads: list[tuple] = []
themes: list[int] = []
win.worker.saveState.connect(lambda s, t: events.append((s, t)))
win.worker.backupDone.connect(lambda p, ok, m: backup_done.append((p, ok, m)))
win.worker.macroApplied.connect(lambda ok, m: macro_applied.append((ok, m)))
win.worker.macroRead.connect(lambda *a: macro_reads.append(a))
win.worker.themeChanged.connect(lambda t: themes.append(t))


def pump(sec: float = 0.0) -> None:
    end = time.time() + sec
    while True:
        app.processEvents()
        if time.time() >= end:
            break
        time.sleep(0.005)


def wait_for(cond, timeout: float = 20.0, what: str = "") -> bool:
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    raise TimeoutError(f"таймаут: {what}")


def saved_count() -> int:
    return sum(1 for s, _ in events if s == "saved")


def wait_saved(n0: int, what: str) -> None:
    wait_for(lambda: saved_count() > n0, 20, what)
    # убедиться, что после сохранения нет ошибки
    tail = events[-3:]
    if any(s == "error" for s, _ in tail):
        raise AssertionError(f"{what}: ошибка сохранения {tail}")


def read_device_raw() -> bytes:
    """Свежее чтение записи отдельным подключением (проверка, что всё во флеше геймпада).

    Читает до двух совпадающих подряд раз (защита от кратковременного устаревшего ответа
    при открытии второго HID-дескриптора сразу после сохранения).
    """
    from u2control.device import Ultimate2Device
    prev = None
    for _ in range(3):
        with Ultimate2Device.connect() as dev:
            raw = dev.read_config()
        if raw == prev:
            return raw
        prev = raw
        pump(0.1)
    return prev


def restore_original_direct() -> bool:
    """Гарантированное восстановление исходной записи/темы/макросов в обход приложения."""
    from u2control import macros as _macros
    from u2control.device import Ultimate2Device
    with Ultimate2Device.connect() as dev:
        cur = dev.read_config()
        theme = dev.get_theme()
        if cur == ORIG_RAW and theme == ORIG_THEME:
            return True
        doc = config.decode(ORIG_RAW)
        for item in ORIG.get("macros", []):
            dev.write_macro(doc["gamepad_mode"], int(item["slot"]), int(item["macro"]),
                            bytes.fromhex(item.get("steps_hex", "")))
        dev.write_config(ORIG_RAW)
        if ORIG_THEME in (2, 3, 4, 5):
            dev.set_theme(ORIG_THEME)
        return dev.read_config() == ORIG_RAW and dev.get_theme() == ORIG_THEME


def expect(cond: bool, text: str) -> None:
    if not cond:
        raise AssertionError(text)
    print("  OK:", text)


try:
    wait_for(lambda: win.connected and win.doc is not None, 15, "подключение к геймпаду")
    pump(0.5)
    expect(win.raw_value == ORIG_RAW, "текущая запись совпадает с исходным бэкапом")

    # --- 1. Переименование профиля
    print("1. Переименование профиля")
    n0 = saved_count()
    win.edit(lambda d: d["slots"][0].__setitem__("name", "Тест-имя"))
    wait_saved(n0, "переименование")
    expect(win.doc["slots"][0]["name"] == "Тест-имя", "doc: имя изменилось")
    expect(config.decode(read_device_raw())["slots"][0]["name"] == "Тест-имя", "флеш: имя изменилось")
    n0 = saved_count()
    win.edit(lambda d: d["slots"][0].__setitem__("name", "stok"))
    wait_saved(n0, "возврат имени")
    expect(config.decode(read_device_raw())["slots"][0]["name"] == "stok", "флеш: имя восстановлено")

    # --- 2. Кнопки и комбинация
    print("2. Кнопки")
    win.navigate("buttons")
    page = win.pages["buttons"]
    page._select("P1")
    expect(page.pad.side == "back", "выбор PR (P1) автоматически открывает вид сзади")
    n0 = saved_count()
    page._assign("A+B")
    wait_saved(n0, "комбинация P1")
    expect(config.decode(read_device_raw())["slots"][0]["mapping"]["P1"] == "A+B", "флеш: P1 = A+B")
    expect("A + B" in page.row_buttons["P1"].text(), "UI: список кнопок показывает A + B")
    n0 = saved_count()
    page._assign("None")
    wait_saved(n0, "сброс P1")
    expect(config.decode(read_device_raw())["slots"][0]["mapping"]["P1"] == "None", "флеш: P1 = None")
    page._select("P3")
    expect(page.pad.side == "back" and page.selected == "P3", "L4 (P3) остаётся на выбранной стороне (сзади)")
    page._side_clicked("front")
    page._select("A")
    expect(page.pad.side == "front", "выбор A возвращает вид спереди")

    # --- 3. Стики
    print("3. Стики")
    win.navigate("sticks")
    page = win.pages["sticks"]
    n0 = saved_count()
    page.sl_ls0.slider.setValue(21)       # 0..128, шаг 1 -> значение 21
    wait_saved(n0, "левый стик начало")
    expect(win.doc["slots"][0]["sticks"]["left_start"] == 21, "doc: left_start = 21")
    expect(config.decode(read_device_raw())["slots"][0]["sticks"]["left_start"] == 21, "флеш: left_start = 21")
    n0 = saved_count()
    page.sl_ls0.slider.setValue(17)
    wait_saved(n0, "возврат левого стика")

    # --- 4. Триггеры и feature-биты
    print("4. Триггеры")
    win.navigate("triggers")
    page = win.pages["triggers"]
    n0 = saved_count()
    page.cb_swap.setChecked(True)
    wait_saved(n0, "swap_triggers")
    expect("swap_triggers" in config.decode(read_device_raw())["slots"][0]["special"]["features"],
           "флеш: swap_triggers включён")
    n0 = saved_count()
    page.cb_swap.setChecked(False)
    wait_saved(n0, "swap_triggers off")
    expect("swap_triggers" not in config.decode(read_device_raw())["slots"][0]["special"]["features"],
           "флеш: swap_triggers выключен")

    # --- 5. Вибрация
    print("5. Вибрация")
    win.navigate("rumble")
    page = win.pages["rumble"]
    n0 = saved_count()
    page.sl_left.slider.setValue(5)       # 50%
    wait_saved(n0, "левый мотор 50%")
    expect(abs(win.doc["slots"][0]["rumble"]["left"] - 0.5) < 0.01, "doc: rumble.left = 0.5")
    expect(abs(config.decode(read_device_raw())["slots"][0]["rumble"]["left"] - 0.5) < 0.01, "флеш: rumble.left = 0.5")
    n0 = saved_count()
    page.sl_left.slider.setValue(0)
    wait_saved(n0, "левый мотор 0%")
    win.req.rumble.emit(0.1, 0.1)
    pump(0.6)

    # --- 6. Гироскоп
    print("6. Гироскоп")
    win.navigate("gyro")
    page = win.pages["gyro"]
    n0 = saved_count()
    page.type_cb.setCurrentIndex(page.type_cb.findData(1))
    wait_saved(n0, "гироскоп вкл")
    g = config.decode(read_device_raw())["slots"][0]["sixaxis"]
    expect(g["flag"] == "enabled" and g["mapping_type"] == 1, "флеш: гироскоп включён (правый стик)")
    expect(g["keys_map"] == "0x00008000" and g["sensitivity"] == 10 and g["dead_compensate"] == 40,
           "флеш: параметры гироскопа корректны")
    n0 = saved_count()
    page.type_cb.setCurrentIndex(page.type_cb.findData(0))
    wait_saved(n0, "гироскоп выкл")
    expect(config.decode(read_device_raw())["slots"][0]["sixaxis"]["flag"] == "disabled", "флеш: гироскоп выключен")
    n0 = saved_count()
    page._reset()
    wait_saved(n0, "сброс гироскопа")

    # --- 7. Подсветка
    print("7. Подсветка")
    win.navigate("leds")
    page = win.pages["leds"]
    t0 = len(themes)
    page._theme_clicked(2)
    wait_for(lambda: len(themes) > t0 and win.theme_value == 2, 10, "тема dynamic")
    expect(win.theme_value == 2, "тема подсветки = динамическая")
    n0 = saved_count()
    page.dyn_color.setColor("#112233")
    page.dyn_color.colorChanged.emit("#112233")
    wait_saved(n0, "цвет dynamic")
    expect(config.decode(read_device_raw())["slots"][0]["led_dynamic"]["color"] == "#112233", "флеш: цвет dynamic = #112233")
    t0 = len(themes)
    page._theme_clicked(5)
    wait_for(lambda: len(themes) > t0 and win.theme_value == 5, 10, "тема off")
    expect(win.theme_value == 5, "тема подсветки = выключена")

    # --- 8. Макрос
    print("8. Макросы")
    win.navigate("macros")
    page = win.pages["macros"]
    pump(0.4)
    page._select_macro(0)
    pump(0.2)
    page.name_edit.setText("Тест")
    page._form_changed()
    page.trigger_cb.setCurrentIndex(page.trigger_cb.findData("P1"))
    page._add_step()
    page._add_step()
    for r, txt in enumerate([("40", "A + Up", "0, 0", "255, 255"), ("60", "B", "127, 127", "127, 127")]):
        for c, val in enumerate(txt, start=1):
            page.table.item(r, c).setText(val)
    page._form_changed()
    m0 = len(macro_applied)
    page._save()
    wait_for(lambda: len(macro_applied) > m0, 30, "сохранение макроса")
    expect(macro_applied[-1][0], f"макрос сохранён: {macro_applied[-1][1]}")
    doc = config.decode(read_device_raw())
    rec = doc["slots"][0]["macros"]["records"][0]
    expect(rec["max_steps"] == 2 and rec["name"] == "Тест" and rec["key_map"] == "0x02000000"
           and doc["slots"][0]["macros"]["total_cnt"] == 1, "флеш: запись макроса корректна")
    expect(page.cache.get((0, 0), (None, None))[1] and len(page.cache[(0, 0)][1]) == 2, "UI: кэш шагов макроса обновлён")
    m0 = len(macro_reads)
    win.req.readMacro.emit(0, 0)
    wait_for(lambda: len(macro_reads) > m0, 10, "чтение макроса")
    ok, steps, err = macro_reads[-1][2], macro_reads[-1][3], macro_reads[-1][4]
    expect(ok and len(steps) == 2 and steps[0]["ms"] == 40 and set(steps[0]["buttons"]) == {"A", "Up"}
           and steps[0]["ls"] == [0, 0] and steps[0]["rs"] == [255, 255] and steps[1]["ms"] == 60,
           f"чтение шагов из флеша совпало: {steps}")
    # удаление через запрос
    m0 = len(macro_applied)
    page._pending_entry = {"slot": 0, "macro": 0, "steps": [], "_delete": True}
    win.req.applyMacro.emit({"slot": 0, "macro": 0, "steps": []})
    wait_for(lambda: len(macro_applied) > m0, 30, "удаление макроса")
    expect(macro_applied[-1][0], f"макрос удалён: {macro_applied[-1][1]}")
    doc = config.decode(read_device_raw())
    expect(doc["slots"][0]["macros"]["records"][0]["max_steps"] == 0
           and doc["slots"][0]["macros"]["total_cnt"] == 0, "флеш: макрос удалён")

    # --- 8b. Новый слот: правка автоматически создаёт профиль
    print("8b. Создание профиля из пустого слота")
    win.set_edit_slot(2)
    pump(0.2)
    expect(win.doc["slots"][2]["flag"] != "enabled", "слот 3 ещё не создан")
    win.navigate("gyro")
    page = win.pages["gyro"]
    pump(0.2)
    n0 = saved_count()
    page.type_cb.setCurrentIndex(page.type_cb.findData(2))   # гироскоп как левый стик
    wait_saved(n0, "создание слота 3 + гироскоп")
    doc = config.decode(read_device_raw())
    s2 = doc["slots"][2]
    expect(s2["flag"] == "enabled" and s2["name"] == "Профиль 3", "флеш: слот 3 создан с именем «Профиль 3»")
    expect(s2["mapping"]["A"] == "A" and s2["mapping"]["P1"] == "None", "флеш: маппинг по умолчанию")
    g = s2["sixaxis"]
    expect(g["flag"] == "enabled" and g["mapping_type"] == 2 and g["keys_map"] == "0x00008000"
           and g["trigger_mode"] == 1 and g["sensitivity"] == 10 and g["dead_compensate"] == 40,
           f"флеш: гироскоп слота 3 корректен: {g}")
    # правка другого раздела нового профиля (стики)
    win.navigate("sticks")
    page = win.pages["sticks"]
    pump(0.2)
    n0 = saved_count()
    page.sl_rs1.slider.setValue(120)
    wait_saved(n0, "стики слота 3")
    expect(config.decode(read_device_raw())["slots"][2]["sticks"]["right_end"] == 120,
           "флеш: right_end слота 3 = 120")
    win.set_edit_slot(0)
    pump(0.2)

    # --- 9. Восстановление исходного бэкапа
    print("9. Восстановление исходного бэкапа")
    b0 = len(backup_done)
    win.req.restoreBackup.emit(ORIG)
    wait_for(lambda: len(backup_done) > b0, 40, "восстановление бэкапа")
    expect(backup_done[-1][1], f"восстановление: {backup_done[-1][2]}")
    pump(0.5)
    expect(win.raw_value == ORIG_RAW, "запись в приложении равна исходной")
    expect(read_device_raw() == ORIG_RAW, "флеш: запись байт-в-байт равна исходной")
    expect(win.theme_value == ORIG_THEME, "тема подсветки восстановлена")
    print("\nВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
finally:
    try:
        pump(0.3)
        win.quit_app()
        pump(0.5)
    except Exception:
        pass
    # что бы ни случилось выше — вернуть геймпад в исходное состояние
    ok_restore = False
    last_exc = None
    for _attempt in range(3):
        try:
            if restore_original_direct():
                ok_restore = True
                break
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
        pump(0.4)
    print("Контрольное восстановление исходного состояния:", "OK" if ok_restore else f"НЕ УДАЛОСЬ ({last_exc})")
    if not ok_restore:
        sys.exit(2)
