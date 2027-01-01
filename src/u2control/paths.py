"""Пути приложения: данные, бэкапы, настройки, ремап.

Папка данных выбирается с проверкой записи: сначала портативная (рядом с
программой: ``data`` в папке exe или проекта), затем ``%APPDATA%\\U2Control``.
Переменная окружения ``U2CONTROL_HOME`` задаёт папку принудительно (тесты,
изолированные запуски). Это важно, если система ограничивает запись
неподписанных программ в профиль пользователя.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

_cached_app_dir: Path | None = None


def project_root() -> Path:
    """Корень проекта при запуске из исходников (на два уровня выше src/u2control)."""
    return Path(__file__).resolve().parents[2]


def _is_source_tree() -> bool:
    root = project_root()
    return not getattr(sys, "frozen", False) and (root / "src" / "u2control").is_dir()


def _portable_dir() -> Path | None:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "data"
    if _is_source_tree():
        return project_root() / "data"
    return None


def _writable_dir(candidate: Path) -> bool:
    try:
        candidate.mkdir(parents=True, exist_ok=True)
        probe = candidate / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def app_dir() -> Path:
    global _cached_app_dir
    if _cached_app_dir is not None:
        return _cached_app_dir
    env = os.environ.get("U2CONTROL_HOME")
    if env:
        p = Path(env)
        p.mkdir(parents=True, exist_ok=True)
        _cached_app_dir = p
        return p
    candidates: list[Path] = []
    pd = _portable_dir()
    if pd is not None:
        candidates.append(pd)
    candidates.append(Path(os.environ.get("APPDATA", str(Path.home()))) / "U2Control")
    for c in candidates:
        if _writable_dir(c):
            _cached_app_dir = c
            return c
    _cached_app_dir = candidates[-1]
    return _cached_app_dir


def backups_dir() -> Path:
    d = app_dir() / "backups"
    d.mkdir(parents=True, exist_ok=True)
    return d


def settings_file() -> Path:
    return app_dir() / "settings.json"


def remap_file() -> Path:
    return app_dir() / "remap.json"


def default_backup_dir() -> Path:
    """Папка бэкапов: в исходниках — backups рядом с проектом, в сборке и при U2CONTROL_HOME — в папке данных."""
    if os.environ.get("U2CONTROL_HOME"):
        return backups_dir()
    if _is_source_tree():
        d = project_root() / "backups"
        d.mkdir(parents=True, exist_ok=True)
        return d
    return backups_dir()
