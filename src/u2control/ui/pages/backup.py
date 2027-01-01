"""Страница «Бэкап»: резервные копии конфигурации геймпада, восстановление, импорт/экспорт."""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox,
                               QPushButton, QVBoxLayout)

from ... import config, paths
from ..labels import THEME_LABELS, firmware_label, led_preview
from ..theme import GREEN, MUTED, RED
from ..widgets import Card, divider, hint
from .base import BasePage


class BackupPage(BasePage):
    allow_disconnected = True

    def __init__(self, window):
        super().__init__(window, "Бэкап и восстановление",
                         "Полная копия конфигурации геймпада: запись 1592 байта, тема подсветки и шаги макросов. "
                         "Перед восстановлением автоматически сохраняется текущее состояние.")

    def build(self) -> None:
        # --- текущая конфигурация
        cur = Card()
        cur.add_title("Текущая конфигурация")
        self.info_lbl = QLabel("—")
        self.info_lbl.setObjectName("value")
        self.info_lbl.setWordWrap(True)
        self.info_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        cur.body.addWidget(self.info_lbl)
        btns = QHBoxLayout()
        btns.setSpacing(8)
        self.make_btn = QPushButton("Создать резервную копию")
        self.make_btn.setProperty("primary", True)
        self.make_btn.clicked.connect(lambda: self.window.req.makeBackup.emit(""))
        self.export_btn = QPushButton("Сохранить копию в файл…")
        self.export_btn.clicked.connect(self._export)
        btns.addWidget(self.make_btn)
        btns.addWidget(self.export_btn)
        btns.addStretch(1)
        cur.body.addLayout(btns)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        cur.body.addWidget(self.msg)
        self.body.addWidget(cur)

        # --- список бэкапов
        lst = Card()
        lst.add_title("Сохранённые резервные копии")
        lst.body.addWidget(hint(f"Папка бэкапов: {paths.default_backup_dir()}"))
        self.list = QListWidget()
        self.list.setMinimumHeight(190)
        self.list.currentRowChanged.connect(lambda _r: self._selection_changed())
        self.list.itemDoubleClicked.connect(lambda _i: self._restore_from_list())
        lst.body.addWidget(self.list)
        self.details = hint("", True)
        lst.body.addWidget(self.details)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.restore_btn = QPushButton("Восстановить выбранную копию")
        self.restore_btn.setProperty("primary", True)
        self.restore_btn.clicked.connect(self._restore_from_list)
        self.import_btn = QPushButton("Восстановить из файла…")
        self.import_btn.clicked.connect(self._import_and_restore)
        self.open_btn = QPushButton("Открыть папку")
        self.open_btn.clicked.connect(self._open_folder)
        self.refresh_btn = QPushButton("Обновить список")
        self.refresh_btn.clicked.connect(self.refresh_backups)
        for b in (self.restore_btn, self.import_btn, self.open_btn, self.refresh_btn):
            row.addWidget(b)
        row.addStretch(1)
        lst.body.addLayout(row)
        self.body.addWidget(lst)
        self.body.addWidget(hint(
            "Восстановление заменяет запись конфигурации, шаги макросов и тему подсветки целиком. Кнопки, маппинг, "
            "мёртвые зоны, вибрация, гироскоп, LED-цвета и макросы вернутся к состоянию из копии. "
            "Прошивка геймпада не затрагивается."))
        self.body.addStretch(1)
        self.refresh_backups()

    # ------------------------------------------------------------ список файлов
    def refresh_backups(self) -> None:
        selected = self.list.currentItem().data(Qt.UserRole) if self.list.currentItem() else None
        self.list.clear()
        folder = paths.default_backup_dir()
        files = sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True) if folder.exists() else []
        for f in files:
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                created = data.get("created", "")
                raw = bytes.fromhex(data.get("raw_hex", ""))
                doc = config.decode(raw) if len(raw) == config.CFG_SIZE else None
                active = ""
                if doc:
                    cur = doc.get("cur_slot")
                    if cur in (0, 1, 2) and doc["slots"][cur]["flag"] == "enabled":
                        active = f" · активен: {cur + 1} «{doc['slots'][cur]['name']}»"
                text = f"{f.name}\n{created}{active}"
                item = QListWidgetItem(text)
                item.setData(Qt.UserRole, str(f))
                self.list.addItem(item)
                if str(f) == selected:
                    self.list.setCurrentItem(item)
            except Exception:
                item = QListWidgetItem(f"{f.name}\n(повреждённый файл)")
                item.setData(Qt.UserRole, str(f))
                self.list.addItem(item)
        if self.list.currentRow() < 0 and self.list.count() > 0:
            self.list.setCurrentRow(0)
        self._selection_changed()

    def _current_backup_path(self) -> Path | None:
        item = self.list.currentItem()
        return Path(item.data(Qt.UserRole)) if item else None

    def _load_backup_file(self, path: Path) -> dict:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or "raw_hex" not in data:
            raise ValueError("это не файл резервной копии U2 Control")
        raw = bytes.fromhex(data["raw_hex"])
        if len(raw) != config.CFG_SIZE:
            raise ValueError("неверный размер записи в файле")
        config.decode(raw)
        return data

    def _selection_changed(self) -> None:
        path = self._current_backup_path()
        if path is None:
            self.details.setText("Копий пока нет. Нажмите «Создать резервную копию».")
        else:
            try:
                data = self._load_backup_file(path)
                raw = bytes.fromhex(data["raw_hex"])
                doc = config.decode(raw)
                parts = []
                for i, slot in enumerate(doc["slots"]):
                    if slot["flag"] == "enabled":
                        parts.append(f"{i + 1}: «{slot['name']}»")
                macros_cnt = sum(1 for m in data.get("macros", []) if m.get("steps_hex"))
                self.details.setText(
                    f"Файл: {path.name}\nСоздана: {data.get('created', '—')}\n"
                    f"Режим: {doc['gamepad_mode']} · активный слот: {doc['cur_slot']} · "
                    f"LED-тема: {THEME_LABELS.get(data.get('theme'), data.get('theme', '—'))}\n"
                    f"Профили: {', '.join(parts) if parts else 'нет'} · макросов с шагами: {macros_cnt}\n"
                    f"SHA-256 записи: {hashlib.sha256(raw).hexdigest()[:16]}…")
            except Exception as err:
                self.details.setText(f"Не удалось прочитать файл: {err}")
        self._update_buttons()

    # ------------------------------------------------------------ кнопки
    def _update_buttons(self) -> None:
        connected = self.connected
        self.make_btn.setEnabled(connected)
        self.export_btn.setEnabled(connected)
        self.restore_btn.setEnabled(connected and self._current_backup_path() is not None)
        self.import_btn.setEnabled(connected)

    def _set_msg(self, text: str, color: str = MUTED) -> None:
        self.msg.setText(text)
        self.msg.setStyleSheet(f"color: {color};")

    def _export(self) -> None:
        if not self.connected:
            return
        folder = paths.default_backup_dir()
        default = str(folder / time.strftime("u2control_backup_%Y%m%d_%H%M%S.json"))
        filename, _ = QFileDialog.getSaveFileName(self, "Сохранить резервную копию", default,
                                                  "Резервная копия U2 Control (*.json)")
        if filename:
            self.window.req.makeBackup.emit(filename)

    def _restore_from_list(self) -> None:
        path = self._current_backup_path()
        if path is None or not self.connected:
            return
        try:
            data = self._load_backup_file(path)
        except Exception as err:
            self._set_msg(f"Не удалось прочитать файл: {err}", RED)
            return
        self._confirm_and_restore(data, f"файла {path.name}")

    def _import_and_restore(self) -> None:
        if not self.connected:
            return
        filename, _ = QFileDialog.getOpenFileName(self, "Открыть резервную копию", str(paths.default_backup_dir()),
                                                  "Резервная копия U2 Control (*.json);;Все файлы (*)")
        if not filename:
            return
        try:
            data = self._load_backup_file(Path(filename))
        except Exception as err:
            self._set_msg(f"Не удалось прочитать файл: {err}", RED)
            return
        self._confirm_and_restore(data, f"файла {Path(filename).name}")

    def _confirm_and_restore(self, data: dict, source: str) -> None:
        ans = QMessageBox.question(
            self, "Восстановить конфигурацию?",
            f"Текущая конфигурация геймпада будет полностью заменена данными из {source}.\n\n"
            "Перед заменой автоматически сохранится копия текущего состояния (auto_before_restore_*.json).\n"
            "Продолжить?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if ans != QMessageBox.Yes:
            return
        self._set_msg("Восстановление…", MUTED)
        self.window.req.restoreBackup.emit(data)

    def _open_folder(self) -> None:
        folder = paths.default_backup_dir()
        folder.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(str(folder))
        except OSError as err:
            self._set_msg(f"Не удалось открыть папку: {err}", RED)

    # ------------------------------------------------------------ хуки
    def on_backup_done(self, path: str, ok: bool, msg: str) -> None:
        self._set_msg(msg, GREEN if ok else RED)
        self.refresh_backups()
        if ok and path:
            target = str(Path(path))
            for i in range(self.list.count()):
                if self.list.item(i).data(Qt.UserRole) == target:
                    self.list.setCurrentRow(i)
                    break

    def connection_changed(self) -> None:
        self._update_buttons()
        self.refresh()

    def refresh(self) -> None:
        st = self.window.status_data
        doc = self.doc
        if not self.connected or doc is None:
            self.info_lbl.setText("Геймпад не подключён. Список сохранённых копий доступен ниже; для создания и восстановления подключите геймпад.")
        else:
            raw = self.window.raw_value
            sha = hashlib.sha256(raw).hexdigest()[:16] if raw else "—"
            cur = doc.get("cur_slot")
            if cur in (0, 1, 2) and doc["slots"][cur]["flag"] == "enabled":
                active = f"{cur + 1} · «{doc['slots'][cur]['name']}»"
            else:
                active = "стандартный (без профиля)" if cur == 3 else f"слот {cur + 1}"
            names = [f"{i + 1}: «{s['name']}»" for i, s in enumerate(doc["slots"]) if s["flag"] == "enabled"]
            self.info_lbl.setText(
                f"Устройство: {st.get('instance', '—')} · прошивка геймпада {firmware_label(st.get('firmware'))}\n"
                f"Активный профиль: {active} · профили: {', '.join(names) if names else 'нет'}\n"
                f"LED-тема: {THEME_LABELS.get(self.window.theme_value, '—')} · "
                f"SHA-256 записи: {sha}…")
        self._update_buttons()
