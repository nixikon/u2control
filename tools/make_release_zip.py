"""Упаковать portable-сборку dist/U2Control в архив релиза release/U2Control-<версия>-win64.zip.

Запуск: python tools/make_release_zip.py [версия]
Без аргумента версия берётся из src/u2control/__init__.py. Папка data/ (настройки, бэкапы)
в архив не попадает.
"""
from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "dist" / "U2Control"
OUT_DIR = ROOT / "release"


def project_version() -> str:
    text = (ROOT / "src" / "u2control" / "__init__.py").read_text(encoding="utf-8")
    m = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    return m.group(1) if m else "0.0.0"


def main() -> int:
    version = sys.argv[1] if len(sys.argv) > 1 else project_version()
    if not (SRC_DIR / "U2Control.exe").is_file():
        print(f"Нет сборки: {SRC_DIR / 'U2Control.exe'} — сначала соберите exe через PyInstaller")
        return 2
    OUT_DIR.mkdir(exist_ok=True)
    out = OUT_DIR / f"U2Control-{version}-win64.zip"
    if out.exists():
        out.unlink()
    count = 0
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for path in sorted(SRC_DIR.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(SRC_DIR)
            if rel.parts and rel.parts[0].lower() in ("data", "selftest.json"):
                continue
            z.write(path, arcname=str(Path("U2Control") / rel))
            count += 1
    size = out.stat().st_size / 1048576
    print(f"saved {out} ({count} файлов, {size:.1f} МБ)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
