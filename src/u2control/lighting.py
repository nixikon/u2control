"""Подсветка колец стиков: статические шаблоны и программные эффекты-анимации.

Геймпад поддерживает темы: динамическая (2), колесо (3), пользовательская (4, 24 светодиода),
выключена (5). Здесь собраны:
  * статическая (тема 4) — 24 светодиода (по 12 вокруг каждого стика) раскрашиваются
    шаблонами: сплошной цвет, градиенты, радуга, волна, шахматка, секторы, комета и др.;
  * динамическая — эффекты-анимации как на клавиатурах (дыхание, плавный перелив, волна,
    радуга, бегущий огонёк, пульс, мерцание, мигание, перемигивание). Кадры считаются здесь
    (``render_effect``), а приложение потоком пишет 24 цвета в RAM геймпада (тема 4) — флеш
    при этом не изнашивается. У левого и правого кольца свои основной и второй цвета.

Индексация светодиодов: 0..11 — левое кольцо (по часовой стрелке от верха),
12..23 — правое кольцо.
"""
from __future__ import annotations

import colorsys
import math
import re

HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

DEFAULT_TEMPLATE_COLORS = {"A": "#7c5cff", "B": "#22d3ee", "C": "#f472b6"}


# --------------------------------------------------------------------------- цвет
def _rgb(color: str) -> tuple[int, int, int]:
    s = str(color).strip()
    if not s.startswith("#"):
        s = "#" + s
    if len(s) == 4:                       # #abc -> #aabbcc
        s = "#" + "".join(ch * 2 for ch in s[1:])
    if not HEX_RE.match(s[:7]):
        s = "#000000"
    s = s[:7]
    return int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16)


def _hex(r: float, g: float, b: float) -> str:
    return "#%02x%02x%02x" % (max(0, min(255, int(round(r)))), max(0, min(255, int(round(g)))),
                              max(0, min(255, int(round(b)))))


def mix(c1: str, c2: str, t: float) -> str:
    """Смешать два цвета: t=0 -> c1, t=1 -> c2."""
    t = max(0.0, min(1.0, float(t)))
    r1, g1, b1 = _rgb(c1)
    r2, g2, b2 = _rgb(c2)
    return _hex(r1 + (r2 - r1) * t, g1 + (g2 - g1) * t, b1 + (b2 - b1) * t)


def hsv_hex(h: float, s: float = 0.85, v: float = 1.0) -> str:
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, max(0.0, min(1.0, s)), max(0.0, min(1.0, v)))
    return _hex(r * 255.0, g * 255.0, b * 255.0)


def _ring(fn) -> list[str]:
    return [fn(k) for k in range(12)]


# --------------------------------------------------------------------------- шаблоны 24 LED
def solid_one(a: str, _b: str = "", _c: str = "") -> list[str]:
    return [a] * 24


def two_rings(a: str, b: str, _c: str = "") -> list[str]:
    return [a] * 12 + [b] * 12


def ring_gradient(a: str, b: str, _c: str = "") -> list[str]:
    ring = _ring(lambda k: mix(a, b, k / 11.0))
    return ring + ring


def span_gradient(a: str, b: str, _c: str = "") -> list[str]:
    return [mix(a, b, i / 23.0) for i in range(24)]


def wave(a: str, b: str, _c: str = "") -> list[str]:
    import math
    ring1 = _ring(lambda k: mix(a, b, (1.0 - math.cos(2 * math.pi * 2 * k / 12.0)) / 2.0))
    ring2 = _ring(lambda k: mix(b, a, (1.0 - math.cos(2 * math.pi * 2 * k / 12.0)) / 2.0))
    return ring1 + ring2


def rainbow(_a: str = "", _b: str = "", _c: str = "") -> list[str]:
    return [hsv_hex(i / 24.0) for i in range(24)]


def rainbow_ring(_a: str = "", _b: str = "", _c: str = "") -> list[str]:
    ring = [hsv_hex(k / 12.0) for k in range(12)]
    return ring + ring


def halves(a: str, b: str, _c: str = "") -> list[str]:
    ring = _ring(lambda k: a if k < 6 else b)
    return ring + ring


def alternate(a: str, b: str, _c: str = "") -> list[str]:
    ring = _ring(lambda k: a if k % 2 == 0 else b)
    ring2 = _ring(lambda k: b if k % 2 == 0 else a)
    return ring + ring2


def sectors(a: str, b: str, _c: str = "") -> list[str]:
    ring1 = _ring(lambda k: a if (k // 3) % 2 == 0 else b)          # 4 сектора по 3 LED
    ring2 = _ring(lambda k: b if (k // 3) % 2 == 0 else a)          # на втором кольце — наоборот
    return ring1 + ring2


def thirds(a: str, b: str, c: str) -> list[str]:
    ring = _ring(lambda k: (a, b, c)[k % 3])
    return ring + ring


def comet(a: str, _b: str = "", _c: str = "", length: int = 5, tail: str = "#05060a") -> list[str]:
    """Яркое «ядро» цвета A с затухающим хвостом; на правом кольце комета сдвинута на пол-кольца."""
    out: list[str] = []
    for ring_idx, head in enumerate((0, 6)):
        for k in range(12):
            dist = (k - head) % 12
            factor = max(0.0, 1.0 - dist / float(length)) if dist < length else 0.0
            out.append(mix(tail, a, factor))
    return out


# (ключ, название, какие цвета нужны, описание)
CUSTOM_PATTERNS: list[tuple[str, str, tuple[str, ...], str]] = [
    ("solid", "Сплошной цвет", ("A",), "Оба кольца светятся одним цветом A."),
    ("rings", "Своё кольцо", ("A", "B"), "Левое кольцо — цвет A, правое — цвет B."),
    ("ring_grad", "Градиент по кольцу", ("A", "B"), "Плавный переход от A к B по каждому кольцу."),
    ("span_grad", "Переход между кольцами", ("A", "B"), "Левое кольцо — A, правое — B, плавный переход по кругу."),
    ("wave", "Волна", ("A", "B"), "Две волны цвета A↔B на каждом кольце, на втором кольце — в противофазе."),
    ("rainbow", "Радуга 24", (), "Все 24 светодиода разными цветами радуги."),
    ("rainbow_ring", "Радуга на кольцо", (), "На каждом кольце — полная радуга из 12 цветов."),
    ("halves", "Полукольца", ("A", "B"), "Половина кольца цветом A, половина — цветом B."),
    ("alternate", "Шахматка", ("A", "B"), "Цвета A и B чередуются через светодиод; на втором кольце — наоборот."),
    ("sectors", "Секторы", ("A", "B"), "Четыре сектора по 3 светодиода через цвет; на втором кольце — наоборот."),
    ("thirds", "Трети", ("A", "B", "C"), "Три цвета A, B и C по кругу."),
    ("comet", "Комета", ("A",), "Яркая «комета» цвета A с затухающим хвостом; на кольцах — со сдвигом."),
]

_PATTERN_FUNCS = {
    "solid": solid_one,
    "rings": two_rings,
    "ring_grad": ring_gradient,
    "span_grad": span_gradient,
    "wave": wave,
    "rainbow": rainbow,
    "rainbow_ring": rainbow_ring,
    "halves": halves,
    "alternate": alternate,
    "sectors": sectors,
    "thirds": thirds,
    "comet": comet,
}


def custom_pattern(key: str, a: str, b: str, c: str) -> list[str]:
    """24 цвета для пользовательской темы по ключу шаблона."""
    fn = _PATTERN_FUNCS.get(key)
    if fn is None:
        raise KeyError(f"неизвестный шаблон подсветки: {key}")
    colors = fn(a, b, c)
    if len(colors) != 24 or not all(HEX_RE.match(x) for x in colors):
        raise ValueError(f"шаблон {key} вернул некорректные цвета")
    return colors


def apply_scope_colors(pattern: list[str], existing: list[str], scope: str) -> list[str]:
    """Смешать 24 цвета шаблона с текущими цветами: ``both`` — весь шаблон,
    ``left`` — только левое кольцо (0..11), ``right`` — только правое (12..23)."""
    if len(pattern) != 24 or len(existing) != 24:
        raise ValueError("нужно ровно 24 цвета")
    if scope == "left":
        return list(pattern[:12]) + list(existing[12:])
    if scope == "right":
        return list(existing[:12]) + list(pattern[12:])
    return list(pattern)


def fill_scope_colors(color: str, existing: list[str], scope: str) -> list[str]:
    """Залить одним цветом оба кольца, только левое или только правое."""
    if len(existing) != 24:
        raise ValueError("нужно ровно 24 цвета")
    if scope == "left":
        return [color] * 12 + list(existing[12:])
    if scope == "right":
        return list(existing[:12]) + [color] * 12
    return [color] * 24


# --------------------------------------------------------------------------- эффекты-анимации (программные)
# (ключ, название, описание) — показываются на странице «Подсветка» в режиме «Динамическая».
EFFECTS: list[tuple[str, str, str]] = [
    ("breathe", "Дыхание", "Плавное затухание и разгорание основного цвета — как дыхание. У каждого кольца свой цвет."),
    ("fade", "Плавный перелив", "Плавный переход основного цвета во второй и обратно. У каждого кольца своя пара цветов."),
    ("wave", "Волна", "По кольцу бежит плавная волна: яркий гребень основного цвета на фоне второго."),
    ("rainbow", "Радуга", "Радуга вращается по кольцу; каждый стик стартует от оттенка своего основного цвета."),
    ("chase", "Бегущий огонёк", "Яркий огонёк с затухающим хвостом бегает по кольцу на фоне второго цвета."),
    ("pulse", "Пульс", "Короткая яркая вспышка основного цвета с плавным затуханием во второй."),
    ("candle", "Мерцание", "Тёплое случайное мерцание, как пламя свечи: от второго цвета к основному."),
    ("blink", "Мигание", "Ритмичное включение и выключение между основным и вторым цветом."),
    ("alternate", "Перемигивание", "Левое и правое кольца по очереди разгораются и гаснут — у каждого свой цвет."),
]
EFFECT_KEYS = {key for key, _title, _desc in EFFECTS}
EFFECT_TITLES = {key: title for key, title, _desc in EFFECTS}

# Настройки эффекта по умолчанию (хранятся в settings.json в ключе "led_effect").
DEFAULT_EFFECT: dict = {
    "enabled": False,
    "effect": "breathe",
    "left_main": "#7c5cff",
    "left_alt": "#22d3ee",
    "right_main": "#ff5ea8",
    "right_alt": "#ffb020",
    "speed": 6,
    "brightness": 100,
    "slot": 0,
}


def normalize_effect(raw: dict | None) -> dict:
    """Проверить и дополнить настройки эффекта значениями по умолчанию."""
    cfg = dict(DEFAULT_EFFECT)
    if not isinstance(raw, dict):
        return cfg
    if raw.get("effect") in EFFECT_KEYS:
        cfg["effect"] = raw["effect"]
    for key in ("left_main", "left_alt", "right_main", "right_alt"):
        val = raw.get(key)
        if isinstance(val, str) and HEX_RE.match(val):
            cfg[key] = val.lower()
    for key, lo, hi in (("speed", 1, 15), ("brightness", 5, 100)):
        try:
            val = int(raw.get(key))
        except (TypeError, ValueError):
            val = cfg[key]
        cfg[key] = max(lo, min(hi, val))
    slot = raw.get("slot")
    if isinstance(slot, int) and slot in (0, 1, 2):
        cfg["slot"] = slot
    cfg["enabled"] = bool(raw.get("enabled", False))
    return cfg


def effect_rate(speed: int | float) -> float:
    """Частота полного цикла эффекта, Гц: скорость 1..15 -> ~0.14..0.98 Гц."""
    speed = max(1.0, min(15.0, float(speed)))
    return 0.08 + 0.06 * speed


def _scale(rgb: tuple[float, float, float], k: float) -> tuple[float, float, float]:
    return rgb[0] * k, rgb[1] * k, rgb[2] * k


def _mix_rgb(a: tuple[float, float, float], b: tuple[float, float, float], k: float) -> tuple[float, float, float]:
    k = max(0.0, min(1.0, k))
    return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k


def _hue_of(rgb: tuple[int, int, int]) -> float:
    return colorsys.rgb_to_hsv(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)[0]


def render_effect(effect: str, phase: float, cfg: dict) -> list[str]:
    """24 цвета кадра эффекта ``effect`` для фазы ``phase`` (0..1 — один полный цикл).

    У левого и правого кольца независимые пары цветов (основной / второй).
    """
    if effect not in EFFECT_KEYS:
        raise KeyError(f"неизвестный эффект подсветки: {effect}")
    cfg = normalize_effect(cfg)
    p = float(phase) % 1.0
    bright = cfg["brightness"] / 100.0
    two_pi = 2.0 * math.pi
    out: list[str] = []
    rings = (
        (True, _rgb(cfg["left_main"]), _rgb(cfg["left_alt"])),
        (False, _rgb(cfg["right_main"]), _rgb(cfg["right_alt"])),
    )
    for left, main, alt in rings:
        for i in range(12):
            u = i / 12.0
            if effect == "breathe":
                env = (0.5 - 0.5 * math.cos(two_pi * p)) ** 1.3
                rgb = _scale(main, env * bright)
            elif effect == "fade":
                k = 0.5 - 0.5 * math.cos(two_pi * p)
                rgb = _scale(_mix_rgb(main, alt, k), bright)
            elif effect == "wave":
                k = (0.5 + 0.5 * math.sin(two_pi * (u - p))) ** 2.2
                rgb = _scale(_mix_rgb(alt, main, k), bright)
            elif effect == "rainbow":
                hue = (_hue_of(main) + u + p) % 1.0
                r, g, b = colorsys.hsv_to_rgb(hue, 1.0, 1.0)
                rgb = _scale((r * 255.0, g * 255.0, b * 255.0), bright)
            elif effect == "chase":
                head = (p * 12.0) % 12.0
                dist = (head - i) % 12.0
                k = math.exp(-dist * 0.55)
                rgb = _scale(_mix_rgb(alt, main, k), bright)
            elif effect == "pulse":
                attack = 0.08
                k = (p / attack) if p < attack else math.exp(-(p - attack) * 4.2)
                rgb = _scale(_mix_rgb(alt, main, k), bright)
            elif effect == "candle":
                seed = i + (0 if left else 17)
                s1 = math.sin(seed * 12.9898) * 43758.5453
                s2 = math.sin(seed * 78.233 + 1.7) * 12345.678
                f1, f2 = s1 - math.floor(s1), s2 - math.floor(s2)
                k = (0.58 + 0.22 * math.sin(two_pi * (p * 3.0 + f1))
                     + 0.12 * math.sin(two_pi * (p * 7.0 + f2))
                     + 0.08 * math.sin(two_pi * (p * 13.0 + f1 + f2)))
                rgb = _scale(_mix_rgb(alt, main, max(0.0, min(1.0, k))), bright)
            elif effect == "blink":
                edge = 0.05
                if p < edge:
                    k = p / edge
                elif p < 0.5:
                    k = 1.0
                elif p < 0.5 + edge:
                    k = 1.0 - (p - 0.5) / edge
                else:
                    k = 0.0
                rgb = _scale(_mix_rgb(alt, main, k), bright)
            else:  # alternate
                k = 0.5 - 0.5 * math.cos(two_pi * p)
                if not left:
                    k = 1.0 - k
                rgb = _scale(_mix_rgb(alt, main, k), bright)
            out.append(_hex(*rgb))
    return out
