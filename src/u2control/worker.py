"""Фоновый воркер устройства: подключение, чтение/запись конфигурации, макросы, бэкапы.

Живёт в отдельном QThread. UI общается через сигналы ``DeviceRequests`` (в очередь)
и принимает результаты по сигналам воркера.
"""
from __future__ import annotations

import copy
import json
import time
from contextlib import contextmanager
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal, Slot

from . import config, lighting, macros, paths
from .device import DeviceError, Ultimate2Device, find_config_interfaces
from .hidwin import HidError
from .live import XInputReader

AUTOSAVE_MS = 400
MONITOR_MS = 2000
ANIMATION_MS = 45          # период кадров программных эффектов подсветки (~22 кадра/с)


class DeviceRequests(QObject):
    """Сигналы-запросы из UI к воркеру (ставятся в очередь его потока)."""

    edit = Signal(object)          # fn(doc) -> None
    flush = Signal()
    setTheme = Signal(int)
    setActiveSlot = Signal(int)    # сделать профиль 0..2 активным (cur_slot в записи геймпада)
    setEffect = Signal(object)     # настройки программного эффекта подсветки (dict)
    applyMacro = Signal(dict)
    readMacro = Signal(int, int)
    makeBackup = Signal(str)       # путь или "" для папки по умолчанию
    restoreBackup = Signal(dict)
    refresh = Signal()
    rumble = Signal(float, float)
    shutdown = Signal()


class DeviceWorker(QObject):
    connectedChanged = Signal(bool, dict)
    recordChanged = Signal(object, bytes)
    docEdited = Signal(object)
    saveState = Signal(str, str)        # состояние, текст
    themeChanged = Signal(int)
    effectActive = Signal(bool)         # эффект подсветки включён/выключен (в т.ч. автоотключение)
    backupDone = Signal(str, bool, str)
    macroApplied = Signal(bool, str)
    macroRead = Signal(int, int, bool, object, str)
    infoChanged = Signal(dict)
    errorOccurred = Signal(str)

    def __init__(self):
        super().__init__()
        self.device: Ultimate2Device | None = None
        self.base_raw: bytes | None = None
        self.doc: dict | None = None
        self.theme: int | None = None
        self.status: dict = {}
        self._timer: QTimer | None = None
        self._monitor: QTimer | None = None
        self._tick_count = 0
        self._xi = XInputReader()
        self._busy_op = False
        # программный эффект подсветки (анимация в RAM геймпада)
        self._anim_cfg: dict = lighting.normalize_effect(None)
        self._anim_timer: QTimer | None = None
        self._anim_phase = 0.0
        self._anim_last_tick: float | None = None
        self._anim_dirty_ram = False
        self._anim_stream_slot: int | None = None
        self._anim_suspend = 0

    # ------------------------------------------------------------- запуск
    @Slot()
    def start(self) -> None:
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._flush)
        self._monitor = QTimer(self)
        self._monitor.timeout.connect(self._on_monitor)
        self._monitor.start(MONITOR_MS)
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(ANIMATION_MS)
        self._anim_timer.timeout.connect(self._anim_tick)
        self._try_connect()

    @Slot()
    def shutdown(self) -> None:
        if self._timer is not None:
            self._timer.stop()
        if self._monitor is not None:
            self._monitor.stop()
        # вернуть в RAM сохранённые статические цвета, чтобы геймпад не остался с кадром анимации
        if self._anim_timer is not None:
            self._anim_timer.stop()
        self._anim_pause_restore()
        self._close_device()
        self.thread().quit()

    # ------------------------------------------------------------- подключение
    def _close_device(self) -> None:
        if self._anim_timer is not None:
            self._anim_timer.stop()
        self._anim_last_tick = None
        self._anim_dirty_ram = False
        self._anim_stream_slot = None
        if self.device is not None:
            try:
                self.device.close()
            except Exception:
                pass
        self.device = None
        self.base_raw = None
        self.doc = None
        self.theme = None

    def _drop(self, message: str) -> None:
        had = self.device is not None
        self._close_device()
        if self._timer is not None:
            self._timer.stop()
        if had:
            self.connectedChanged.emit(False, {"message": message})
        self.saveState.emit("off", message)

    def _try_connect(self) -> bool:
        infos = find_config_interfaces()
        if not infos:
            return False
        dev = None
        for inf in infos:
            try:
                dev = Ultimate2Device(inf)
                break
            except (DeviceError, HidError, OSError):
                continue
        if dev is None:
            return False
        try:
            status = dev.read_status()
            raw = dev.read_config()
            theme = dev.get_theme()
        except Exception as err:
            try:
                dev.close()
            except Exception:
                pass
            return False
        self.device = dev
        self.base_raw = raw
        self.doc = config.decode(raw)
        self.theme = theme
        self.status = status
        if self._timer is not None:
            self._timer.stop()
        self.connectedChanged.emit(True, status)
        self.themeChanged.emit(theme if theme is not None else 0)
        self.recordChanged.emit(copy.deepcopy(self.doc), raw)
        self.saveState.emit("saved", "Подключено")
        if self._anim_cfg.get("enabled"):
            self._resume_effect_after_connect()
        return True

    def _on_monitor(self) -> None:
        if self._busy_op:
            return
        if self.device is not None:
            # проверяем, что интерфейс ещё на месте
            try:
                present = any(i.path == self.device.hid_info.path for i in find_config_interfaces())
            except Exception:
                present = False
            if not present:
                self._drop("Геймпад отключён")
                return
            self._tick_count += 1
            if self._tick_count % 8 == 0:
                try:
                    pad = self.device.pad_status()
                    if pad:
                        self.status.update({"battery": pad["battery"], "firmware": pad["firmware"],
                                            "edition": pad["edition"]})
                        self.infoChanged.emit(dict(self.status))
                except Exception:
                    pass
        else:
            self._try_connect()

    # ------------------------------------------------------------- программные эффекты подсветки
    def _anim_slot(self) -> int | None:
        """Активный слот, в LED-секцию которого можно писать кадры анимации."""
        if self.doc is None:
            return None
        cur = self.doc.get("cur_slot")
        if cur in (0, 1, 2):
            slot = self.doc["slots"][cur]
            if slot["flag"] == "enabled" and slot["led_single"]["flag"] == "enabled":
                return cur
        return None

    @contextmanager
    def _anim_guard(self):
        """Остановить анимацию и вернуть в RAM статические цвета на время операций с записью.

        Внутри guard-а читать/писать конфигурацию безопасно: флеш и RAM снова совпадают
        с ``base_raw``, а после выхода анимация продолжится (если включена).
        """
        self._anim_suspend += 1
        if self._anim_suspend == 1:
            self._anim_pause_restore()
        try:
            yield
        finally:
            self._anim_suspend -= 1
            if self._anim_suspend == 0 and self._anim_cfg.get("enabled"):
                self._anim_resume()

    def _anim_pause_restore(self) -> None:
        """Остановить таймер и вернуть в RAM сохранённые во флеше цвета (без commit)."""
        if self._anim_timer is not None:
            self._anim_timer.stop()
        self._anim_last_tick = None
        if not self._anim_dirty_ram:
            return
        slot = self._anim_stream_slot
        self._anim_dirty_ram = False
        if self.device is None or self.base_raw is None or slot is None:
            return
        try:
            saved = config.decode(self.base_raw)["slots"][slot]["led_single"]["colors"]
            self.device.write_led_stream(slot, saved)
        except Exception:
            self._anim_dirty_ram = True

    def _anim_resume(self) -> None:
        """Включить тему 4 и запустить таймер анимации, если эффект активен."""
        if self._anim_suspend or not self._anim_cfg.get("enabled"):
            return
        if self.device is None or self.doc is None or self.base_raw is None or self._busy_op:
            return
        if self._anim_slot() is None or self._anim_timer is None:
            return
        if self.theme != 4:
            try:
                self.device.set_theme(4)
                self.theme = 4
                self.themeChanged.emit(4)
            except Exception as err:  # noqa: BLE001
                self._io_failed(err, "тема подсветки")
                return
        if not self._anim_timer.isActive():
            self._anim_last_tick = None
            self._anim_timer.start(ANIMATION_MS)

    def _anim_tick(self) -> None:
        if self._anim_suspend or not self._anim_cfg.get("enabled"):
            return
        if self.device is None or self.doc is None or self.base_raw is None or self._busy_op:
            return
        slot = self._anim_slot()
        if slot is None:
            return
        if self.theme != 4:
            try:
                self.device.set_theme(4)
                self.theme = 4
                self.themeChanged.emit(4)
            except Exception as err:  # noqa: BLE001
                if self._anim_timer is not None:
                    self._anim_timer.stop()
                self._io_failed(err, "тема подсветки")
                return
        now = time.monotonic()
        if self._anim_last_tick is not None:
            dt = max(0.0, min(0.25, now - self._anim_last_tick))
            self._anim_phase = (self._anim_phase + dt * lighting.effect_rate(self._anim_cfg["speed"])) % 1.0
        self._anim_last_tick = now
        try:
            colors = lighting.render_effect(self._anim_cfg["effect"], self._anim_phase, self._anim_cfg)
            self.device.write_led_stream(slot, colors)
        except Exception as err:  # noqa: BLE001
            self._anim_dirty_ram = False
            if self._anim_timer is not None:
                self._anim_timer.stop()
            self._io_failed(err, "анимация подсветки")
            return
        self._anim_dirty_ram = True
        self._anim_stream_slot = slot

    def _ensure_effect_active(self, slot: int) -> None:
        """Сделать профиль ``slot`` активным, включить его led_single и запустить эффект."""
        if self.device is None or self.doc is None or self.base_raw is None:
            return
        if slot not in (0, 1, 2):
            slot = 0
        changed = False
        s = self.doc["slots"][slot]
        if s["flag"] != "enabled":
            config.default_slot(self.doc, slot, f"Профиль {slot + 1}")
            changed = True
        elif s["led_single"]["flag"] != "enabled":
            dflt = copy.deepcopy(self.doc)
            config.default_slot(dflt, slot, s["name"] or f"Профиль {slot + 1}")
            self.doc["slots"][slot]["led_single"] = dflt["slots"][slot]["led_single"]
            changed = True
        if self.doc.get("cur_slot") != slot:
            self.doc["cur_slot"] = slot
            changed = True
        if changed:
            with self._anim_guard():
                self._flush_locked()
        else:
            self._anim_resume()

    def _resume_effect_after_connect(self) -> None:
        if not self._anim_cfg.get("enabled") or self.doc is None:
            return
        cur = self.doc.get("cur_slot")
        active = cur if (cur in (0, 1, 2) and self.doc["slots"][cur]["flag"] == "enabled") else None
        slot = active if active is not None else int(self._anim_cfg.get("slot", 0))
        self._anim_phase = 0.0
        self._anim_last_tick = None
        self._ensure_effect_active(slot)

    @Slot(object)
    def set_effect(self, raw) -> None:
        """Включить/выключить/обновить программный эффект подсветки."""
        cfg = lighting.normalize_effect(raw)
        activate = bool(raw.get("activate")) if isinstance(raw, dict) else False
        was = bool(self._anim_cfg.get("enabled"))
        old_effect = self._anim_cfg.get("effect")
        if not cfg["enabled"]:
            self._anim_cfg = cfg
            if was:
                self._anim_pause_restore()
                self._anim_phase = 0.0
                self._anim_last_tick = None
                self.effectActive.emit(False)
            return
        if not was:
            self._anim_cfg = cfg
            self._anim_phase = 0.0
            self._anim_last_tick = None
            self.effectActive.emit(True)
            if self.device is not None and self.doc is not None and self.base_raw is not None:
                self._ensure_effect_active(cfg["slot"])
            return
        # эффект уже включён — обновляем параметры на лету
        self._anim_cfg = cfg
        if old_effect != cfg["effect"]:
            self._anim_phase = 0.0
            self._anim_last_tick = None
        if self.device is None or self.doc is None or self.base_raw is None:
            return
        if activate and self.doc.get("cur_slot") != cfg["slot"]:
            self._ensure_effect_active(cfg["slot"])
        else:
            self._anim_resume()

    def _io_failed(self, err: Exception, what: str) -> None:
        msg = f"Ошибка ({what}): {err}"
        self.errorOccurred.emit(msg)
        if isinstance(err, (DeviceError, HidError, OSError)):
            self._drop("Связь с геймпадом потеряна")

    # ------------------------------------------------------------- правки и автосохранение
    @Slot(object)
    def apply_edit(self, fn) -> None:
        if self.device is None or self.doc is None:
            self.errorOccurred.emit("Геймпад не подключён — изменение не применено")
            return
        try:
            fn(self.doc)
        except Exception as err:
            self.errorOccurred.emit(f"Некорректное значение: {err}")
            return
        self.docEdited.emit(copy.deepcopy(self.doc))
        if self._timer is not None:
            self._timer.start(AUTOSAVE_MS)

    @Slot()
    def flush(self) -> None:
        if self._timer is not None and self._timer.isActive():
            self._timer.stop()
        self._flush()

    def _flush(self) -> None:
        if self.device is None or self.doc is None or self.base_raw is None or self._busy_op:
            return
        with self._anim_guard():
            self._flush_locked()

    def _flush_locked(self) -> None:
        if self.device is None or self.doc is None or self.base_raw is None or self._busy_op:
            return
        try:
            new_raw, changed = config.encode(self.doc, self.base_raw)
        except Exception as err:
            self.saveState.emit("error", f"Ошибка кодирования: {err}")
            return
        if not changed:
            return
        span = config.changed_span(self.base_raw, new_raw)
        if span is None:
            return
        self.saveState.emit("saving", "Сохранение…")
        self._busy_op = True
        try:
            self.device.write_config(new_raw, *span)
            back = self.device.read_config()
        except Exception as err:
            self._busy_op = False
            self._io_failed(err, "запись")
            return
        self._busy_op = False
        if not config.same(new_raw, back, span):
            self.saveState.emit("error", "Геймпад сохранил не всё — данные перечитаны")
            self.base_raw = back
            self.doc = config.decode(back)
            self.recordChanged.emit(copy.deepcopy(self.doc), back)
            return
        self.base_raw = back
        self.doc = config.decode(back)
        self.recordChanged.emit(copy.deepcopy(self.doc), back)
        self.saveState.emit("saved", "Сохранено в геймпад")

    # ------------------------------------------------------------- тема подсветки
    @Slot(int)
    def set_theme(self, theme: int) -> None:
        with self._anim_guard():
            self._set_theme_locked(theme)

    def _set_theme_locked(self, theme: int) -> None:
        if self.device is None:
            self.errorOccurred.emit("Геймпад не подключён")
            return
        self._busy_op = True
        try:
            self.device.set_theme(theme)
            got = self.device.get_theme()
        except Exception as err:
            self._busy_op = False
            self._io_failed(err, "смена темы подсветки")
            return
        self._busy_op = False
        self.theme = got if got is not None else theme
        self.themeChanged.emit(self.theme)

    @Slot(int)
    def set_active_slot(self, slot: int) -> None:
        with self._anim_guard():
            self._set_active_slot_locked(slot)

    def _set_active_slot_locked(self, slot: int) -> None:
        """Сделать профиль ``slot`` (0..2) активным: записать cur_slot в запись и сохранить во флеш."""
        if self.device is None or self.doc is None or self.base_raw is None:
            self.errorOccurred.emit("Геймпад не подключён")
            return
        if slot not in (0, 1, 2):
            return
        if self._timer is not None and self._timer.isActive():
            self._timer.stop()
            self._flush()
        if self.device is None or self.doc is None or self.base_raw is None:
            return
        if self.doc["slots"][slot]["flag"] != "enabled":
            self.errorOccurred.emit(f"Профиль {slot + 1} не создан — активировать нечего")
            return
        if self.doc.get("cur_slot") == slot:
            return
        new_doc = copy.deepcopy(self.doc)
        new_doc["cur_slot"] = slot
        try:
            new_raw, changed = config.encode(new_doc, self.base_raw)
        except Exception as err:  # noqa: BLE001
            self.errorOccurred.emit(f"Ошибка подготовки активации профиля: {err}")
            return
        if not changed:
            return
        span = config.changed_span(self.base_raw, new_raw)
        if span is None:
            return
        self._busy_op = True
        self.saveState.emit("saving", f"Активация профиля {slot + 1}…")
        try:
            self.device.write_config(new_raw, *span)
            back = self.device.read_config()
        except Exception as err:  # noqa: BLE001
            self._busy_op = False
            self._io_failed(err, "активация профиля")
            return
        self._busy_op = False
        self.base_raw = back
        self.doc = config.decode(back)
        self.recordChanged.emit(copy.deepcopy(self.doc), back)
        self.saveState.emit("saved", f"Профиль {slot + 1} активирован")

    # ------------------------------------------------------------- макросы
    @Slot(dict)
    def apply_macro(self, entry: dict) -> None:
        with self._anim_guard():
            self._apply_macro_locked(entry)

    def _apply_macro_locked(self, entry: dict) -> None:
        if self.device is None or self.doc is None or self.base_raw is None:
            self.errorOccurred.emit("Геймпад не подключён")
            self.macroApplied.emit(False, "Геймпад не подключён")
            return
        # сначала сохраняем отложенные правки
        if self._timer is not None and self._timer.isActive():
            self._timer.stop()
            self._flush()
        if self.device is None or self.doc is None or self.base_raw is None:
            self.macroApplied.emit(False, "Связь с геймпадом потеряна")
            return
        if self.doc["gamepad_mode"] != 3:
            msg = "Макросы пишутся только в режиме Windows/XInput (переключатель режима на геймпаде)"
            self.errorOccurred.emit(msg)
            self.macroApplied.emit(False, msg)
            return
        new_doc = copy.deepcopy(self.doc)
        s_idx = entry.get("slot") if isinstance(entry, dict) else None
        if isinstance(s_idx, int) and s_idx in (0, 1, 2) and new_doc["slots"][s_idx]["flag"] != "enabled":
            config.default_slot(new_doc, s_idx, f"Профиль {s_idx + 1}")   # первый макрос создаёт профиль
        try:
            jobs = macros.plan(new_doc, [entry])
        except ValueError as err:
            self.errorOccurred.emit(str(err))
            self.macroApplied.emit(False, str(err))
            return
        mode = self.doc["gamepad_mode"]
        original_raw = self.base_raw
        self._busy_op = True
        self.saveState.emit("saving", "Запись макроса…")
        try:
            # 1) скрыть макрос в записи, чтобы прошивка не играла старую/стёртую область
            off_doc = copy.deepcopy(self.doc)
            for s, i, _steps in jobs:
                off_doc["slots"][s]["macros"]["records"][i]["max_steps"] = 0
            off_raw, changed = config.encode(off_doc, self.base_raw)
            if changed:
                self.device.write_config(off_raw)
                back = self.device.read_config()
                if not config.same(off_raw, back):
                    raise DeviceError("проверка записи после скрытия макроса не прошла")
                self.base_raw = back
                self.doc = config.decode(back)
            # 2) шаги во флеш
            for s, i, steps in jobs:
                self.device.write_macro(mode, s, i, steps)
                if steps and self.device.read_macro(mode, s, i, len(steps)) != steps:
                    raise DeviceError("шаги макроса не совпали после записи")
            # 3) новая запись конфигурации
            new_raw, changed = config.encode(new_doc, self.base_raw)
            if changed:
                self.device.write_config(new_raw)
                back = self.device.read_config()
                if not config.same(new_raw, back):
                    raise DeviceError("запись не подтвердилась после сохранения макроса")
                self.base_raw = back
                self.doc = config.decode(back)
            else:
                back = self.base_raw
        except Exception as err:
            # откат записи конфигурации
            try:
                if self.device is not None:
                    self.device.write_config(original_raw)
                    back = self.device.read_config()
                    self.base_raw = back
                    self.doc = config.decode(back)
                    self.recordChanged.emit(copy.deepcopy(self.doc), back)
            except Exception:
                pass
            self._busy_op = False
            self.saveState.emit("error", "Не удалось записать макрос")
            self._io_failed(err, "запись макроса")
            self.macroApplied.emit(False, f"Не удалось записать макрос: {err}")
            return
        self._busy_op = False
        self.recordChanged.emit(copy.deepcopy(self.doc), back)
        self.saveState.emit("saved", "Сохранено в геймпад")
        self.macroApplied.emit(True, "Макрос записан в геймпад")

    @Slot(int, int)
    def read_macro(self, slot: int, macro: int) -> None:
        if self.device is None or self.doc is None:
            self.macroRead.emit(slot, macro, False, None, "Геймпад не подключён")
            return
        rec = self.doc["slots"][slot]["macros"]["records"][macro]
        if not rec.get("max_steps"):
            self.macroRead.emit(slot, macro, True, [], "")
            return
        if self.doc["gamepad_mode"] != 3:
            self.macroRead.emit(slot, macro, False, None, "Чтение шагов доступно в режиме Windows/XInput")
            return
        self._busy_op = True
        try:
            size = min(rec["max_steps"], macros.MAX_STEPS) * macros.STEP.size
            data = self.device.read_macro(self.doc["gamepad_mode"], slot, macro, size)
            steps = macros.decode_steps(data)
        except Exception as err:
            self._busy_op = False
            self.macroRead.emit(slot, macro, False, None, str(err))
            self._io_failed(err, "чтение макроса")
            return
        self._busy_op = False
        self.macroRead.emit(slot, macro, True, steps, "")

    # ------------------------------------------------------------- бэкапы
    @Slot(str)
    def make_backup(self, path_str: str) -> None:
        with self._anim_guard():
            self._make_backup_locked(path_str)

    def _make_backup_locked(self, path_str: str) -> None:
        if self.device is None:
            self.backupDone.emit("", False, "Геймпад не подключён")
            return
        self._busy_op = True
        try:
            backup = self.device.read_backup()
            status = self.device.read_status()
        except Exception as err:
            self._busy_op = False
            self.backupDone.emit("", False, f"Не удалось прочитать конфигурацию: {err}")
            self._io_failed(err, "чтение для бэкапа")
            return
        self._busy_op = False
        if path_str and path_str.lower().endswith(".json"):
            path = Path(path_str)
            path.parent.mkdir(parents=True, exist_ok=True)
        else:
            out_dir = Path(path_str) if path_str else paths.default_backup_dir()
            out_dir.mkdir(parents=True, exist_ok=True)
            path = out_dir / time.strftime("backup_%Y%m%d_%H%M%S.json")
            n = 2
            while path.exists():
                path = out_dir / time.strftime(f"backup_%Y%m%d_%H%M%S_{n}.json")
                n += 1
        data = {"format": "u2control-backup", "version": 1, "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                "device": status.get("instance", ""), "status": status, **backup}
        try:
            path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception as err:
            self.backupDone.emit("", False, f"Не удалось сохранить файл: {err}")
            return
        self.backupDone.emit(str(path), True, "Резервная копия сохранена")

    @Slot(dict)
    def restore_backup(self, backup: dict) -> None:
        was = bool(self._anim_cfg.get("enabled"))
        with self._anim_guard():
            if was:
                self._anim_cfg["enabled"] = False
            ok = self._restore_backup_locked(backup)
            if was and not ok:
                self._anim_cfg["enabled"] = True
            elif was and ok:
                self.effectActive.emit(False)

    def _restore_backup_locked(self, backup: dict) -> bool:
        if self.device is None or self.doc is None or self.base_raw is None:
            self.errorOccurred.emit("Геймпад не подключён")
            self.backupDone.emit("", False, "Геймпад не подключён")
            return False
        try:
            raw = bytes.fromhex(backup["raw_hex"])
            if len(raw) != config.CFG_SIZE:
                raise ValueError("неверный размер записи")
            config.decode(raw)
        except Exception as err:
            self.backupDone.emit("", False, f"Некорректный файл бэкапа: {err}")
            return False
        if self._timer is not None:
            self._timer.stop()
        original_raw = self.base_raw
        self._busy_op = True
        self.saveState.emit("saving", "Восстановление из бэкапа…")
        try:
            # автоматическая копия текущего состояния перед восстановлением
            try:
                cur_backup = self.device.read_backup()
                auto = paths.default_backup_dir() / time.strftime("auto_before_restore_%Y%m%d_%H%M%S.json")
                auto.write_text(json.dumps({"format": "u2control-backup", "version": 1,
                                            "created": time.strftime("%Y-%m-%d %H:%M:%S"), **cur_backup},
                                           ensure_ascii=False, indent=1), encoding="utf-8")
            except Exception:
                pass
            doc = config.decode(raw)
            mode = doc["gamepad_mode"]
            macro_list = backup.get("macros") or []
            # 1) скрыть все макросы в текущей записи
            off = copy.deepcopy(self.doc)
            for slot in off["slots"]:
                for rec in slot["macros"]["records"]:
                    rec["max_steps"] = 0
            off_raw, changed = config.encode(off, self.base_raw)
            if changed:
                self.device.write_config(off_raw)
                back = self.device.read_config()
                if not config.same(off_raw, back):
                    raise DeviceError("не удалось подготовить запись к восстановлению")
                self.base_raw = back
                self.doc = config.decode(back)
            # 2) шаги макросов из бэкапа
            for item in macro_list:
                if mode != 3:
                    break
                s, i = int(item["slot"]), int(item["macro"])
                steps = bytes.fromhex(item.get("steps_hex", ""))
                self.device.write_macro(mode, s, i, steps)
                if steps and self.device.read_macro(mode, s, i, len(steps)) != steps:
                    raise DeviceError(f"шаги макроса {s + 1}/{i + 1} не совпали")
            # 3) сама запись
            self.device.write_config(raw)
            back = self.device.read_config()
            if back != raw:
                raise DeviceError("запись после восстановления отличается от файла бэкапа")
            self.base_raw = back
            self.doc = config.decode(back)
            # 4) тема подсветки
            theme = backup.get("theme")
            if isinstance(theme, int) and theme in (2, 3, 4, 5):
                self.device.set_theme(theme)
                self.theme = theme
        except Exception as err:
            try:
                if self.device is not None:
                    self.device.write_config(original_raw)
                    back = self.device.read_config()
                    self.base_raw = back
                    self.doc = config.decode(back)
                    self.recordChanged.emit(copy.deepcopy(self.doc), back)
            except Exception:
                pass
            self._busy_op = False
            self.saveState.emit("error", "Восстановление не удалось")
            self._io_failed(err, "восстановление из бэкапа")
            self.backupDone.emit("", False, f"Не удалось восстановить: {err}")
            return False
        self._busy_op = False
        self.recordChanged.emit(copy.deepcopy(self.doc), back)
        self.themeChanged.emit(self.theme if self.theme is not None else 0)
        self.saveState.emit("saved", "Восстановлено из бэкапа")
        self.backupDone.emit("", True, "Конфигурация восстановлена из бэкапа")
        return True

    # ------------------------------------------------------------- прочее
    @Slot()
    def refresh(self) -> None:
        with self._anim_guard():
            self._refresh_locked()

    def _refresh_locked(self) -> None:
        if self.device is None:
            return
        if self._timer is not None:
            self._timer.stop()
        self._busy_op = True
        try:
            raw = self.device.read_config()
            theme = self.device.get_theme()
            status = self.device.read_status()
        except Exception as err:
            self._busy_op = False
            self._io_failed(err, "чтение")
            return
        self._busy_op = False
        self.base_raw = raw
        self.doc = config.decode(raw)
        self.theme = theme
        self.status = status
        self.connectedChanged.emit(True, status)
        self.themeChanged.emit(theme if theme is not None else 0)
        self.recordChanged.emit(copy.deepcopy(self.doc), raw)
        self.saveState.emit("saved", "Данные перечитаны с геймпада")

    @Slot(float, float)
    def rumble(self, left: float, right: float) -> None:
        state = self._xi.poll()
        if state.connected:
            self._xi.rumble(left, right, 0.35)
