"""Снимки страниц приложения для проверки вёрстки (offscreen).

Запуск: python tools/shoot.py <папка> [ключи страниц через запятую] [ширина] [высота]
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from u2control.app import _apply_palette  # noqa: E402
from u2control.ui.main_window import NAV, MainWindow  # noqa: E402

out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(os.environ.get("TEMP", ".")) / "u2shots"
out_dir.mkdir(parents=True, exist_ok=True)
keys = sys.argv[2].split(",") if len(sys.argv) > 2 and sys.argv[2] else [k for k, _, _ in NAV]
width = int(sys.argv[3]) if len(sys.argv) > 3 else 1280
height = int(sys.argv[4]) if len(sys.argv) > 4 else 840
wait_ms = int(os.environ.get("SHOOT_WAIT", "2500"))

app = QApplication(sys.argv[:1])
app.setQuitOnLastWindowClosed(False)
_apply_palette(app)
win = MainWindow()
win.resize(width, height)
win.show()
state = {"i": 0}


def grab(k: str) -> None:
    pm = win.grab()
    pm.save(str(out_dir / f"{k}.png"))
    print(f"saved {k}: connected={win.connected} doc={'yes' if win.doc else 'no'} edit_slot={win.edit_slot}")
    QTimer.singleShot(120, capture_next)


def capture_next() -> None:
    if state["i"] >= len(keys):
        win.quit_app()
        return
    k = keys[state["i"]]
    state["i"] += 1
    try:
        win.navigate(k)
    except Exception:
        import traceback
        traceback.print_exc()
        print(f"FAILED {k}", flush=True)
        QTimer.singleShot(150, capture_next)
        return
    app.processEvents()
    if k == "macros":
        QTimer.singleShot(900, lambda: grab(k))
    else:
        QTimer.singleShot(350, lambda: grab(k))


QTimer.singleShot(wait_ms, capture_next)
app.exec()
