"""Фоновый поток ПК-ремапа: опрос XInput, горячая клавиша, отправка ввода через SendInput."""
from __future__ import annotations

import threading
import time

from ..live import LiveState, XInputReader
from .engine import RemapEngine, default_config, normalize_config
from .keys import MODIFIER_VKS
from .wininput import (begin_high_res_timer, end_high_res_timer, key_down_async, send_key, send_mouse_button,
                       send_mouse_move, send_wheel)

TICK_S = 0.004


class RemapService(threading.Thread):
    """Поток ремапа. Безопасно менять настройки из UI через set_config/set_enabled."""

    def __init__(self, initial_cfg: dict | None = None):
        super().__init__(daemon=True, name="u2-remap")
        self._lock = threading.Lock()
        self._cfg = normalize_config(initial_cfg or default_config())
        self._cfg_dirty = False
        self._want_enabled = False
        self._enabled = False
        self._stop = threading.Event()
        self._reader = XInputReader()
        self._engine = RemapEngine(self._cfg)
        self._prev_hotkey = False
        self._status = {"enabled": False, "connected": False, "hotkey_down": False}
        self._last_poll = 0.0

    # ------------------------------------------------------------- API для UI
    def set_config(self, cfg: dict) -> None:
        with self._lock:
            self._cfg = normalize_config(cfg)
            self._cfg_dirty = True

    def set_enabled(self, enabled: bool) -> None:
        with self._lock:
            self._want_enabled = bool(enabled)

    def toggle(self) -> None:
        with self._lock:
            self._want_enabled = not self._want_enabled

    def get_status(self) -> dict:
        with self._lock:
            return dict(self._status)

    def stop(self) -> None:
        self._stop.set()

    # ------------------------------------------------------------- горячая клавиша
    @staticmethod
    def _hotkey_down(hk: dict) -> bool:
        if not key_down_async(hk["vk"]):
            return False
        for name, vk in MODIFIER_VKS.items():
            if key_down_async(vk) != bool(hk.get(name)):
                return False
        return True

    @staticmethod
    def _dispatch(events: list[tuple]) -> None:
        for ev in events:
            kind, value = ev
            if kind == "key_down":
                send_key(value, True)
            elif kind == "key_up":
                send_key(value, False)
            elif kind == "mouse_down":
                send_mouse_button(value, True)
            elif kind == "mouse_up":
                send_mouse_button(value, False)
            elif kind == "wheel":
                send_wheel(value)
            elif kind == "move":
                send_mouse_move(*value)

    # ------------------------------------------------------------- поток
    def run(self) -> None:
        begin_high_res_timer()
        try:
            while not self._stop.is_set():
                t0 = time.perf_counter()
                try:
                    self._tick()
                except Exception:  # поток не должен умирать из-за одной ошибки
                    pass
                elapsed = time.perf_counter() - t0
                if elapsed < TICK_S:
                    time.sleep(TICK_S - elapsed)
        finally:
            self._dispatch(self._engine.release_all())
            end_high_res_timer()

    def _tick(self) -> None:
        now = time.monotonic() * 1000.0
        with self._lock:
            want = self._want_enabled
            cfg = self._cfg
            dirty = self._cfg_dirty
            self._cfg_dirty = False

        if dirty:
            self._dispatch(self._engine.release_all())
            self._engine.set_config(cfg)

        hk = self._hotkey_down(cfg["hotkey"])
        if hk and not self._prev_hotkey:
            with self._lock:
                want = not self._want_enabled
                self._want_enabled = want
        self._prev_hotkey = hk

        if want != self._enabled:
            if not want:
                self._dispatch(self._engine.release_all())
            self._enabled = want

        if self._enabled:
            state = self._reader.poll()
            self._dispatch(self._engine.update(state, now))
            connected = state.connected
        else:
            connected = False
            if now - self._last_poll > 500:      # редкий опрос для индикатора
                self._last_poll = now
                connected = self._reader.poll().connected
                if connected:
                    self._engine.update(LiveState(), now)

        with self._lock:
            self._status = {"enabled": self._enabled, "connected": connected, "hotkey_down": hk}
