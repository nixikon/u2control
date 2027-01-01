"""Движок ПК-ремапа: чистая логика без ОС (вход LiveState -> события ввода).

События: ("key_down", vk), ("key_up", vk), ("mouse_down", button), ("mouse_up", button),
("wheel", delta), ("move", (dx, dy)).
"""
from __future__ import annotations

import copy
import heapq
import math

from ..live import XINPUT_SOURCES

SOURCES = list(XINPUT_SOURCES)
MOUSE_BUTTONS = ["left", "right", "middle", "x1", "x2"]
ACTION_TYPES = ("none", "key", "mouse_button", "wheel", "macro")
MODES = ("hold", "toggle", "turbo")


def default_config() -> dict:
    return {
        "version": 1,
        "hotkey": {"vk": 0x7B, "ctrl": True, "shift": True, "alt": False},   # Ctrl+Shift+F12
        "rules": {src: {"type": "none"} for src in SOURCES},
        "stick_mouse": {
            "ls": {"enabled": False, "deadzone": 0.15, "max_speed": 700, "exponent": 1.6},
            "rs": {"enabled": False, "deadzone": 0.15, "max_speed": 700, "exponent": 1.6},
        },
    }


def _norm_rule(raw) -> dict:
    if not isinstance(raw, dict):
        return {"type": "none"}
    typ = raw.get("type")
    if typ == "key" and isinstance(raw.get("vk"), int) and 0 < raw["vk"] < 256:
        mode = raw.get("mode") if raw.get("mode") in MODES else "hold"
        rate = raw.get("rate_hz", 20)
        rate = rate if isinstance(rate, (int, float)) and 1 <= rate <= 60 else 20
        return {"type": "key", "vk": raw["vk"], "mode": mode, "rate_hz": rate}
    if typ == "mouse_button" and raw.get("button") in MOUSE_BUTTONS:
        mode = raw.get("mode") if raw.get("mode") in MODES else "hold"
        rate = raw.get("rate_hz", 20)
        rate = rate if isinstance(rate, (int, float)) and 1 <= rate <= 60 else 20
        return {"type": "mouse_button", "button": raw["button"], "mode": mode, "rate_hz": rate}
    if typ == "wheel":
        delta = raw.get("delta", 1)
        delta = 1 if delta not in (-1, 1) else delta
        rate = raw.get("rate_hz", 12)
        rate = rate if isinstance(rate, (int, float)) and 1 <= rate <= 60 else 12
        return {"type": "wheel", "delta": delta, "rate_hz": rate}
    if typ == "macro" and isinstance(raw.get("steps"), list):
        steps = []
        for st in raw["steps"][:64]:
            if not isinstance(st, dict):
                continue
            t = st.get("type")
            if t == "key" and isinstance(st.get("vk"), int) and 0 < st["vk"] < 256:
                steps.append({"type": "key", "vk": st["vk"], "hold_ms": _clamp_ms(st.get("hold_ms", 40))})
            elif t == "mouse_button" and st.get("button") in MOUSE_BUTTONS:
                steps.append({"type": "mouse_button", "button": st["button"],
                              "hold_ms": _clamp_ms(st.get("hold_ms", 40))})
            elif t == "delay":
                steps.append({"type": "delay", "ms": _clamp_ms(st.get("ms", 50))})
        return {"type": "macro", "steps": steps}
    return {"type": "none"}


def _clamp_ms(v) -> int:
    try:
        return max(0, min(5000, int(v)))
    except (TypeError, ValueError):
        return 40


def normalize_config(cfg: dict | None) -> dict:
    """Привести загруженный JSON к безопасному виду, сохранив неизвестные поля на будущее."""
    base = default_config()
    if not isinstance(cfg, dict):
        return base
    out = copy.deepcopy(base)
    hk = cfg.get("hotkey")
    if isinstance(hk, dict) and isinstance(hk.get("vk"), int) and 0 < hk["vk"] < 256:
        out["hotkey"] = {"vk": hk["vk"], "ctrl": bool(hk.get("ctrl")), "shift": bool(hk.get("shift")),
                         "alt": bool(hk.get("alt"))}
    rules = cfg.get("rules")
    if isinstance(rules, dict):
        out["rules"] = {src: _norm_rule(rules.get(src)) for src in SOURCES}
    sm = cfg.get("stick_mouse")
    if isinstance(sm, dict):
        for key in ("ls", "rs"):
            s = sm.get(key)
            if isinstance(s, dict):
                dz = s.get("deadzone", 0.15)
                ms = s.get("max_speed", 700)
                ex = s.get("exponent", 1.6)
                out["stick_mouse"][key] = {
                    "enabled": bool(s.get("enabled")),
                    "deadzone": min(0.8, max(0.0, float(dz) if isinstance(dz, (int, float)) else 0.15)),
                    "max_speed": min(5000, max(50, int(ms) if isinstance(ms, (int, float)) else 700)),
                    "exponent": min(4.0, max(1.0, float(ex) if isinstance(ex, (int, float)) else 1.6)),
                }
    return out


class RemapEngine:
    """Преобразует состояние геймпада в события клавиатуры/мыши.

    Держит «токены» нажатий: один и тот же выход (клавиша) может быть нажат
    несколькими правилами/макросами одновременно и отпускается, когда снят
    последний токен.
    """

    def __init__(self, cfg: dict | None = None):
        self.cfg = normalize_config(cfg)
        self._held: dict[tuple, set[str]] = {}
        self._prev_pressed: frozenset = frozenset()
        self._toggles: dict[str, bool] = {}
        self._turbo: dict[str, list] = {}
        self._wheel_next: dict[str, float] = {}
        self._pending: list[tuple[float, int, str, str, tuple]] = []
        self._seq = 0
        self._acc = {"ls": [0.0, 0.0], "rs": [0.0, 0.0]}
        self._last_now: float | None = None
        self._out: list[tuple] = []

    def set_config(self, cfg: dict | None) -> None:
        self.cfg = normalize_config(cfg)

    # ------------------------------------------------------------ выходы
    def _acquire(self, token: str, out: tuple) -> None:
        tokens = self._held.setdefault(out, set())
        if not tokens:
            self._out.append(("key_down", out[1]) if out[0] == "key" else ("mouse_down", out[1]))
        tokens.add(token)

    def _release(self, token: str, out: tuple) -> None:
        tokens = self._held.get(out)
        if not tokens or token not in tokens:
            return
        tokens.discard(token)
        if not tokens:
            del self._held[out]
            self._out.append(("key_up", out[1]) if out[0] == "key" else ("mouse_up", out[1]))

    def release_all(self) -> list[tuple]:
        """Отпустить всё удерживаемое и очистить состояние (при выключении/смене настроек)."""
        self._out = []
        self._pending.clear()
        self._toggles.clear()
        self._turbo.clear()
        self._wheel_next.clear()
        self._acc = {"ls": [0.0, 0.0], "rs": [0.0, 0.0]}
        self._prev_pressed = frozenset()
        for out, tokens in list(self._held.items()):
            tokens.clear()
            self._out.append(("key_up", out[1]) if out[0] == "key" else ("mouse_up", out[1]))
        self._held.clear()
        events, self._out = self._out, []
        return events

    # ------------------------------------------------------------ правила
    def _rule_out(self, rule: dict) -> tuple | None:
        if rule["type"] == "key":
            return ("key", rule["vk"])
        if rule["type"] == "mouse_button":
            return ("mouse", rule["button"])
        return None

    def _trigger_macro(self, src: str, steps: list[dict], now: float) -> None:
        t = now
        for n, st in enumerate(steps):
            typ = st.get("type")
            if typ == "delay":
                t += st.get("ms", 50)
                continue
            hold = st.get("hold_ms", 40)
            token = f"macro:{src}:{n}"
            out = ("key", st["vk"]) if typ == "key" else ("mouse", st["button"])
            self._seq += 1
            heapq.heappush(self._pending, (t, self._seq, "down", token, out))
            self._seq += 1
            heapq.heappush(self._pending, (t + hold, self._seq, "up", token, out))
            t += hold

    def _process_rules(self, pressed: frozenset, now: float) -> None:
        prev = self._prev_pressed
        for src in SOURCES:
            rule = self.cfg["rules"].get(src) or {"type": "none"}
            typ = rule["type"]
            is_down = src in pressed
            was_down = src in prev
            rising, falling = is_down and not was_down, was_down and not is_down

            if typ == "none":
                continue
            if typ == "macro":
                if rising:
                    self._trigger_macro(src, rule["steps"], now)
                continue
            if typ == "wheel":
                period = 1000.0 / rule["rate_hz"]
                if rising:
                    self._out.append(("wheel", rule["delta"]))
                    self._wheel_next[src] = now + max(period, 250.0 / rule["rate_hz"])
                elif is_down and now >= self._wheel_next.get(src, now):
                    self._out.append(("wheel", rule["delta"]))
                    self._wheel_next[src] = now + period
                elif falling:
                    self._wheel_next.pop(src, None)
                continue

            out = self._rule_out(rule)
            if out is None:
                continue
            mode = rule["mode"]
            token = f"rule:{src}"
            if mode == "hold":
                if rising:
                    self._acquire(token, out)
                elif falling:
                    self._release(token, out)
            elif mode == "toggle":
                if rising:
                    on = not self._toggles.get(src, False)
                    self._toggles[src] = on
                    if on:
                        self._acquire(token, out)
                    else:
                        self._release(token, out)
            elif mode == "turbo":
                period = 1000.0 / rule["rate_hz"]
                hold = min(30.0, period * 0.5)
                st = self._turbo.get(src)
                if falling:
                    if st is not None:
                        self._release(token, out)
                    self._turbo.pop(src, None)
                elif rising:
                    self._acquire(token, out)
                    self._turbo[src] = ["down", now + hold, period, hold]
                elif st is not None:
                    phase, next_t, period_v, hold_v = st
                    if now >= next_t:
                        if phase == "down":
                            self._release(token, out)
                            st[0] = "gap"
                            st[1] = now + max(1.0, period_v - hold_v)
                        else:
                            self._acquire(token, out)
                            st[0] = "down"
                            st[1] = now + hold_v

    def _process_macros(self, now: float) -> None:
        while self._pending and self._pending[0][0] <= now:
            _due, _seq, action, token, out = heapq.heappop(self._pending)
            if action == "down":
                self._acquire(token, out)
            else:
                self._release(token, out)

    def _process_sticks(self, state, dt_s: float) -> None:
        for key in ("ls", "rs"):
            conf = self.cfg["stick_mouse"][key]
            if not conf["enabled"]:
                self._acc[key] = [0.0, 0.0]
                continue
            x, y = state.ls if key == "ls" else state.rs
            mag = math.hypot(x, y)
            dz = conf["deadzone"]
            if mag <= dz:
                self._acc[key] = [0.0, 0.0]
                continue
            norm = min(1.0, (mag - dz) / max(1e-6, 1.0 - dz))
            speed = conf["max_speed"] * (norm ** conf["exponent"])
            ux, uy = x / mag, y / mag
            acc = self._acc[key]
            acc[0] += ux * speed * dt_s
            acc[1] += -uy * speed * dt_s      # в экранных координатах Y растёт вниз
            dx, dy = int(acc[0]), int(acc[1])
            if dx or dy:
                acc[0] -= dx
                acc[1] -= dy
                self._out.append(("move", (dx, dy)))

    # ------------------------------------------------------------ главный вход
    def update(self, state, now_ms: float) -> list[tuple]:
        """Вызывать каждый тик; ``state`` — LiveState (connected=False допустим)."""
        self._out = []
        dt_s = 0.004 if self._last_now is None else max(0.0, min(0.05, (now_ms - self._last_now) / 1000.0))
        self._last_now = now_ms
        pressed = state.pressed() if state.connected else frozenset()
        self._process_rules(pressed, now_ms)
        self._process_macros(now_ms)
        if state.connected:
            self._process_sticks(state, dt_s)
        self._prev_pressed = pressed
        events, self._out = self._out, []
        return events
