"""Сгенерировать packaging/u2control.ico (тёмно-фиолетовый значок с «U2»)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "packaging" / "u2control.ico"
OUT.parent.mkdir(exist_ok=True)


def render(size: int) -> Image.Image:
    scale = 4
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # градиент
    grad = Image.new("RGBA", (s, s))
    gp = grad.load()
    c1 = (143, 118, 255)
    c2 = (76, 48, 214)
    for y in range(s):
        for x in range(s):
            t = (x + y) / (2 * s - 2)
            gp[x, y] = (int(c1[0] + (c2[0] - c1[0]) * t), int(c1[1] + (c2[1] - c1[1]) * t),
                        int(c1[2] + (c2[2] - c1[2]) * t), 255)
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle([s * 0.045, s * 0.045, s * 0.955, s * 0.955], radius=s * 0.24, fill=255)
    img.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(img)
    font = None
    for name in ("segoeuib.ttf", "arialbd.ttf"):
        try:
            font = ImageFont.truetype(name, int(s * 0.36))
            break
        except OSError:
            continue
    if font is None:
        font = ImageFont.load_default()
    text = "U2"
    box = d.textbbox((0, 0), text, font=font)
    tw, th = box[2] - box[0], box[3] - box[1]
    d.text(((s - tw) / 2 - box[0], (s - th) / 2 - box[1] - s * 0.01), text, font=font, fill=(255, 255, 255, 255))
    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    sizes = [16, 24, 32, 48, 64, 128, 256]
    imgs = [render(sz) for sz in sizes]
    imgs[-1].save(OUT, format="ICO", sizes=[(sz, sz) for sz in sizes], append_images=imgs[:-1])
    print("saved", OUT)


if __name__ == "__main__":
    main()
