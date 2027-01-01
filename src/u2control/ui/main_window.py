"""Главное окно U2 Control: сайдбар, шапка, страницы, трей, потоки устройства и ремапа."""
from __future__ import annotations

import copy
import os
import sys
import time

from PySide6.QtCore import QMetaObject, QSize, Qt, QThread, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QComboBox, QHBoxLayout, QLabel, QMainWindow, QMenu, QPushButton,
                               QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__, config, lighting, paths
from .. import settings as app_settings
from ..live import XInputReader
from ..remap.engine import default_config, normalize_config
from ..remap.service import RemapService
from ..worker import DeviceRequests, DeviceWorker
from .gamepad_widget import PHOTO_FILE
from .icons import icon as nav_icon
from .labels import firmware_label
from .pages.backup import BackupPage
from .pages.base import BasePage
from .pages.buttons import ButtonsPage
from .pages.home import HomePage, ProfilesPage
from .pages.leds import LedsPage
from .pages.macros import MacrosPage
from .pages.remap import RemapPage
from .pages.settings import SettingsPage
from .pages.tuning import GyroPage, RumblePage, SticksPage, TriggersPage
from .theme import ACCENT, GREEN, MUTED, RED, YELLOW
from .update_dialog import UpdateCheckThread, UpdateDialog
from .widgets import Pill

# ключ, подпись, класс страницы, иконка, группа
NAV = [
    ("home", "Обзор", HomePage, "overview", "gamepad"),
    ("buttons", "Кнопки", ButtonsPage, "buttons", "gamepad"),
    ("sticks", "Стики", SticksPage, "sticks", "gamepad"),
    ("triggers", "Триггеры", TriggersPage, "triggers", "gamepad"),
    ("rumble", "Вибрация", RumblePage, "rumble", "gamepad"),
    ("gyro", "Гироскоп", GyroPage, "gyro", "gamepad"),
    ("leds", "Подсветка", LedsPage, "light", "gamepad"),
    ("macros", "Макросы", MacrosPage, "macros", "gamepad"),
    ("profiles", "Профили", ProfilesPage, "profiles", "gamepad"),
    ("remap", "ПК-ремап", RemapPage, "remap", "tools"),
    ("backup", "Бэкап", BackupPage, "backup", "tools"),
    ("settings", "Настройки", SettingsPage, "settings", "tools"),
]
GROUP_TITLES = {"gamepad": "НАСТРОЙКА ГЕЙМПАДА", "tools": "ИНСТРУМЕНТЫ"}


def make_icon(size: int = 96) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, size, size)
    g.setColorAt(0, QColor("#8f76ff"))
    g.setColorAt(1, QColor("#4c30d6"))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(4, 4, size - 8, size - 8, size * 0.24, size * 0.24)
    f = QFont("Segoe UI")
    f.setPixelSize(int(size * 0.40))
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor("#ffffff"))
    p.drawText(pm.rect(), Qt.AlignCenter, "U2")
    p.end()
    return QIcon(pm)


class MainWindow(QMainWindow):
    def __init__(self, start_minimized: bool = False):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} — 8BitDo Ultimate 2 Wireless")
        self.setWindowIcon(make_icon())
        self.settings = app_settings.load_settings()
        self.remap_cfg = normalize_config(app_settings.load_remap() or default_config())

        self.doc: dict | None = None
        self.raw: bytes = b""
        self.connected = False
        self.status_data: dict = {}
        self.theme_value: int | None = None
        self.edit_slot = 0
        self._current_key = "home"
        self._quitting = False
        self._tray_hint_shown = False
        self._combo_guard = False
        self._error_flash = False
        self._save_state = ("off", "Ожидание подключения")

        self.pages: dict[str, BasePage] = {}
        self.nav_buttons: dict[str, QPushButton] = {}
        self._xi = XInputReader()
        self._update_thread: UpdateCheckThread | None = None
        self._update_dialog: UpdateDialog | None = None
        self._pending_update = None

        # сервис ПК-ремапа
        self.remap_service = RemapService(self.remap_cfg)
        self.remap_service.start()

        self._build_ui()
        self._build_tray()
        self._start_device()

        self.live_timer = QTimer(self)
        self.live_timer.timeout.connect(self._tick_live)
        self.live_timer.start(33)
        self.tray_timer = QTimer(self)
        self.tray_timer.timeout.connect(self._poll_remap_tray)
        self.tray_timer.start(500)

        self.resize(int(self.settings.get("window_w", 1240)), int(self.settings.get("window_h", 810)))
        self.setMinimumSize(1020, 680)
        self.navigate("home")
        QTimer.singleShot(2200, self._auto_check_updates)

        if start_minimized and self.tray is not None:
            self.hide()
            self._tray_hint_shown = True
            self.tray.showMessage(APP_NAME, "Программа запущена свёрнутой в трей.", QSystemTrayIcon.Information, 3000)

    # ============================================================ построение интерфейса
    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("root")
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # --- сайдбар (как в драйверах: логотип, группы разделов с иконками)
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(238)
        sb = QVBoxLayout(sidebar)
        sb.setContentsMargins(12, 16, 12, 12)
        sb.setSpacing(2)
        logo_row = QHBoxLayout()
        logo_row.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(make_icon(72).pixmap(34, 34))
        logo_row.addWidget(logo)
        tl = QVBoxLayout()
        tl.setSpacing(0)
        t1 = QLabel("U2 CONTROL")
        t1.setObjectName("appTitle")
        t2 = QLabel("драйвер геймпада")
        t2.setObjectName("appSubtitle")
        tl.addWidget(t1)
        tl.addWidget(t2)
        logo_row.addLayout(tl)
        logo_row.addStretch(1)
        sb.addLayout(logo_row)
        current_group = None
        for key, label, _cls, icon_name, group in NAV:
            if group != current_group:
                current_group = group
                gl = QLabel(GROUP_TITLES.get(group, ""))
                gl.setObjectName("sectionLabel")
                sb.addWidget(gl)
            btn = QPushButton(" " + label)
            btn.setObjectName("nav")
            btn.setIcon(nav_icon(icon_name, "#aab3c5", 18))
            btn.setIconSize(QSize(18, 18))
            btn.setCheckable(True)
            btn.setAutoExclusive(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=key: self.navigate(k))
            self.nav_buttons[key] = btn
            sb.addWidget(btn)
        sb.addStretch(1)
        ver = QLabel(f"{APP_NAME} {__version__} · Windows")
        ver.setObjectName("brand")
        sb.addWidget(ver)
        exit_btn = QPushButton("Выход")
        exit_btn.setObjectName("sidebarExit")
        exit_btn.setCursor(Qt.PointingHandCursor)
        exit_btn.clicked.connect(self.quit_app)
        sb.addWidget(exit_btn)
        root.addWidget(sidebar)

        # --- правая часть: верхняя панель устройства (как в Synapse) + страницы
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(0)

        topbar = QWidget()
        topbar.setObjectName("topbar")
        hl = QHBoxLayout(topbar)
        hl.setContentsMargins(24, 9, 24, 9)
        hl.setSpacing(10)
        thumb = QLabel()
        thumb.setObjectName("thumbBox")
        pm = QPixmap(str(PHOTO_FILE)) if PHOTO_FILE.is_file() else QPixmap()
        if not pm.isNull():
            thumb.setPixmap(pm.scaled(58, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            thumb.setFixedSize(66, 46)
            thumb.setAlignment(Qt.AlignCenter)
            hl.addWidget(thumb)
        dv = QVBoxLayout()
        dv.setSpacing(0)
        dn = QLabel("8BitDo Ultimate 2 Wireless")
        dn.setObjectName("deviceName")
        ds = QLabel("2.4G / USB · настройки сохраняются в геймпад")
        ds.setObjectName("hint")
        ds.setStyleSheet("font-size: 8pt;")
        dv.addWidget(dn)
        dv.addWidget(ds)
        hl.addLayout(dv)
        hl.addSpacing(4)
        self.conn_pill = Pill("Нет связи", RED)
        hl.addWidget(self.conn_pill)
        hl.addStretch(1)
        pl = QLabel("Профиль:")
        pl.setObjectName("hint")
        hl.addWidget(pl)
        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumWidth(230)
        self.profile_combo.setMaximumWidth(340)
        self.profile_combo.currentIndexChanged.connect(self._profile_combo_changed)
        hl.addWidget(self.profile_combo)
        self.battery_pill = Pill("—", MUTED)
        self.battery_pill.hide()
        self.save_pill = Pill("Ожидание", MUTED)
        hl.addWidget(self.battery_pill)
        hl.addWidget(self.save_pill)
        rv.addWidget(topbar)

        self.stack = QStackedWidget()
        for key, label, cls, _icon, _group in NAV:
            page = cls(self)
            page.on_hide = page.on_hide if hasattr(page, "on_hide") else (lambda: None)
            self.pages[key] = page
            self.stack.addWidget(page)
        rv.addWidget(self.stack, 1)
        root.addWidget(right, 1)
        self.setCentralWidget(central)

    def _build_tray(self) -> None:
        self.tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(make_icon(), self)
        self.tray.setToolTip(f"{APP_NAME} — 8BitDo Ultimate 2")
        menu = QMenu()
        a_open = menu.addAction("Открыть U2 Control")
        a_open.triggered.connect(self.show_window)
        self.act_tray_remap = menu.addAction("ПК-ремап: выключен")
        self.act_tray_remap.triggered.connect(self.remap_service.toggle)
        a_backup = menu.addAction("Создать резервную копию")
        a_backup.triggered.connect(lambda: self.req.makeBackup.emit(""))
        menu.addSeparator()
        a_quit = menu.addAction("Выход")
        a_quit.triggered.connect(self.quit_app)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_activated)
        self.tray.show()

    def _tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.show_window()

    def show_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()
        if self._pending_update is not None:
            rel, self._pending_update = self._pending_update, None
            QTimer.singleShot(350, lambda: self._present_update(rel))

    # ============================================================ обновления (GitHub Releases)
    def _auto_check_updates(self) -> None:
        if os.environ.get("U2CONTROL_NO_UPDATE"):
            return
        if bool(self.settings.get("check_updates", True)):
            self._run_update_check(None, silent=True)

    def check_updates_manual(self, status_cb) -> None:
        """Ручная проверка обновлений из «Настроек»: status_cb(текст, ошибка)."""
        self._run_update_check(status_cb, silent=False)

    def _run_update_check(self, status_cb, silent: bool = True) -> None:
        if self._update_thread is not None and self._update_thread.isRunning():
            if status_cb is not None:
                status_cb("Проверка обновлений уже идёт…", False)
            return
        if status_cb is not None:
            status_cb("Проверка обновлений…", False)
        th = UpdateCheckThread(__version__, self)
        self._update_thread = th

        def done(rel, err: str) -> None:
            if err:
                self._log(f"update check failed: {err}")
                if status_cb is not None:
                    status_cb(f"Не удалось проверить обновления: {err}", True)
                return
            if rel is None:
                if status_cb is not None:
                    status_cb(f"У вас последняя версия ({__version__}).", False)
                return
            if status_cb is not None:
                status_cb(f"Доступна версия {rel.version}.", False)
            self._log(f"update available: {rel.tag}")
            if self.isVisible():
                self._present_update(rel)
            else:
                # окно свёрнуто в трей — не выдёргиваем пользователя диалогом, покажем уведомление
                self._pending_update = rel
                if self.tray is not None:
                    self.tray.showMessage(APP_NAME, f"Доступно обновление {rel.version}. Откройте программу, чтобы установить.",
                                          QSystemTrayIcon.Information, 5000)

        th.finishedCheck.connect(done)
        th.start()

    def _present_update(self, rel) -> None:
        dlg = UpdateDialog(rel, self)
        self._update_dialog = dlg
        dlg.exec()
        self._update_dialog = None
        if dlg.update_prepared:
            self.quit_app()

    def _poll_remap_tray(self) -> None:
        st = self.remap_service.get_status()
        on = bool(st.get("enabled"))
        if self.tray is not None:
            self.act_tray_remap.setText("ПК-ремап: включён" if on else "ПК-ремап: выключен")
            status = "геймпад найден" if st.get("connected") else "геймпад не найден"
            self.tray.setToolTip(f"{APP_NAME} — 8BitDo Ultimate 2\nПК-ремап: {'включён' if on else 'выключен'} ({status})")

    # ============================================================ устройство
    def _start_device(self) -> None:
        self.thread = QThread(self)
        self.thread.setObjectName("device")
        self.worker = DeviceWorker()
        self.worker.moveToThread(self.thread)
        self.req = DeviceRequests()

        self.req.edit.connect(self.worker.apply_edit)
        self.req.flush.connect(self.worker.flush)
        self.req.setTheme.connect(self.worker.set_theme)
        self.req.setActiveSlot.connect(self.worker.set_active_slot)
        self.req.setEffect.connect(self.worker.set_effect)
        self.req.applyMacro.connect(self.worker.apply_macro)
        self.req.readMacro.connect(self.worker.read_macro)
        self.req.makeBackup.connect(self.worker.make_backup)
        self.req.restoreBackup.connect(self.worker.restore_backup)
        self.req.refresh.connect(self.worker.refresh)
        self.req.rumble.connect(self.worker.rumble)
        self.req.shutdown.connect(self.worker.shutdown)

        self.worker.connectedChanged.connect(self._on_connected)
        self.worker.recordChanged.connect(self._on_record)
        self.worker.docEdited.connect(self._on_doc_edited)
        self.worker.saveState.connect(self._on_save_state)
        self.worker.themeChanged.connect(self._on_theme)
        self.worker.effectActive.connect(self._on_effect_active)
        self.worker.backupDone.connect(self._on_backup_done)
        self.worker.macroApplied.connect(self._on_macro_applied)
        self.worker.macroRead.connect(self._on_macro_read)
        self.worker.infoChanged.connect(self._on_info)
        self.worker.errorOccurred.connect(self._on_error)

        self.thread.started.connect(self.worker.start)
        self.thread.start()
        # сохранённый эффект подсветки: если он был включён, воркер возобновит анимацию при подключении
        self.req.setEffect.emit({**lighting.normalize_effect(self.settings.get("led_effect")), "activate": True})

    # ---- слоты сигналов воркера (выполняются в UI-потоке) ----
    def _on_connected(self, connected: bool, status: dict) -> None:
        self.connected = bool(connected)
        self.status_data = dict(status or {}) if connected else {}
        if not connected:
            self.doc = None
            self.raw = b""
            self.theme_value = None
            self.edit_slot = 0
        self._update_header()
        page = self._current_page()
        if page is not None:
            page.on_connection(self.connected, self.status_data)

    def _on_record(self, doc: dict, raw: bytes) -> None:
        self.doc, self.raw = doc, raw
        self._update_profile_combo()
        self._update_header()
        page = self._current_page()
        if page is not None:
            page.on_record(doc)

    def _on_doc_edited(self, doc: dict) -> None:
        self.doc = doc
        self._update_profile_combo()
        page = self._current_page()
        if page is not None:
            page.on_record(doc)

    def _on_theme(self, theme: int) -> None:
        self.theme_value = theme
        self._update_header()
        page = self._current_page()
        if page is not None:
            page.on_theme(theme)

    def _on_effect_active(self, on: bool) -> None:
        cfg = lighting.normalize_effect(self.settings.get("led_effect"))
        cfg["enabled"] = bool(on)
        self.settings["led_effect"] = cfg
        app_settings.save_settings(self.settings)
        page = self.pages.get("leds")
        if page is not None:
            page.on_effect_active(bool(on))

    def _on_save_state(self, state: str, text: str) -> None:
        self._save_state = (state, text)
        self.save_pill.setToolTip(text)
        if self._error_flash:
            return
        self._apply_save_pill()

    def _apply_save_pill(self) -> None:
        state, text = self._save_state
        if state == "saving":
            self.save_pill.set_state("Сохранение…", YELLOW)
        elif state == "saved":
            self.save_pill.set_state("Сохранено" if self.connected else "—", GREEN if self.connected else MUTED)
        elif state == "error":
            self.save_pill.set_state("Ошибка", RED)
        else:
            self.save_pill.set_state("Ожидание" if not self.connected else "—", MUTED)
        self.save_pill.setToolTip(text)

    def _on_error(self, text: str) -> None:
        self._log("ERROR: " + text)
        self._error_flash = True
        self.save_pill.set_state("Ошибка", RED)
        self.save_pill.setToolTip(text)
        QTimer.singleShot(6000, self._restore_save_pill)

    def _restore_save_pill(self) -> None:
        self._error_flash = False
        self._apply_save_pill()

    def _flash_pill(self, text: str, color: str, ms: int = 3000) -> None:
        self._error_flash = True
        self.save_pill.set_state(text, color)
        QTimer.singleShot(ms, self._restore_save_pill)

    def _on_info(self, status: dict) -> None:
        self.status_data = dict(status)
        self._update_header()
        page = self._current_page()
        if page is not None:
            page.on_info(self.status_data)

    def _on_backup_done(self, path: str, ok: bool, msg: str) -> None:
        self._log(f"backup: {msg} ({path})")
        page = self.pages.get("backup")
        if page is not None:
            page.on_backup_done(path, ok, msg)
        if ok:
            self._flash_pill("Бэкап создан", GREEN)
        else:
            self._on_error(msg)

    def _on_macro_applied(self, ok: bool, msg: str) -> None:
        self._log(f"macro: {msg}")
        self.pages["macros"].on_macro_applied(ok, msg)

    def _on_macro_read(self, slot: int, macro: int, ok: bool, steps, err: str) -> None:
        self.pages["macros"].on_macro_read(slot, macro, ok, steps, err)

    # ============================================================ шапка и профили
    def _update_header(self) -> None:
        self.conn_pill.set_state("Подключён" if self.connected else "Нет связи", GREEN if self.connected else RED)
        battery = self.status_data.get("battery")
        if self.connected and isinstance(battery, int) and 0 <= battery <= 100:
            col = GREEN if battery > 40 else (YELLOW if battery > 15 else RED)
            self.battery_pill.set_state(f"Заряд {battery}%", col)
            self.battery_pill.show()
        else:
            self.battery_pill.hide()
        self._apply_save_pill()

    def _update_profile_combo(self) -> None:
        self._combo_guard = True
        try:
            self.profile_combo.clear()
            if self.doc:
                cur = self.doc.get("cur_slot", 3)
                for i in range(3):
                    slot = self.doc["slots"][i]
                    if slot["flag"] == "enabled":
                        text = f"{i + 1} · {slot['name'] or 'Без имени'}"
                    else:
                        text = f"{i + 1} · не создан"
                    if cur == i:
                        text += "   ● активен"
                    self.profile_combo.addItem(text, i)
                self.profile_combo.setCurrentIndex(self.edit_slot)
                self.profile_combo.setEnabled(self.connected)
            else:
                self.profile_combo.addItem("нет данных")
                self.profile_combo.setEnabled(False)
        finally:
            self._combo_guard = False

    def _profile_combo_changed(self, idx: int) -> None:
        if self._combo_guard or idx < 0:
            return
        n = self.profile_combo.itemData(idx)
        if isinstance(n, int):
            self.set_edit_slot(n)

    def set_edit_slot(self, n: int) -> None:
        if n not in (0, 1, 2) or n == self.edit_slot:
            return
        page = self._current_page()
        if page is not None and hasattr(page, "on_hide") and self._current_key == "macros":
            pass
        self.edit_slot = n
        self._update_profile_combo()
        page = self._current_page()
        if page is not None and self.doc is not None:
            page.on_record(self.doc)

    def slot_data(self, slot: int | None = None) -> tuple[dict, bool]:
        if self.doc is None:
            raise RuntimeError("нет данных конфигурации")
        n = self.edit_slot if slot is None else slot
        s = self.doc["slots"][n]
        if s["flag"] == "enabled":
            return s, False
        d = config.default_slot(copy.deepcopy(self.doc), n, f"Профиль {n + 1}")
        return d["slots"][n], True

    def active_mapping(self) -> dict | None:
        """Маппинг активного профиля — как он реально действует в геймпаде сейчас."""
        if not self.doc:
            return None
        cur = self.doc.get("cur_slot", 3)
        if cur in (0, 1, 2) and self.doc["slots"][cur]["flag"] == "enabled":
            return dict(self.doc["slots"][cur]["mapping"])
        return None

    def edit(self, fn) -> None:
        """Отправить правку воркеру (fn(doc) выполняется в его потоке)."""
        self.req.edit.emit(fn)

    @property
    def raw_value(self) -> bytes:
        return self.raw

    # ============================================================ навигация
    def _current_page(self) -> BasePage | None:
        return self.pages.get(self._current_key)

    def navigate(self, key: str) -> None:
        if key not in self.pages:
            return
        if key != self._current_key:
            old = self._current_page()
            if old is not None:
                old.on_hide()
            self._current_key = key
            self.stack.setCurrentWidget(self.pages[key])
        self.nav_buttons[key].setChecked(True)
        page = self.pages[key]
        page.on_connection(self.connected, self.status_data)
        page.on_theme(self.theme_value)
        if self.doc is not None:
            page.on_record(self.doc)
        page.on_show()

    # алиас для страниц
    _navigate = navigate

    def _tick_live(self) -> None:
        page = self._current_page()
        if page is not None and getattr(page, "needs_live", False):
            page.on_live(self._xi.poll())

    # ============================================================ ремап
    def save_remap_cfg(self, cfg: dict) -> None:
        self.remap_cfg = normalize_config(cfg)
        app_settings.save_remap(self.remap_cfg)
        self.remap_service.set_config(self.remap_cfg)
        if self._current_key == "settings":
            self.pages["settings"].refresh()

    def remap_status(self) -> dict:
        return self.remap_service.get_status()

    # ============================================================ журнал, закрытие
    def _log(self, text: str) -> None:
        try:
            log = paths.app_dir() / "u2control.log"
            with log.open("a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text.replace("\n", " | ") + "\n")
            if log.stat().st_size > 512 * 1024:
                log.write_text("", encoding="utf-8")
        except OSError:
            pass

    def _save_window(self) -> None:
        self.settings["window_w"] = self.width()
        self.settings["window_h"] = self.height()
        app_settings.save_settings(self.settings)

    def _shutdown(self) -> None:
        for timer in (getattr(self, "live_timer", None), getattr(self, "tray_timer", None)):
            if timer is not None:
                timer.stop()
        page = self._current_page()
        if page is not None:
            page.on_hide()
        self._save_window()
        app_settings.save_remap(self.remap_cfg)
        self.remap_service.stop()
        try:
            th = self._update_thread
            if th is not None and th.isRunning():
                th.wait(2000)
        except Exception:
            pass
        try:
            if self.thread.isRunning():
                # блокирующий вызов: воркер успевает вернуть статические цвета подсветки и закрыть HID
                QMetaObject.invokeMethod(self.worker, "shutdown", Qt.BlockingQueuedConnection)
            self.thread.quit()
            self.thread.wait(2500)
        except Exception:
            try:
                self.req.shutdown.emit()
                self.thread.quit()
                self.thread.wait(2500)
            except Exception:
                pass
        if self.tray is not None:
            self.tray.hide()

    def closeEvent(self, event) -> None:
        self._save_window()
        if self.tray is not None and bool(self.settings.get("minimize_to_tray", True)) and not self._quitting:
            event.ignore()
            self.hide()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self.tray.showMessage(APP_NAME, "Программа свёрнута в трей и продолжает работать. Выход — через меню значка в трее.",
                                      QSystemTrayIcon.Information, 4000)
            return
        self._quitting = True
        self._shutdown()
        event.accept()

    def quit_app(self) -> None:
        self._quitting = True
        self._shutdown()
        QApplication.quit()
