"""Страница «Настройки»."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from ... import APP_NAME, __version__, paths
from ... import settings as app_settings
from ...remap.keys import key_label
from ..theme import MUTED, RED
from ..widgets import Card, divider, hint
from .base import BasePage


class SettingsPage(BasePage):
    allow_disconnected = True

    def __init__(self, window):
        self._loading = False
        super().__init__(window, "Настройки", "Запуск, трей, данные приложения и сведения о программе.")

    def build(self) -> None:
        launch = Card()
        launch.add_title("Запуск и трей")
        self.cb_autostart = QCheckBox("Запускать вместе с Windows (свёрнутым в трей)")
        self.cb_start_min = QCheckBox("Запускать свёрнутым в трей")
        self.cb_tray = QCheckBox("Сворачивать в трей при закрытии окна")
        for cb in (self.cb_autostart, self.cb_start_min, self.cb_tray):
            launch.body.addWidget(cb)
        self.launch_msg = hint("", True)
        launch.body.addWidget(self.launch_msg)
        launch.body.addWidget(hint("Автозапуск прописывается в HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run "
                                   "и не требует прав администратора. Если закрыть окно при включённом сворачивании, программа "
                                   "останется в трее (и ПК-ремап продолжит работать)."))
        self.body.addWidget(launch)

        remap = Card()
        remap.add_title("ПК-ремап")
        self.hotkey_lbl = QLabel("—")
        self.hotkey_lbl.setObjectName("value")
        remap.body.addWidget(self.hotkey_lbl)
        btn = QPushButton("Открыть вкладку «ПК-ремап»")
        btn.clicked.connect(lambda: self.window.navigate("remap"))
        remap.body.addWidget(btn, 0)
        remap.body.addWidget(hint("ПК-ремап при старте выключен — включите его переключателем на вкладке или горячей клавишей. "
                                  "Сочетание клавиш настраивается там же."))
        self.body.addWidget(remap)

        upd = Card()
        upd.add_title("Обновления")
        self.ver_lbl = QLabel(f"Установлена версия {__version__}")
        self.ver_lbl.setObjectName("value")
        upd.body.addWidget(self.ver_lbl)
        self.cb_updates = QCheckBox("Проверять обновления при запуске")
        upd.body.addWidget(self.cb_updates)
        urow = QHBoxLayout()
        urow.setSpacing(8)
        self.check_upd_btn = QPushButton("Проверить обновления")
        self.check_upd_btn.clicked.connect(self._check_updates)
        urow.addWidget(self.check_upd_btn)
        urow.addStretch(1)
        upd.body.addLayout(urow)
        self.update_msg = hint("")
        upd.body.addWidget(self.update_msg)
        upd.body.addWidget(hint(
            "Если на GitHub вышел новый релиз, программа при запуске предложит обновиться: скачает архив релиза, заменит "
            "файлы программы (настройки и бэкапы в папке data сохранятся) и перезапустится. Сеть используется только для "
            "проверки релизов и загрузки обновления."))
        self.body.addWidget(upd)

        data = Card()
        data.add_title("Данные")
        self.paths_lbl = QLabel("")
        self.paths_lbl.setObjectName("hint")
        self.paths_lbl.setWordWrap(True)
        self.paths_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        data.body.addWidget(self.paths_lbl)
        row = QHBoxLayout()
        row.setSpacing(8)
        b_open = QPushButton("Открыть папку данных")
        b_open.clicked.connect(self._open_data)
        b_bak = QPushButton("Открыть папку бэкапов")
        b_bak.clicked.connect(self._open_backups)
        self.b_refresh = QPushButton("Перечитать с геймпада")
        self.b_refresh.clicked.connect(lambda: self.window.req.refresh.emit())
        row.addWidget(b_open)
        row.addWidget(b_bak)
        row.addWidget(self.b_refresh)
        row.addStretch(1)
        data.body.addLayout(row)
        self.body.addWidget(data)

        about = Card()
        about.add_title(f"{APP_NAME} {__version__}")
        about.body.addWidget(hint(
            "Неофициальная программа для настройки 8BitDo Ultimate 2 Wireless (Windows): профили, переназначение кнопок и "
            "комбинации, стики, триггеры, вибрация, гироскоп, подсветка, макросы, резервные копии и ПК-ремап в клавиатуру/мышь.\n\n"
            "Протокол обмена и геометрия рисунка геймпада основаны на MIT-проекте 8bitdo-ultimate2-linux (© 2026 Miguel Sanz). "
            "«8BitDo» и «Ultimate 2» — товарные знаки их владельца; программа с ним не связана.\n\n"
            "Прошивка геймпада не обновляется: для обновления используйте официальное приложение. "
            "Настройки записываются во флеш-память геймпада и работают в играх без запущенной программы."))
        about.body.addWidget(hint("Сборка: Python " + ".".join(map(str, __import__("sys").version_info[:3])) +
                                  " · Qt (PySide6) · Windows"))
        self.body.addWidget(about)
        self.body.addStretch(1)

        self.cb_autostart.toggled.connect(self._autostart_toggled)
        self.cb_start_min.toggled.connect(lambda on: self._set("start_minimized", on))
        self.cb_tray.toggled.connect(lambda on: self._set("minimize_to_tray", on))
        self.cb_updates.toggled.connect(self._updates_toggled)

    def _updates_toggled(self, on: bool) -> None:
        if self._loading:
            return
        self.window.settings["check_updates"] = bool(on)
        app_settings.save_settings(self.window.settings)

    def _check_updates(self) -> None:
        self._update_status("Проверка обновлений…", False)
        self.window.check_updates_manual(self._update_status)

    def _update_status(self, text: str, is_error: bool) -> None:
        self.update_msg.setText(text)
        self.update_msg.setStyleSheet(f"color: {RED if is_error else MUTED};")

    def _set(self, key: str, value) -> None:
        if self._loading:
            return
        self.window.settings[key] = bool(value)
        app_settings.save_settings(self.window.settings)

    def _autostart_toggled(self, checked: bool) -> None:
        if self._loading:
            return
        try:
            app_settings.set_autostart(checked)
            self.launch_msg.setText("Автозапуск включён: " + app_settings.autostart_command() if checked else "Автозапуск выключен.")
            self.launch_msg.setStyleSheet(f"color: {MUTED};")
        except OSError as err:
            self.launch_msg.setText(f"Не удалось изменить автозапуск: {err}")
            self.launch_msg.setStyleSheet(f"color: {RED};")
            self._loading = True
            self.cb_autostart.setChecked(not checked)
            self._loading = False

    def _open_data(self) -> None:
        try:
            os.startfile(str(paths.app_dir()))
        except OSError:
            pass

    def _open_backups(self) -> None:
        try:
            folder = paths.default_backup_dir()
            folder.mkdir(parents=True, exist_ok=True)
            os.startfile(str(folder))
        except OSError:
            pass

    def on_show(self) -> None:
        self._loading = True
        try:
            self.cb_autostart.setChecked(app_settings.is_autostart_enabled())
            self.cb_start_min.setChecked(bool(self.window.settings.get("start_minimized")))
            self.cb_tray.setChecked(bool(self.window.settings.get("minimize_to_tray")))
            self.cb_updates.setChecked(bool(self.window.settings.get("check_updates", True)))
            self.launch_msg.setText("")
            self.update_msg.setText("")
            self.ver_lbl.setText(f"Установлена версия {__version__}")
            self.paths_lbl.setText(f"Данные приложения: {paths.app_dir()}\nБэкапы: {paths.default_backup_dir()}")
        finally:
            self._loading = False
        self.connection_changed()

    def connection_changed(self) -> None:
        self.b_refresh.setEnabled(self.connected)

    def refresh(self) -> None:
        hk = self.window.remap_cfg.get("hotkey", {})
        parts = []
        if hk.get("ctrl"):
            parts.append("Ctrl")
        if hk.get("shift"):
            parts.append("Shift")
        if hk.get("alt"):
            parts.append("Alt")
        parts.append(key_label(hk.get("vk")))
        self.hotkey_lbl.setText("Горячая клавиша включения/выключения: " + " + ".join(parts))
        self.b_refresh.setEnabled(self.connected)
