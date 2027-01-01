"""Проверка интерактивных элементов UI без реального нажатия (offscreen): ремап-редактор, запись макроса, диалог макроса.

Запуск: U2CONTROL_HOME=<временная папка> QT_QPA_PLATFORM=offscreen python tools/ui_smoke.py
Геймпад не изменяется (в геймпад ничего не пишется).
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from u2control import paths  # noqa: E402
from u2control.app import _apply_palette  # noqa: E402
from u2control.live import LiveState  # noqa: E402
from u2control.ui.main_window import MainWindow  # noqa: E402
from u2control.ui.pages.remap import RemapMacroDialog  # noqa: E402

app = QApplication(sys.argv[:1])
app.setQuitOnLastWindowClosed(False)
_apply_palette(app)
win = MainWindow()
win.resize(1240, 820)
win.show()


def pump(sec: float = 0.0) -> None:
    end = time.time() + sec
    while True:
        app.processEvents()
        if time.time() >= end:
            break
        time.sleep(0.005)


def wait_for(cond, timeout=15.0, what=""):
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    raise TimeoutError(what)


def expect(cond, text):
    if not cond:
        raise AssertionError(text)
    print("  OK:", text)


errors = []
try:
    wait_for(lambda: win.connected and win.doc is not None, 15, "connect")
    pump(0.3)

    # --- 1. Редактор ПК-ремапа
    print("1. ПК-ремап: редактор правил")
    win.navigate("remap")
    page = win.pages["remap"]
    pump(0.3)
    page.rule_list.setCurrentRow(0)       # A
    pump(0.05)
    page.type_cb.setCurrentIndex(page.type_cb.findData("key"))
    pump(0.05)
    expect(win.remap_cfg["rules"]["A"]["type"] == "key", "тип действия A = клавиша")
    page._bind.captured.emit("key", 0x43)   # C
    pump(0.05)
    expect(win.remap_cfg["rules"]["A"]["vk"] == 0x43, "клавиша A -> C")
    page.mode_cb.setCurrentIndex(page.mode_cb.findData("turbo"))
    pump(0.05)
    expect(win.remap_cfg["rules"]["A"]["mode"] == "turbo", "режим = турбо")
    page.rate_spin.setValue(25)
    pump(0.05)
    expect(win.remap_cfg["rules"]["A"]["rate_hz"] == 25, "частота турбо = 25 Гц")
    # вторая кнопка: мышь
    page.rule_list.setCurrentRow(1)       # B
    pump(0.05)
    page.type_cb.setCurrentIndex(page.type_cb.findData("mouse_button"))
    pump(0.05)
    page.mouse_cb.setCurrentIndex(page.mouse_cb.findData("right"))
    pump(0.05)
    expect(win.remap_cfg["rules"]["B"] == {"type": "mouse_button", "button": "right", "mode": "hold", "rate_hz": 20},
           "B = ПКМ (удержание)")
    # третья кнопка: колесо
    page.rule_list.setCurrentRow(2)       # X
    pump(0.05)
    page.type_cb.setCurrentIndex(page.type_cb.findData("wheel"))
    pump(0.05)
    page.wheel_cb.setCurrentIndex(page.wheel_cb.findData(-1))
    page.rate_spin.setValue(15)
    pump(0.05)
    expect(win.remap_cfg["rules"]["X"] == {"type": "wheel", "delta": -1, "rate_hz": 15}, "X = колесо вниз 15 Гц")
    # горячая клавиша
    page.hk_ctrl.setChecked(False)
    pump(0.05)
    expect(win.remap_cfg["hotkey"]["ctrl"] is False, "горячая клавиша без Ctrl")
    page.hk_ctrl.setChecked(True)
    page.hk_bind.captured.emit("key", 0x7A)   # F11
    pump(0.05)
    expect(win.remap_cfg["hotkey"]["vk"] == 0x7A and win.remap_cfg["hotkey"]["ctrl"], "горячая клавиша Ctrl+Shift+F11")
    # стик -> мышь
    w = page._stick_widgets["rs"]
    w["switch"].setChecked(True)
    w["dz"].slider.setValue(6)       # 30%
    w["speed"].slider.setValue(9)       # 500 px/s
    w["exp"].slider.setValue(20)     # 3.0
    pump(0.1)
    sm = win.remap_cfg["stick_mouse"]["rs"]
    expect(sm["enabled"] and abs(sm["deadzone"] - 0.3) < 1e-6 and sm["max_speed"] == 500 and abs(sm["exponent"] - 3.0) < 1e-6,
           f"правый стик -> мышь: {sm}")
    svc_cfg = win.remap_service._cfg
    expect(svc_cfg["rules"]["A"]["vk"] == 0x43 and svc_cfg["stick_mouse"]["rs"]["enabled"], "сервис ремапа получил новые настройки")
    saved = json.loads(paths.remap_file().read_text(encoding="utf-8"))
    expect(saved["rules"]["B"]["button"] == "right" and saved["hotkey"]["vk"] == 0x7A, "remap.json сохранён на диск")
    expect(page.rule_list.item(0).text().endswith("C · турбо 25 Гц"), f"список правил обновлён: {page.rule_list.item(0).text()!r}")

    print("2. Диалог макро-последовательности")
    dlg = RemapMacroDialog([], win)
    dlg.type_cb.setCurrentIndex(dlg.type_cb.findData("key"))
    dlg.bind.set_binding("key", 0x0D)          # Enter
    dlg.dur_spin.setValue(40)
    dlg._append()
    dlg.type_cb.setCurrentIndex(dlg.type_cb.findData("delay"))
    dlg.dur_spin.setValue(120)
    dlg._append()
    dlg.type_cb.setCurrentIndex(dlg.type_cb.findData("mouse_button"))
    dlg.mouse_cb.setCurrentIndex(dlg.mouse_cb.findData("left"))
    dlg.dur_spin.setValue(20)
    dlg._append()
    steps = dlg.result_steps()
    expect(steps == [{"type": "key", "vk": 13, "hold_ms": 40}, {"type": "delay", "ms": 120},
                     {"type": "mouse_button", "button": "left", "hold_ms": 20}], f"шаги собраны: {steps}")
    dlg._move(-1)   # выделен последний (mouse) -> поднять выше паузы? последний индекс 2 -> станет 1
    expect(dlg.result_steps()[1]["type"] == "mouse_button" and dlg.result_steps()[2]["type"] == "delay", "перемещение шага вверх")
    dlg._delete_selected()
    expect(len(dlg.result_steps()) == 2, "удаление шага")
    dlg.close()
    # назначить макрос кнопке Y
    page.rule_list.setCurrentRow(3)   # Y
    pump(0.05)
    page.type_cb.setCurrentIndex(page.type_cb.findData("macro"))
    pump(0.05)
    win.pages["remap"].cfg["rules"]["Y"]["steps"] = [{"type": "key", "vk": 13, "hold_ms": 40}]
    page._commit()
    page._load_rule_editor()
    expect(win.remap_cfg["rules"]["Y"]["type"] == "macro" and len(win.remap_cfg["rules"]["Y"]["steps"]) == 1,
           "Y = макро из одного шага")

    print("3. Запись макроса с геймпада (синтетические состояния)")
    win.navigate("macros")
    mp = win.pages["macros"]
    win.live_timer.stop()          # изолируем запись от реального XInput
    pump(0.3)
    mp._select_macro(1)
    pump(0.2)
    mp._start_recording()
    mp.on_live(LiveState(connected=True, buttons=frozenset({"A"})))
    pump(0.06)
    mp.on_live(LiveState(connected=True, buttons=frozenset({"A", "B"}), ls=(0.5, 0.0)))
    pump(0.06)
    mp.on_live(LiveState(connected=True, buttons=frozenset(), ls=(0.0, 1.0)))
    pump(0.06)
    mp.on_live(LiveState(connected=True, buttons=frozenset({"Up"})))
    pump(0.06)
    mp._stop_recording()
    pump(0.05)
    steps = mp._parse_table()
    expect(len(steps) == 4, f"записано 4 шага: {[(s['ms'], s['buttons'], s['ls']) for s in steps]}")
    expect(steps[0]["buttons"] == ["A"] and steps[1]["ms"] >= 40 and "A" in steps[1]["buttons"] and "B" in steps[1]["buttons"],
           "шаг 1 — A, шаг 2 — A+B (переход зафиксирован)")
    expect(180 <= steps[1]["ls"][0] <= 200 and steps[1]["rs"] == [127, 127], "стик в шаге: X вправо ~192, Y центр 127")
    expect(steps[2]["ls"][1] < 30, "левый стик вверх -> Y ~0")
    expect(steps[3]["buttons"] == ["Up"], "шаг 4 — крестовина вверх")
    expect(mp.dirty and mp.table.rowCount() == 4, "таблица заполнена, макрос помечен несохранённым")
    mp.on_hide()   # уход со страницы сбрасывает запись
    expect(not mp.recording, "запись остановлена при уходе со страницы")

    print("4. Настройки и бэкапы")
    win.navigate("settings")
    sp = win.pages["settings"]
    pump(0.2)
    before = (win.settings["start_minimized"], win.settings["minimize_to_tray"])
    sp.cb_start_min.setChecked(not before[0])
    sp.cb_tray.setChecked(not before[1])
    pump(0.05)
    expect((win.settings["start_minimized"], win.settings["minimize_to_tray"]) == (not before[0], not before[1]),
           "настройки трея переключаются")
    sp.cb_start_min.setChecked(before[0])
    sp.cb_tray.setChecked(before[1])
    expect(paths.settings_file().exists(), "settings.json записан")
    expect("Ctrl + Shift + F11" in sp.hotkey_lbl.text(), f"подпись горячей клавиши: {sp.hotkey_lbl.text()!r}")
    win.navigate("backup")
    bp = win.pages["backup"]
    pump(0.2)
    win.req.makeBackup.emit("")
    wait_for(lambda: bp.list.count() >= 1, 10, "бэкап создан")
    pump(0.2)
    expect(bp.list.count() == 1 and "активен" in bp.list.item(0).text(), f"бэкап создан и показан в списке: {bp.list.item(0).text()!r}")
    expect(bp.make_btn.isEnabled() and bp.restore_btn.isEnabled(), "кнопки бэкапа активны при подключённом геймпаде и выбранной копии")

    print("5. Страница «Кнопки»: виды спереди/сзади и зоны нажатия")
    win.navigate("buttons")
    bpage = win.pages["buttons"]
    pump(0.35)

    def hit(px, py):
        bpage.pad._update_transform()
        x = bpage.pad._ox + bpage.pad._scale * (40 + px)
        y = bpage.pad._oy + bpage.pad._scale * (40 + py)
        return bpage.pad._hit(QPointF(x, y))

    expect(bpage.pad.supports_back(), "фото задней стороны загружено")
    bpage._side_clicked("back")
    pump(0.05)
    expect(bpage.pad.side == "back" and bpage.side_buttons["back"].isChecked(), "переключатель открывает вид сзади")
    expect(hit(324, 440) == "P1", "вид сзади: левый лепесток = PR (P1)")
    expect(hit(840, 440) == "P2", "вид сзади: правый лепесток = PL (P2)")
    expect(hit(332, 50) == "P3", "вид сзади: малый бампер слева = L4 (P3)")
    expect(hit(846, 50) == "P4", "вид сзади: малый бампер справа = R4 (P4)")
    expect(hit(190, 95) == "LT" and hit(985, 100) == "RT", "вид сзади: курки LT и RT")
    bpage._select("P2")
    pump(0.05)
    expect(bpage.selected == "P2" and bpage.pad.side == "back", "выбор PL остаётся на виде сзади")
    bpage._select("A")
    pump(0.05)
    expect(bpage.selected == "A" and bpage.pad.side == "front", "выбор A переключает на вид спереди")
    expect(hit(932, 284) == "A", "вид спереди: кнопка A")
    expect(hit(319, 61) == "P3" and hit(853, 61) == "P4", "вид спереди: бейджи L4 и R4 кликабельны")
    expect(hit(35, 26) == "LT" and hit(660, 895) == "P1", "вид спереди: чипы LT и PR кликабельны")
    bpage._select("P3")
    pump(0.05)
    expect(bpage.pad.side == "front" and bpage.selected == "P3", "L4 можно выбрать и с лицевой стороны")

    print("\nUI SMOKE ПРОЙДЕН")
finally:
    pump(0.2)
    win.quit_app()
    pump(0.2)
