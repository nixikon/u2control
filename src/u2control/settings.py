"""Настройки приложения (settings.json) и автозапуск."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

from . import lighting, paths

DEFAULTS = {
    "minimize_to_tray": True,
    "start_minimized": False,
    "check_updates": True,
    "led_templates": ["#7c5cff", "#22d3ee", "#f472b6"],
    "led_effect": dict(lighting.DEFAULT_EFFECT),
    "window_w": 1220,
    "window_h": 800,
}


def load_settings() -> dict:
    data = copy.deepcopy(DEFAULTS)
    try:
        raw = json.loads(paths.settings_file().read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            for k in DEFAULTS:
                if k in raw:
                    data[k] = raw[k]
    except (OSError, ValueError):
        pass
    return data


def save_settings(data: dict) -> None:
    try:
        paths.settings_file().write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def load_remap() -> dict:
    try:
        raw = json.loads(paths.remap_file().read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return raw
    except (OSError, ValueError):
        pass
    return {}


def save_remap(cfg: dict) -> None:
    try:
        paths.remap_file().write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


# ------------------------------------------------------------------ автозапуск
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_RUN_VALUE = "U2Control"


def autostart_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'
    exe = Path(sys.executable)
    pyw = exe.with_name("pythonw.exe")
    launcher = paths.project_root() / "run.pyw"
    return f'"{pyw if pyw.exists() else exe}" "{launcher}" --minimized'


def is_autostart_enabled() -> bool:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
            value, _type = winreg.QueryValueEx(key, _RUN_VALUE)
            return bool(value)
    except OSError:
        return False


def set_autostart(enabled: bool) -> None:
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
        if enabled:
            winreg.SetValueEx(key, _RUN_VALUE, 0, winreg.REG_SZ, autostart_command())
        else:
            try:
                winreg.DeleteValue(key, _RUN_VALUE)
            except FileNotFoundError:
                pass
