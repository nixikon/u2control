"""Подготовка фото геймпада для интерфейса (передняя и задняя сторона).

Исходники — официальные снимки 8BitDo Ultimate 2 Wireless (чёрный):
  * передняя сторона (1500x1500): карточка товара Amazon, ASIN B0GWV1GJ8T
    https://m.media-amazon.com/images/I/61m83xtpgsL._SL1500_.jpg
    (вырезается только геймпад, без донгла справа и логотипа TMR; голубые LED-кольца
    приглушаются до нейтрально-серых, чтобы поверх рисовались цвета подсветки)
  * задняя сторона (1000x1000, вид сзади на белом фоне): магазин 8bitdo.com.pk
    https://8bitdo.com.pk/wp-content/uploads/2026/07/8BitDo-Ultimate-2-Wireless-3-8bitdo.com_.pk_.webp

Результат:
  src/u2control/assets/ultimate2_black.png       — передняя сторона, 1172x864, прозрачный фон
  src/u2control/assets/ultimate2_black_back.png  — задняя сторона, 1172x864, прозрачный фон,
                                                    вписана в ту же логическую рамку, что и передняя

Запуск:
  python tools/prepare_gamepad_asset.py front <исходник> [--debug <папка>]
  python tools/prepare_gamepad_asset.py back  <исходник> [--debug <папка>]
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "src" / "u2control" / "assets"
OUT_FRONT = ASSETS / "ultimate2_black.png"
OUT_BACK = ASSETS / "ultimate2_black_back.png"

# передняя сторона: область геймпада в исходнике 1500x1500 (без донгла и логотипа)
CROP_FRONT = (28, 322, 1222, 1212)
RING_CENTERS = [(272, 563), (791, 757)]
RING_ZONE_R = 108

CANVAS = (1172, 864)   # общая логическая рамка для обеих сторон (координаты виджетов)


def _load_1500(src: Path) -> Image.Image:
    im = Image.open(src).convert("RGB")
    if im.size != (1500, 1500):
        im = im.resize((1500, 1500), Image.LANCZOS)
    return im


def _remove_white_bg(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Белый фон (связный с краем) -> прозрачность; кромка очищается color-to-alpha по белому."""
    mn = rgb.min(axis=2)
    mx = rgb.max(axis=2)
    whiteish = (mn >= 225) & ((mx - mn) <= 16)
    lab, _n = ndimage.label(whiteish)
    border_labels = set(np.unique(np.concatenate([lab[0, :], lab[-1, :], lab[:, 0], lab[:, -1]])))
    border_labels.discard(0)
    bg = np.isin(lab, list(border_labels))
    alpha = np.where(bg, 0.0, 1.0).astype(np.float32)
    out_rgb = rgb.copy()
    band = ndimage.binary_dilation(bg, iterations=2) & ~bg
    a_band = np.clip(1.0 - mn / 255.0, 0.0, 1.0)
    safe = np.maximum(a_band, 0.02)
    un = np.clip((rgb - (1.0 - a_band[..., None]) * 255.0) / safe[..., None], 0.0, 255.0)
    alpha = np.where(band, a_band, alpha)
    out_rgb = np.where(band[..., None], un, out_rgb)
    return out_rgb, alpha


def build_front(src: Path, debug_dir: Path | None = None) -> Image.Image:
    im = _load_1500(src)
    crop = im.crop(CROP_FRONT)
    rgb = np.asarray(crop).astype(np.float32)
    h, w = rgb.shape[:2]
    out_rgb, alpha = _remove_white_bg(rgb)

    # --- приглушаем голубые LED-кольца (переводим в нейтральный серый)
    ys, xs = np.mgrid[0:h, 0:w]
    zone = np.zeros((h, w), dtype=bool)
    for (cx, cy) in RING_CENTERS:
        zone |= (xs - (cx - CROP_FRONT[0])) ** 2 + (ys - (cy - CROP_FRONT[1])) ** 2 <= RING_ZONE_R ** 2
    r, g, b = out_rgb[..., 0], out_rgb[..., 1], out_rgb[..., 2]
    dom = b - r
    strong = zone & (dom > 6.0)
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    gray = np.stack([lum * 0.90, lum * 0.92, lum * 0.97], axis=-1)
    t = np.clip((dom - 6.0) / 46.0, 0.0, 1.0)
    t = np.where(strong, np.maximum(t, 0.35), 0.0)
    soft = np.clip((ndimage.gaussian_filter(zone.astype(np.float32), 3.0) - 0.05) / 0.5, 0.0, 1.0)
    t = np.where(strong, t * soft, 0.0)
    out_rgb = out_rgb * (1.0 - t[..., None]) + gray * t[..., None]
    dim = strong & (lum > 26)
    out_rgb = np.where(dim[..., None], out_rgb * (1.0 - 0.35) + (lum[..., None] * 0.62) * 0.35, out_rgb)

    rgba = np.dstack([np.clip(out_rgb, 0, 255), np.clip(alpha * 255.0, 0, 255)]).astype(np.uint8)
    result = Image.fromarray(rgba, "RGBA")
    bbox = result.getbbox()
    if bbox:
        result = result.crop(bbox)
    ASSETS.mkdir(parents=True, exist_ok=True)
    result.save(OUT_FRONT, optimize=True)
    print("saved", OUT_FRONT, result.size)
    if debug_dir is not None:
        _save_debug(result, debug_dir, "front")
    return result


def build_back(src: Path, debug_dir: Path | None = None) -> Image.Image:
    im = Image.open(src).convert("RGB")
    rgb = np.asarray(im).astype(np.float32)
    out_rgb, alpha = _remove_white_bg(rgb)
    rgba = np.dstack([np.clip(out_rgb, 0, 255), np.clip(alpha * 255.0, 0, 255)]).astype(np.uint8)
    cut = Image.fromarray(rgba, "RGBA")
    bbox = cut.getbbox()
    if bbox:
        cut = cut.crop(bbox)
    # вписываем в общую рамку 1172x864 по ширине, по центру по вертикали
    cw, ch = CANVAS
    scale = min(cw / cut.size[0], ch / cut.size[1], 1.30)
    new_size = (min(cw, int(round(cut.size[0] * scale))), min(ch, int(round(cut.size[1] * scale))))
    cut = cut.resize(new_size, Image.LANCZOS)
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    canvas.paste(cut, ((cw - cut.size[0]) // 2, (ch - cut.size[1]) // 2), cut)
    ASSETS.mkdir(parents=True, exist_ok=True)
    canvas.save(OUT_BACK, optimize=True)
    print("saved", OUT_BACK, canvas.size)
    if debug_dir is not None:
        _save_debug(canvas, debug_dir, "back")
    return canvas


def _save_debug(result: Image.Image, debug_dir: Path, tag: str) -> None:
    debug_dir.mkdir(parents=True, exist_ok=True)
    dbg = Image.new("RGB", result.size, (23, 26, 33))
    dbg.paste(result, (0, 0), result)
    dr = ImageDraw.Draw(dbg)
    try:
        font = ImageFont.truetype("arial.ttf", 11)
    except OSError:
        font = ImageFont.load_default()
    for x in range(0, result.size[0], 50):
        strong = x % 100 == 0
        dr.line([(x, 0), (x, result.size[1])], fill=(255, 255, 255) if strong else (64, 72, 90), width=1)
        if strong:
            dr.text((x + 2, 2), str(x), fill=(255, 230, 120), font=font)
            dr.text((x + 2, result.size[1] - 14), str(x), fill=(255, 230, 120), font=font)
    for y in range(0, result.size[1], 50):
        strong = y % 100 == 0
        dr.line([(0, y), (result.size[0], y)], fill=(255, 255, 255) if strong else (64, 72, 90), width=1)
        if strong:
            dr.text((2, y + 2), str(y), fill=(255, 230, 120), font=font)
            dr.text((result.size[0] - 30, y + 2), str(y), fill=(255, 230, 120), font=font)
    dbg.save(debug_dir / f"gamepad_{tag}_grid.jpg", quality=88)
    result.save(debug_dir / f"gamepad_{tag}.png")


def main() -> int:
    if len(sys.argv) < 3 or sys.argv[1] not in ("front", "back"):
        print(__doc__)
        return 2
    side = sys.argv[1]
    src = Path(sys.argv[2])
    debug = Path(sys.argv[sys.argv.index("--debug") + 1]) if "--debug" in sys.argv else None
    if side == "front":
        build_front(src, debug)
    else:
        build_back(src, debug)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
