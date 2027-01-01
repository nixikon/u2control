"""Точка входа приложения U2 Control."""
from __future__ import annotations

import argparse
import sys
import traceback

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QMessageBox

from . import APP_NAME, __version__, paths, settings as app_settings
from .ui import theme


def _apply_palette(app: QApplication) -> None:
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(theme.BG))
    pal.setColor(QPalette.WindowText, QColor(theme.FG))
    pal.setColor(QPalette.Base, QColor(theme.CARD))
    pal.setColor(QPalette.AlternateBase, QColor(theme.CARD_HI))
    pal.setColor(QPalette.Text, QColor(theme.FG))
    pal.setColor(QPalette.Button, QColor(theme.CARD_HI))
    pal.setColor(QPalette.ButtonText, QColor(theme.FG))
    pal.setColor(QPalette.ToolTipBase, QColor(theme.CARD_HI))
    pal.setColor(QPalette.ToolTipText, QColor(theme.FG))
    pal.setColor(QPalette.Highlight, QColor(theme.ACCENT))
    pal.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    pal.setColor(QPalette.PlaceholderText, QColor(theme.MUTED))
    pal.setColor(QPalette.Mid, QColor(theme.BORDER))
    pal.setColor(QPalette.Dark, QColor(theme.SIDEBAR))
    pal.setColor(QPalette.Light, QColor(theme.CARD_HI))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor("#5d6575"))
    app.setPalette(pal)
    app.setStyleSheet(theme.stylesheet())


def _install_excepthook() -> None:
    def hook(etype, value, tb):
        text = "".join(traceback.format_exception(etype, value, tb))
        try:
            with (paths.app_dir() / "u2control.log").open("a", encoding="utf-8") as f:
                f.write(text + "\n")
        except OSError:
            pass
        try:
            QMessageBox.critical(None, f"{APP_NAME} — ошибка",
                                 f"Непредвиденная ошибка:\n{value}\n\nПодробности записаны в журнал приложения.")
        except Exception:
            pass

    sys.excepthook = hook


def selftest() -> int:
    """Быстрая проверка связи без окна: пишет selftest.json в папку данных (для exe без консоли)."""
    import json
    from .device import Ultimate2Device
    out: dict = {"ok": False}
    try:
        from .ui.gamepad_widget import PHOTO_FILE
        out["photo_asset"] = PHOTO_FILE.is_file()
    except Exception:  # noqa: BLE001
        out["photo_asset"] = False
    try:
        with Ultimate2Device.connect() as dev:
            status = dev.read_status()
            raw = dev.read_config()
            out.update({"ok": True, "status": status, "theme": dev.get_theme(), "config_len": len(raw)})
    except Exception as err:  # noqa: BLE001
        out["error"] = str(err)
    try:
        (paths.app_dir() / "selftest.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass
    return 0 if out.get("ok") else 1


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    parser = argparse.ArgumentParser(prog="u2control", add_help=True)
    parser.add_argument("--minimized", action="store_true", help="запустить свёрнутым в трей")
    parser.add_argument("--selftest", action="store_true", help="проверить связь с геймпадом и выйти")
    args, unknown = parser.parse_known_args(argv[1:])
    if args.selftest:
        return selftest()
    qt_argv = [argv[0]] + unknown

    app = QApplication(qt_argv)
    app.setApplicationName("U2Control")
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationName("U2Control")
    app.setQuitOnLastWindowClosed(False)
    _apply_palette(app)
    _install_excepthook()

    from .ui.main_window import MainWindow, make_icon
    app.setWindowIcon(make_icon())

    prefs = app_settings.load_settings()
    minimized = bool(args.minimized or prefs.get("start_minimized"))
    window = MainWindow(start_minimized=minimized)
    window.show()
    if minimized and window.tray is not None:
        window.hide()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
