"""Общие виджеты интерфейса: карточки, переключатели, слайдеры, выбор цвета, захват клавиш."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt, Property, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import (QAbstractButton, QColorDialog, QFrame, QHBoxLayout, QLabel, QPushButton,
                               QSizePolicy, QSlider, QVBoxLayout, QWidget)

from ..remap.keys import key_label, vk_from_qt_key
from . import theme


class Card(QFrame):
    """Карточка с вертикальной раскладкой."""

    def __init__(self, parent=None, hi: bool = False, margins=(18, 16, 18, 16), spacing: int = 10):
        super().__init__(parent)
        self.setObjectName("cardHi" if hi else "card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(*margins)
        self.body.setSpacing(spacing)

    def add_title(self, text: str, subtitle: str | None = None) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("cardTitle")
        self.body.addWidget(lbl)
        if subtitle:
            sub = QLabel(subtitle)
            sub.setObjectName("cardSubtitle")
            sub.setWordWrap(True)
            self.body.addWidget(sub)
        return lbl


def hint(text: str, wrap: bool = True) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("hint")
    lbl.setWordWrap(wrap)
    return lbl


def divider() -> QFrame:
    line = QFrame()
    line.setObjectName("divider")
    line.setFixedHeight(1)
    return line


class Pill(QLabel):
    """Цветной бейдж состояния."""

    def __init__(self, text: str = "", color: str | None = None, parent=None):
        super().__init__(text, parent)
        self.setObjectName("pill")
        self.setAlignment(Qt.AlignCenter)
        self.set_state(text, color or theme.MUTED)

    def set_state(self, text: str, color: str) -> None:
        self.setText(text)
        bg = QColor(color)
        bg.setAlpha(38)
        self.setStyleSheet(
            f"QLabel#pill {{ background: rgba({bg.red()},{bg.green()},{bg.blue()},0.16); color: {color}; "
            f"border: 1px solid rgba({bg.red()},{bg.green()},{bg.blue()},0.35); }}")


class ToggleSwitch(QAbstractButton):
    """Переключатель-тумблер."""

    def __init__(self, parent=None, checked: bool = False):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(46, 26)
        self._offset = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"offset", self)
        self._anim.setDuration(130)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._animate)

    def _get_offset(self) -> float:
        return self._offset

    def _set_offset(self, v: float) -> None:
        self._offset = v
        self.update()

    offset = Property(float, _get_offset, _set_offset)

    def _animate(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._offset)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def sizeHint(self) -> QSize:
        return QSize(46, 26)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        track = QRectF(0, 0, self.width(), self.height())
        off = QColor("#2c3240") if self.isEnabled() else QColor("#1c2029")
        on = QColor(theme.ACCENT) if self.isEnabled() else QColor(theme.ACCENT_DIM)
        t = self._offset
        col = QColor(int(off.red() + (on.red() - off.red()) * t),
                     int(off.green() + (on.green() - off.green()) * t),
                     int(off.blue() + (on.blue() - off.blue()) * t))
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        p.drawRoundedRect(track, self.height() / 2, self.height() / 2)
        d = self.height() - 6
        x = 3 + t * (self.width() - d - 6)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QRectF(x, 3, d, d))


class SliderRow(QWidget):
    """Подписанный слайдер: подпись, ползунок, значение."""

    valueChanged = Signal(float)

    def __init__(self, label: str, minimum: float, maximum: float, step: float = 1.0, decimals: int = 0,
                 suffix: str = "", parent=None):
        super().__init__(parent)
        self._min, self._max, self._step, self._decimals, self._suffix = minimum, maximum, step, decimals, suffix
        self._steps = max(1, int(round((maximum - minimum) / step)))
        self._loading = False
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self.label = QLabel(label)
        self.label.setMinimumWidth(150)
        self.label.setMaximumWidth(230)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, self._steps)
        self.slider.setPageStep(max(1, self._steps // 10))
        self.slider.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.valueLbl = QLabel("")
        self.valueLbl.setMinimumWidth(58)
        self.valueLbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.valueLbl.setObjectName("value")
        lay.addWidget(self.label)
        lay.addWidget(self.slider, 1)
        lay.addWidget(self.valueLbl)
        self.slider.valueChanged.connect(self._on_slider)
        self.setValue(minimum)

    def _fmt(self, v: float) -> str:
        return f"{v:.{self._decimals}f}{self._suffix}"

    def value(self) -> float:
        return round(self._min + self.slider.value() * self._step, self._decimals + 2)

    def setValue(self, v: float) -> None:
        v = max(self._min, min(self._max, v))
        idx = int(round((v - self._min) / self._step))
        self._loading = True
        self.slider.setValue(idx)
        self._loading = False
        self.valueLbl.setText(self._fmt(self.value()))

    def _on_slider(self, _idx: int) -> None:
        self.valueLbl.setText(self._fmt(self.value()))
        if not self._loading:
            self.valueChanged.emit(self.value())

    def setEnabledAll(self, enabled: bool) -> None:
        self.slider.setEnabled(enabled)
        self.label.setEnabled(enabled)
        self.valueLbl.setEnabled(enabled)


class ColorButton(QPushButton):
    """Кнопка-образец цвета; по клику открывает палитру."""

    colorChanged = Signal(str)

    def __init__(self, color: str = "#ffffff", parent=None, allow_alpha: bool = False):
        super().__init__(parent)
        self._color = self._norm(color)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(118)
        self.clicked.connect(self._pick)
        self._refresh()

    @staticmethod
    def _norm(color: str) -> str:
        s = str(color).strip()
        if not s.startswith("#"):
            s = "#" + s
        if len(s) > 7:
            s = s[:7]
        c = QColor(s)
        return c.name() if c.isValid() else "#ffffff"

    def color(self) -> str:
        return self._color

    def setColor(self, color: str) -> None:
        self._color = self._norm(color)
        self._refresh()

    def _refresh(self) -> None:
        c = QColor(self._color)
        lum = 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
        fg = "#0b0d11" if lum > 150 else "#ffffff"
        self.setText(self._color.upper())
        self.setStyleSheet(
            f"QPushButton {{ background: {self._color}; color: {fg}; border: 1px solid rgba(255,255,255,0.18); "
            f"border-radius: 8px; padding: 6px 10px; font-weight: 700; }}"
            f"QPushButton:hover {{ border: 1px solid #ffffff; }}")

    def _pick(self) -> None:
        c = QColorDialog.getColor(QColor(self._color), self, "Выберите цвет")
        if c.isValid():
            self.setColor(c.name())
            self.colorChanged.emit(self._color)


_MOUSE_NAMES = {Qt.LeftButton: "left", Qt.RightButton: "right", Qt.MiddleButton: "middle",
                Qt.BackButton: "x1", Qt.ForwardButton: "x2"}


class BindButton(QPushButton):
    """Кнопка захвата: после клика ловит следующее нажатие клавиши или кнопки мыши."""

    captured = Signal(str, object)      # ("key", vk) | ("mouse", "left"|...)

    def __init__(self, parent=None, allow_mouse: bool = True):
        super().__init__(parent)
        self._allow_mouse = allow_mouse
        self._capturing = False
        self._kind: str | None = None
        self._value = None
        self._placeholder = "Назначить…"
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(170)
        self.clicked.connect(self._start_capture)
        self._refresh()

    def set_binding(self, kind: str | None, value=None) -> None:
        self._kind, self._value = kind, value
        self._capturing = False
        self._refresh()

    def binding(self):
        return self._kind, self._value

    def _text(self) -> str:
        if self._capturing:
            return "Нажмите клавишу…" if not self._allow_mouse else "Клавиша или кнопка мыши…"
        if self._kind == "key":
            return key_label(self._value)
        if self._kind == "mouse":
            return {"left": "ЛКМ", "right": "ПКМ", "middle": "СКМ", "x1": "Боковая 1", "x2": "Боковая 2"}.get(
                self._value, str(self._value))
        return self._placeholder

    def _refresh(self) -> None:
        self.setText(self._text())

    def _start_capture(self) -> None:
        self._capturing = True
        self._refresh()
        self.setFocus(Qt.OtherFocusReason)

    def _finish(self, kind: str, value) -> None:
        self._capturing = False
        self._kind, self._value = kind, value
        self._refresh()
        self.captured.emit(kind, value)

    def keyPressEvent(self, event) -> None:
        if not self._capturing:
            super().keyPressEvent(event)
            return
        if event.isAutoRepeat():
            return
        if event.key() == Qt.Key_Escape:
            self._capturing = False
            self._refresh()
            return
        vk = vk_from_qt_key(event.key(), event.nativeVirtualKey())
        if vk is not None:
            self._finish("key", vk)
        event.accept()

    def mousePressEvent(self, event) -> None:
        if self._capturing:
            name = _MOUSE_NAMES.get(event.button())
            if self._allow_mouse and name:
                self._finish("mouse", name)
                event.accept()
                return
            if event.button() == Qt.LeftButton:
                event.accept()
                return
        super().mousePressEvent(event)

    def focusOutEvent(self, event) -> None:
        if self._capturing:
            self._capturing = False
            self._refresh()
        super().focusOutEvent(event)


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


def hbox(*widgets, spacing: int = 8, stretch_at: int | None = None) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(spacing)
    for i, w in enumerate(widgets):
        if w is None:
            lay.addStretch(1)
            continue
        if isinstance(w, QWidget):
            lay.addWidget(w)
        elif isinstance(w, int):
            lay.addSpacing(w)
        else:
            lay.addLayout(w)
    return lay


def page_header(title: str, subtitle: str = "") -> QVBoxLayout:
    lay = QVBoxLayout()
    lay.setContentsMargins(0, 0, 0, 4)
    lay.setSpacing(2)
    t = QLabel(title)
    t.setObjectName("pageTitle")
    lay.addWidget(t)
    if subtitle:
        s = QLabel(subtitle)
        s.setObjectName("pageSubtitle")
        s.setWordWrap(True)
        lay.addWidget(s)
    return lay
