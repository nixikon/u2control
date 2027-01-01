"""Тёмная тема приложения: палитра, шрифты, QSS."""
from __future__ import annotations

BG = "#0f1116"
SIDEBAR = "#0b0d11"
CARD = "#171a21"
CARD_HI = "#1e222b"
CARD_HOVER = "#232834"
BORDER = "#2a303c"
FG = "#e9ecf3"
MUTED = "#8d96a8"
ACCENT = "#7c5cff"
ACCENT_HI = "#9278ff"
ACCENT_DIM = "#3a2f78"
GREEN = "#34d399"
YELLOW = "#fbbf24"
RED = "#ff6b6b"
BLUE = "#38bdf8"

FONT_FAMILY = "Segoe UI"


def stylesheet() -> str:
    return f"""
* {{
    font-family: "{FONT_FAMILY}", "Segoe UI", sans-serif;
    font-size: 10pt;
    color: {FG};
    outline: none;
}}
QWidget#root, QMainWindow {{ background: {BG}; }}
QWidget#sidebar {{ background: {SIDEBAR}; border-right: 1px solid {BORDER}; }}
QLabel#appTitle {{ font-size: 12pt; font-weight: 700; }}
QLabel#appSubtitle {{ color: {MUTED}; font-size: 8pt; }}
QLabel#pageTitle {{ font-size: 17pt; font-weight: 700; }}
QLabel#pageSubtitle {{ color: {MUTED}; font-size: 9.5pt; }}
QLabel#cardTitle {{ font-size: 11pt; font-weight: 600; }}
QLabel#cardSubtitle {{ color: {MUTED}; font-size: 9pt; }}
QLabel#hint {{ color: {MUTED}; font-size: 9pt; }}
QLabel#value {{ font-weight: 600; }}
QLabel#bigValue {{ font-size: 16pt; font-weight: 700; }}
QLabel#brand {{ color: {MUTED}; font-size: 8.5pt; }}

QFrame#card {{
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 14px;
}}
QFrame#cardHi {{
    background: {CARD_HI};
    border: 1px solid {BORDER};
    border-radius: 12px;
}}
QFrame#sidebarItem {{
    background: transparent;
    border: none;
    border-radius: 10px;
}}
QFrame#sidebarItem[active="true"] {{
    background: {CARD_HI};
    border: none;
}}

QPushButton {{
    background: {CARD_HI};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 7px 14px;
    color: {FG};
}}
QPushButton:hover {{ background: {CARD_HOVER}; border-color: #3a4152; }}
QPushButton:pressed {{ background: #2a2f3c; }}
QPushButton:disabled {{ color: #5d6575; background: #151820; border-color: #20242d; }}
QPushButton[primary="true"] {{
    background: {ACCENT}; border-color: {ACCENT}; color: white; font-weight: 600;
}}
QPushButton[primary="true"]:hover {{ background: {ACCENT_HI}; border-color: {ACCENT_HI}; }}
QPushButton[primary="true"]:disabled {{ background: {ACCENT_DIM}; border-color: {ACCENT_DIM}; color: #b9b2e0; }}
QPushButton[danger="true"] {{ color: {RED}; }}
QPushButton[danger="true"]:hover {{ border-color: {RED}; }}
QPushButton[flat="true"] {{ background: transparent; border: none; padding: 5px 8px; color: {MUTED}; }}
QPushButton[flat="true"]:hover {{ color: {FG}; background: {CARD_HI}; }}
QPushButton[chip="true"] {{
    background: {CARD_HI}; border: 1px solid {BORDER}; border-radius: 8px; padding: 6px 10px;
}}
QPushButton[chip="true"]:checked {{ background: {ACCENT}; border-color: {ACCENT}; color: white; font-weight: 600; }}
QPushButton[chip="true"]:hover {{ border-color: {ACCENT_HI}; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: {CARD_HI};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 6px 9px;
    selection-background-color: {ACCENT};
    min-height: 18px;
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{ color: #5d6575; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background: {CARD_HI}; border: 1px solid {BORDER}; selection-background-color: {ACCENT}; padding: 4px;
    outline: none;
}}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    width: 16px; border: none; background: transparent;
}}

QSlider::groove:horizontal {{ height: 6px; background: #2b303c; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 3px; }}
QSlider::handle:horizontal {{
    width: 16px; height: 16px; margin: -5px 0; border-radius: 8px; background: #ffffff; border: 2px solid {ACCENT};
}}
QSlider::handle:horizontal:hover {{ border-color: {ACCENT_HI}; }}
QSlider::groove:horizontal:disabled {{ background: #1d2129; }}
QSlider::sub-page:horizontal:disabled {{ background: #3a3f52; }}
QSlider::handle:horizontal:disabled {{ background: #5d6575; border-color: #3a3f52; }}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid #3a4152; background: {CARD_HI}; }}
QCheckBox::indicator:hover {{ border-color: {ACCENT}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; image: none; }}
QCheckBox::indicator:disabled {{ background: #14171d; border-color: #232833; }}

QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #303646; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #3d4559; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #303646; border-radius: 4px; min-width: 30px; }}
QScrollBar::handle:horizontal:hover {{ background: #3d4559; }}

QTableWidget, QListWidget, QTreeWidget {{
    background: transparent; border: none; gridline-color: transparent;
    selection-background-color: {CARD_HOVER}; selection-color: {FG}; outline: none;
}}
QHeaderView::section {{
    background: transparent; border: none; border-bottom: 1px solid {BORDER}; color: {MUTED};
    padding: 6px 8px; font-size: 9pt; font-weight: 600;
}}
QTableWidget::item {{ padding: 4px 8px; border-bottom: 1px solid #20242d; }}
QTableWidget::item:selected {{ background: {CARD_HOVER}; }}
QListWidget::item {{ padding: 8px 10px; border-radius: 8px; }}
QListWidget::item:selected {{ background: {CARD_HOVER}; }}
QListWidget::item:hover {{ background: {CARD_HI}; }}

QDialog {{ background: {BG}; }}
QToolTip {{ background: #242936; color: {FG}; border: 1px solid {BORDER}; padding: 5px 7px; border-radius: 6px; }}
QMenu {{ background: {CARD_HI}; border: 1px solid {BORDER}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {CARD_HOVER}; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 5px 8px; }}

QProgressBar {{ background: {CARD_HI}; border: none; border-radius: 4px; height: 8px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}

QFrame#divider {{ background: {BORDER}; max-height: 1px; min-height: 1px; border: none; }}
QFrame#vdivider {{ background: {BORDER}; max-width: 1px; min-width: 1px; border: none; }}
QLabel#pill {{ border-radius: 10px; padding: 3px 10px; font-size: 8.5pt; font-weight: 600; }}
QWidget#header {{ background: {BG}; border-bottom: 1px solid {BORDER}; }}
QPushButton#nav {{
    background: transparent; border: none; border-radius: 10px; padding: 10px 14px; text-align: left;
    color: {MUTED}; font-weight: 600; font-size: 10pt;
}}
QPushButton#nav:hover {{ background: {CARD}; color: {FG}; }}
QPushButton#nav:checked {{ background: rgba(124, 92, 255, 0.17); color: #cdc2ff; }}
QPushButton#sidebarExit {{ background: transparent; border: none; text-align: left; color: {MUTED}; padding: 8px 14px; }}
QPushButton#sidebarExit:hover {{ color: {FG}; }}

/* --- драйвер-стиль: сайдбар, верхняя панель, плитки --- */
QLabel#sectionLabel {{
    color: #626c80; font-size: 7.8pt; font-weight: 700; padding: 12px 12px 4px 12px;
}}
QPushButton#nav {{ padding: 9px 12px; font-size: 9.6pt; icon-size: 18px; }}
QWidget#topbar {{ background: {BG}; border-bottom: 1px solid {BORDER}; }}
QLabel#deviceName {{ font-size: 11.5pt; font-weight: 700; }}
QLabel#thumbBox {{
    background: {CARD}; border: 1px solid {BORDER}; border-radius: 10px; padding: 3px;
}}
QPushButton#seg {{
    background: transparent; border: 1px solid {BORDER}; border-radius: 8px; padding: 5px 14px;
    color: {MUTED}; font-weight: 600;
}}
QPushButton#seg:hover {{ color: {FG}; border-color: #3d4558; }}
QPushButton#seg:checked {{ background: rgba(124, 92, 255, 0.22); border-color: {ACCENT}; color: #ffffff; }}

QPushButton#tile {{
    background: {CARD_HI}; border: 1px solid {BORDER}; border-radius: 11px; padding: 10px 12px;
    text-align: left; font-weight: 600; icon-size: 18px;
}}
QPushButton#tile:hover {{ background: {CARD_HOVER}; border-color: #3d4558; }}

QPushButton#funcChip {{
    background: #1b1f29; border: 1px solid #2f3645; border-radius: 9px; padding: 6px 4px;
    font-weight: 600; font-size: 9.2pt; color: #d5dbe8;
}}
QPushButton#funcChip:hover {{ border-color: {ACCENT_HI}; color: #ffffff; }}
QPushButton#funcChip:checked {{
    background: rgba(124, 92, 255, 0.28); border: 1px solid {ACCENT}; color: #ffffff;
}}
QPushButton#funcChip:disabled {{ color: #5d6575; }}

QPushButton#row {{
    background: transparent; border: none; text-align: left; padding: 6px 10px; border-radius: 8px;
    font-weight: 500; color: #dfe4ee;
}}
QPushButton#row:hover {{ background: {CARD_HI}; }}
QPushButton#row:checked {{ background: rgba(124, 92, 255, 0.20); color: #ffffff; font-weight: 600; }}

QLabel#selBadge {{
    background: rgba(124, 92, 255, 0.22); border: 1px solid {ACCENT}; border-radius: 21px;
    color: #ffffff; font-weight: 700; font-size: 12pt;
}}
QLabel#groupLabel {{
    color: {MUTED}; font-size: 8.4pt; font-weight: 700; padding-top: 4px;
}}
QPushButton#effectTile {{
    background: {CARD_HI}; border: 1px solid {BORDER}; border-radius: 12px; padding: 9px 12px;
    text-align: left; font-weight: 600; font-size: 9.5pt; icon-size: 32px;
}}
QPushButton#effectTile:hover {{ background: {CARD_HOVER}; border-color: #3d4558; }}
QPushButton#effectTile:checked {{ background: rgba(124, 92, 255, 0.17); border: 1px solid {ACCENT}; color: #ffffff; }}
"""
