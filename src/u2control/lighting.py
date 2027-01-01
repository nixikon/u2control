"""Готовые варианты подсветки колец стиков.

Геймпад поддерживает темы: динамическая (2), колесо (3), пользовательская (4, статические
цвета 24 светодиодов), выключена (5). Здесь собраны пресеты, которые приложение применяет
через эти темы:
  * статическая (тема 4) — 24 светодиода (по 12 вокруг каждого стика) раскрашиваются
    шаблонами: сплошной цвет, градиенты, радуга, волна, шахматка, секторы, комета и др.;
  * динамическая (темы 2 «перелив» и 3 «колесо») — 12 готовых пар цветов, которые
    пользователь может менять.

Индексация светодиодов: 0..11 — левое кольцо (по часовой стрелке от верха),
12..23 — правое кольцо.
"""
from __future__ import annotations

import colorsys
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


# --------------------------------------------------------------------------- динамическая тема: пресеты пар цветов
# Используются и для «перелива» (тема 2), и для «колеса» (тема 3); цвета можно менять в интерфейсе.
DYNAMIC_PRESETS: list[tuple[str, str, str]] = [
    ("Неон", "#7c5cff", "#22d3ee"),
    ("Закат", "#ff7a59", "#7c3aed"),
    ("Океан", "#38bdf8", "#1d4ed8"),
    ("Лес", "#4ade80", "#065f46"),
    ("Огонь", "#ffb020", "#dc2626"),
    ("Лёд", "#e0f2fe", "#60a5fa"),
    ("Кислота", "#a3e635", "#c026d3"),
    ("Роза", "#ff8fb3", "#8b5cf6"),
    ("Золото", "#fde047", "#b45309"),
    ("Космос", "#c084fc", "#312e81"),
    ("Мята", "#5eead4", "#0d9488"),
    ("Ретро", "#f472b6", "#38bdf8"),
]
