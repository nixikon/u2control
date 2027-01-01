"""Диалог предложения обновления, фоновые потоки проверки и загрузки."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

from PySide6.QtCore import QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QTextBrowser, QVBoxLayout)

from .. import APP_NAME, __version__
from .. import updater
from .theme import GREEN, MUTED, RED
from .widgets import hint


class UpdateCheckThread(QThread):
    """Фоновая проверка последнего релиза на GitHub."""

    finishedCheck = Signal(object, str)      # ReleaseInfo | None, текст ошибки

    def __init__(self, current: str, parent=None):
        super().__init__(parent)
        self.current = current

    def run(self) -> None:
        try:
            rel = updater.check_for_update(self.current)
            self.finishedCheck.emit(rel, "")
        except Exception as err:  # noqa: BLE001
            self.finishedCheck.emit(None, str(err))


class DownloadThread(QThread):
    """Фоновая загрузка архива обновления с прогрессом."""

    progress = Signal(int, int)              # получено, всего (0 — размер неизвестен)
    finishedDownload = Signal(bool, str)

    def __init__(self, url: str, dest: Path, parent=None):
        super().__init__(parent)
        self.url = url
        self.dest = Path(dest)

    def run(self) -> None:
        try:
            updater.download_file(self.url, self.dest, progress=lambda d, t: self.progress.emit(d, t))
            self.finishedDownload.emit(True, "")
        except Exception as err:  # noqa: BLE001
            self.finishedDownload.emit(False, str(err))


class UpdateDialog(QDialog):
    """«Доступна версия X»: описание изменений, ссылка на GitHub и кнопка «Обновить»."""

    def __init__(self, release: updater.ReleaseInfo, parent=None):
        super().__init__(parent)
        self.release = release
        self.update_prepared = False
        self._thread: DownloadThread | None = None
        self._zip: Path | None = None
        self.setWindowTitle("Доступно обновление")
        self.setMinimumWidth(580)
        self.setMaximumWidth(660)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 18)
        lay.setSpacing(10)

        title = QLabel(f"Доступна версия {release.version}")
        title.setObjectName("pageTitle")
        title.setStyleSheet("font-size: 15pt;")
        lay.addWidget(title)
        sub = QLabel(f"У вас установлена версия {__version__} · {APP_NAME}")
        sub.setObjectName("hint")
        lay.addWidget(sub)

        self.notes = QTextBrowser()
        self.notes.setMinimumHeight(150)
        self.notes.setMaximumHeight(250)
        self.notes.setStyleSheet(
            "QTextBrowser { background: #171a21; border: 1px solid #2a303c; border-radius: 10px; padding: 8px 10px; }")
        body = (release.notes or "").strip() or "Описание изменений не указано."
        self.notes.setPlainText(body)
        lay.addWidget(self.notes)

        self.mode_hint = hint("")
        lay.addWidget(self.mode_hint)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setFixedHeight(10)
        self.progress.setTextVisible(False)
        self.progress.hide()
        lay.addWidget(self.progress)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setStyleSheet(f"color: {MUTED};")
        lay.addWidget(self.status)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.btn_github = QPushButton("Открыть на GitHub")
        self.btn_github.clicked.connect(self._open_github)
        row.addWidget(self.btn_github)
        row.addStretch(1)
        self.btn_later = QPushButton("Позже")
        self.btn_later.clicked.connect(self.reject)
        row.addWidget(self.btn_later)
        self.btn_update = QPushButton("Обновить")
        self.btn_update.setProperty("primary", True)
        self.btn_update.clicked.connect(self._start_update)
        row.addWidget(self.btn_update)
        lay.addLayout(row)

        asset = release.asset_for_update()
        if updater.is_frozen() and asset is not None:
            size_mb = max(1, int(asset.get("size") or 0) // 1048576)
            self.mode_hint.setText(
                f"Будет скачан архив {asset['name']} (~{size_mb} МБ) с GitHub. Программа закроется, заменит свои файлы "
                "новой версией (настройки и бэкапы в папке data\\ сохранятся) и запустится заново.")
        else:
            self.btn_update.setVisible(False)
            if not updater.is_frozen():
                self.mode_hint.setText(
                    "Программа запущена из исходников: автоматическая установка доступна только для сборки exe. "
                    "Скачайте новый релиз на GitHub (кнопка «Открыть на GitHub»).")
            else:
                self.mode_hint.setText(
                    "В релизе нет zip-архива для автоматического обновления — скачайте новую версию на GitHub.")

    # ------------------------------------------------------------ действия
    def _open_github(self) -> None:
        QDesktopServices.openUrl(QUrl(self.release.html_url or updater.RELEASES_PAGE))

    def _start_update(self) -> None:
        asset = self.release.asset_for_update()
        if asset is None or not updater.is_frozen():
            return
        self.btn_update.setEnabled(False)
        self.btn_later.setEnabled(False)
        self.btn_github.setEnabled(False)
        self.progress.show()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.status.setText(f"Скачивание {asset['name']}…")
        self.status.setStyleSheet(f"color: {MUTED};")
        self._zip = Path(tempfile.gettempdir()) / asset["name"]
        self._thread = DownloadThread(asset["url"], self._zip, self)
        self._thread.progress.connect(self._on_progress)
        self._thread.finishedDownload.connect(self._on_downloaded)
        self._thread.start()

    def _on_progress(self, done: int, total: int) -> None:
        if total > 0:
            self.progress.setRange(0, 100)
            self.progress.setValue(min(100, int(done * 100 / total)))
            self.status.setText(f"Скачивание… {done // 1048576} / {total // 1048576} МБ")
        else:
            self.progress.setRange(0, 0)
            self.status.setText(f"Скачивание… {done // 1048576} МБ")

    def _on_downloaded(self, ok: bool, err: str) -> None:
        if not ok:
            self._fail(f"Не удалось скачать обновление: {err}")
            return
        self.progress.setRange(0, 100)
        self.progress.setValue(100)
        self.status.setText("Подготовка обновления…")
        try:
            target = updater.install_dir()
            if target is None:
                raise RuntimeError("установка возможна только для собранной версии")
            updater.prepare_update(self._zip, target, os.getpid())
        except Exception as ex:  # noqa: BLE001
            self._fail(f"Не удалось подготовить обновление: {ex}")
            return
        self.update_prepared = True
        self.status.setText("Обновление готово. Программа сейчас закроется, обновит файлы и запустится заново.")
        self.status.setStyleSheet(f"color: {GREEN};")
        self.btn_later.setVisible(False)
        self.btn_update.setVisible(False)
        self.btn_github.setVisible(False)
        QTimer.singleShot(1500, self.accept)

    def _fail(self, text: str) -> None:
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {RED};")
        self.progress.hide()
        self.btn_update.setEnabled(True)
        self.btn_later.setEnabled(True)
        self.btn_github.setEnabled(True)

    def reject(self) -> None:
        if self._thread is not None and self._thread.isRunning():
            return
        super().reject()
