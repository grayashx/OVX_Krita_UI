"""Colour window: palette, RGB and HSB views over Krita's real colours.

The wheel, the sliders, the hex field, the palette swatches and the recent
row all read and write Krita's foreground colour through ManagedColor.
"""

import math

try:
    from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                                 QToolButton, QLineEdit, QGridLayout,
                                 QStackedWidget, QSlider, QSizePolicy)
    from PyQt6.QtCore import Qt, QRectF, QPointF, QSize
    from PyQt6.QtGui import (QPainter, QColor, QConicalGradient, QLinearGradient,
                             QPen, QPixmap)
except ImportError:  # Krita 5
    from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                                 QToolButton, QLineEdit, QGridLayout,
                                 QStackedWidget, QSlider, QSizePolicy)
    from PyQt5.QtCore import Qt, QRectF, QPointF, QSize
    from PyQt5.QtGui import (QPainter, QColor, QConicalGradient, QLinearGradient,
                             QPen, QPixmap)

from . import icons, kapi
from .brush import _RangeRow
from .floating import FloatingPanel

PALETTE = ["#171717", "#4a4442", "#796d68", "#a69e9b", "#d5d0cb", "#f1eee9",
           "#5d2436", "#923c4f", "#d77881", "#e7a9ae", "#e6c4c9", "#ede0df",
           "#243c58", "#48779b", "#79a6bd", "#d9e2e8", "#4b5d42", "#80956d",
           "#c2bd78", "#e6d9a7", "#3d2f24", "#7a5c46", "#c9a98a", "#f0e2d2"]


class _Wheel(QWidget):
    """Hue ring with a saturation/value square inside it."""

    def __init__(self, on_pick):
        super().__init__()
        self.setMinimumSize(QSize(120, 120))
        self.setMaximumSize(QSize(200, 200))
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Expanding)
        self._on_pick = on_pick
        self._hue = 0.0
        self._sat = 1.0
        self._val = 1.0
        self._dragging = None

    def set_hsv(self, hue, sat, val):
        self._hue, self._sat, self._val = hue, sat, val
        self.update()

    def _geometry(self):
        # Always a circle, centred in whatever box the layout gives it, so the
        # wheel grows into the panel instead of leaving an empty band.
        side = max(60.0, min(self.width(), self.height()) - 6.0)
        left = (self.width() - side) / 2.0
        top = (self.height() - side) / 2.0
        rect = QRectF(left, top, side, side)
        inner = rect.adjusted(rect.width() * 0.22, rect.height() * 0.22,
                             -rect.width() * 0.22, -rect.height() * 0.22)
        return rect, inner

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        outer, inner = self._geometry()

        gradient = QConicalGradient(outer.center(), 90)
        for step in range(0, 361, 30):
            gradient.setColorAt(step / 360.0, QColor.fromHsv(step % 360, 255, 255))
        painter.setPen(getattr(Qt, "PenStyle", Qt).NoPen)
        painter.setBrush(gradient)
        painter.drawEllipse(outer)

        painter.setBrush(QColor("#22262c"))
        painter.drawEllipse(outer.adjusted(outer.width() * 0.16,
                                           outer.height() * 0.16,
                                           -outer.width() * 0.16,
                                           -outer.height() * 0.16))

        base = QColor.fromHsv(int(self._hue) % 360, 255, 255)
        horizontal = QLinearGradient(inner.left(), 0, inner.right(), 0)
        horizontal.setColorAt(0.0, QColor(255, 255, 255))
        horizontal.setColorAt(1.0, base)
        painter.setBrush(horizontal)
        painter.drawRect(inner)

        vertical = QLinearGradient(0, inner.top(), 0, inner.bottom())
        vertical.setColorAt(0.0, QColor(0, 0, 0, 0))
        vertical.setColorAt(1.0, QColor(0, 0, 0, 255))
        painter.setBrush(vertical)
        painter.drawRect(inner)

        painter.setPen(QPen(QColor(255, 255, 255, 220), 1.5))
        painter.setBrush(getattr(Qt, "BrushStyle", Qt).NoBrush)
        painter.drawRect(inner)

        # handle
        point = QPointF(inner.left() + inner.width() * self._sat,
                        inner.top() + inner.height() * (1.0 - self._val))
        painter.setBrush(QColor(0, 0, 0, 0))
        painter.setPen(QPen(QColor(0, 0, 0, 160), 3))
        painter.drawEllipse(point, 5, 5)
        painter.setPen(QPen(QColor(255, 255, 255), 1.6))
        painter.drawEllipse(point, 5, 5)

    def _pick(self, position):
        outer, inner = self._geometry()
        centre = outer.center()
        vector = QPointF(position) - centre
        radius = math.hypot(vector.x(), vector.y())
        if radius > inner.width() * 0.5 and radius <= outer.width() * 0.5:
            angle = math.degrees(math.atan2(-vector.y(), vector.x()))
            self._hue = (90.0 - angle) % 360.0
            return "hue"
        inside = QRectF(inner).contains(QPointF(position))
        if inside:
            self._sat = max(0.0, min(1.0, (position.x() - inner.left()) / inner.width()))
            self._val = max(0.0, min(1.0,
                                    1.0 - (position.y() - inner.top()) / inner.height()))
            return "sv"
        return None

    def mousePressEvent(self, event):
        button = getattr(Qt, "MouseButton", Qt).LeftButton
        if event.button() != button:
            return
        position = event.position() if hasattr(event, "position") else event.pos()
        self._dragging = self._pick(position)
        self.update()
        self._on_pick(self._hue, self._sat, self._val, False)

    def mouseMoveEvent(self, event):
        if self._dragging is None:
            return
        position = event.position() if hasattr(event, "position") else event.pos()
        self._pick(position)
        self.update()
        self._on_pick(self._hue, self._sat, self._val, False)

    def mouseReleaseEvent(self, event):
        if self._dragging is not None:
            self._dragging = None
            self._on_pick(self._hue, self._sat, self._val, True)


class ColorPanel(FloatingPanel):
    panel_id = "color"
    default_size = (360, 356)
    panel_icon = "color"
    anchor_spec = ("right", "bottom")

    def __init__(self, host):
        super().__init__("Color")
        self._host = host
        self._syncing = False

        self.fg_box = QLabel()
        self.fg_box.setFixedSize(QSize(34, 24))
        self.bg_box = QLabel()
        self.bg_box.setFixedSize(QSize(26, 20))
        self.header_extra.addWidget(self.bg_box)
        self.header_extra.addWidget(self.fg_box)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._palette_page())
        self.stack.addWidget(self._slider_page("RGB"))
        self.stack.addWidget(self._slider_page("HSB"))
        self.body_layout.addWidget(self.stack, 1)

        self.opacity_row = _RangeRow("Opacity", 0, 100, "%")
        self.opacity_row.slider.valueChanged.connect(self._on_opacity)
        self.opacity_row.slider.valueChanged.connect(
            lambda v: self.opacity_row.show_value(v))
        self.body_layout.addWidget(self.opacity_row)

        tabs = QHBoxLayout()
        tabs.setSpacing(4)
        self.tab_buttons = []
        for index, (label, glyph) in enumerate((("Palette", "grid"),
                                                ("RGB", "color"),
                                                ("HSB", "tone"))):
            btn = QToolButton()
            btn.setObjectName("ibisFlat")
            btn.setCheckable(True)
            btn.setIcon(icons.icon(glyph, 17))
            btn.setText(label)
            btn.setToolButtonStyle(
                getattr(getattr(Qt, "ToolButtonStyle", Qt),
                        "ToolButtonTextBesideIcon"))
            btn.setFixedHeight(28)
            btn.clicked.connect(lambda _=False, i=index: self._set_tab(i))
            tabs.addWidget(btn)
            self.tab_buttons.append(btn)
        self.body_layout.addLayout(tabs)
        self._set_tab(0)

    # -- pages
    def _palette_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)

        grid = QGridLayout()
        grid.setSpacing(5)
        for index, hex_value in enumerate(PALETTE):
            btn = QToolButton()
            btn.setMinimumSize(QSize(28, 24))
            btn.setSizePolicy(QSizePolicy.Policy.Expanding,
                              QSizePolicy.Policy.Expanding)
            btn.setToolTip(hex_value)
            btn.setStyleSheet("QToolButton{background:%s;border:1px solid #8993a0;"
                              "border-radius:4px;}QToolButton:hover{border:2px solid #c3d8f8;}"
                              % hex_value)
            btn.clicked.connect(lambda _=False, c=hex_value: self._apply(QColor(c)))
            grid.addWidget(btn, index // 8, index % 8)
        # Swatches share the free height, so the palette has no empty band.
        for column in range(8):
            grid.setColumnStretch(column, 1)
        for row in range(len(PALETTE) // 8):
            grid.setRowStretch(row, 1)
        box.addLayout(grid, 1)

        self.recent_label = QLabel("Recent")
        self.recent_label.setObjectName("ibisEyebrow")
        self.recent_label.setVisible(False)
        box.addWidget(self.recent_label)
        self.recent_row = QHBoxLayout()
        self.recent_row.setSpacing(5)
        self.recent_row.addStretch(1)
        box.addLayout(self.recent_row)
        return page

    def _slider_page(self, mode):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)

        if mode == "HSB":
            self.wheel = _Wheel(self._on_wheel)
            row = QHBoxLayout()
            row.addWidget(self.wheel, 1)
            box.addLayout(row, 1)
            labels = (("H", 0, 359), ("S", 0, 100), ("B", 0, 100))
        else:
            labels = (("R", 0, 255), ("G", 0, 255), ("B", 0, 255))

        self.mode_rows = {}
        for label, minimum, maximum in labels:
            row_widget = _RangeRow(label, minimum, maximum, "", fixed_width=38)
            row_widget.slider.valueChanged.connect(
                lambda _=0, m=mode: self._on_components(m))
            row_widget.slider.valueChanged.connect(
                lambda v, r=row_widget: r.show_value(v))
            self.mode_rows["%s.%s" % (mode, label)] = row_widget
            # The RGB rows share the free height; the wheel above already
            # takes the extra room on the HSB page.
            box.addWidget(row_widget, 1 if mode == "RGB" else 0)

        hex_row = QHBoxLayout()
        hex_label = QLabel("#")
        hex_label.setObjectName("ibisMuted")
        field = QLineEdit()
        field.setObjectName("ibisField")
        field.setMaxLength(7)
        field.editingFinished.connect(
            lambda f=field: self._on_hex(f))
        hex_row.addWidget(hex_label)
        hex_row.addWidget(field, 1)
        box.addLayout(hex_row)
        if not hasattr(self, "hex_fields"):
            self.hex_fields = {}
        self.hex_fields[mode] = field
        return page

    def _set_tab(self, index):
        self.stack.setCurrentIndex(index)
        for position, btn in enumerate(self.tab_buttons):
            btn.setChecked(position == index)
        self.refresh()

    # -- application
    def _apply(self, color, remember=True):
        if not color.isValid():
            return
        kapi.set_fg_color(color)
        if remember:
            self._remember(color)
        self.refresh()

    def _remember(self, color):
        hex_value = color.name()
        recent = kapi.get_list("recentColors")
        recent = [hex_value] + [c for c in recent if c != hex_value]
        kapi.set_list("recentColors", recent[:12])
        self._fill_recent()

    def _fill_recent(self):
        while self.recent_row.count() > 1:
            item = self.recent_row.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        for hex_value in kapi.get_list("recentColors")[:10]:
            btn = QToolButton()
            btn.setFixedSize(QSize(24, 22))
            btn.setToolTip(hex_value)
            btn.setStyleSheet("QToolButton{background:%s;border:1px solid #7d8999;"
                              "border-radius:4px;}" % hex_value)
            btn.clicked.connect(lambda _=False, c=hex_value: self._apply(QColor(c)))
            self.recent_row.insertWidget(self.recent_row.count() - 1, btn)
        label = getattr(self, "recent_label", None)
        if label is not None:
            label.setVisible(bool(kapi.get_list("recentColors")))

    def _on_wheel(self, hue, sat, val, finished):
        color = QColor.fromHsvF(max(0.0, min(1.0, hue / 360.0)), sat, val)
        self._apply(color, remember=finished)

    def _on_components(self, mode):
        if self._syncing:
            return
        if mode == "RGB":
            color = QColor(self.mode_rows["RGB.R"].slider.value(),
                           self.mode_rows["RGB.G"].slider.value(),
                           self.mode_rows["RGB.B"].slider.value())
        else:
            color = QColor.fromHsv(self.mode_rows["HSB.H"].slider.value(),
                                   int(self.mode_rows["HSB.S"].slider.value() * 2.55),
                                   int(self.mode_rows["HSB.B"].slider.value() * 2.55))
        self._apply(color)

    def _on_hex(self, field):
        text = field.text().strip()
        if not text.startswith("#"):
            text = "#" + text
        color = QColor(text)
        if color.isValid():
            self._apply(color)

    def _on_opacity(self, value):
        color = kapi.fg_color()
        color.setAlpha(int(round(value * 2.55)))
        kapi.set_fg_color(color)

    # -- state
    def refresh(self):
        if not self.isVisible():
            return
        fg = kapi.fg_color()
        bg = kapi.bg_color()
        self.fg_box.setStyleSheet("background:%s;border:2px solid #e0e0e0;"
                                  "border-radius:3px;" % fg.name())
        self.bg_box.setStyleSheet("background:%s;border:2px solid #bfc3c7;"
                                  "border-radius:3px;" % bg.name())
        self._syncing = True
        try:
            if "RGB.R" in self.mode_rows:
                self.mode_rows["RGB.R"].set_value(fg.red())
                self.mode_rows["RGB.G"].set_value(fg.green())
                self.mode_rows["RGB.B"].set_value(fg.blue())
            if "HSB.H" in self.mode_rows:
                hue = max(0, min(359, fg.hue()))
                self.mode_rows["HSB.H"].set_value(hue)
                self.mode_rows["HSB.S"].set_value(fg.saturationF() * 100.0)
                self.mode_rows["HSB.B"].set_value(fg.valueF() * 100.0)
                self.wheel.set_hsv(float(hue), fg.saturationF(), fg.valueF())
            for field in getattr(self, "hex_fields", {}).values():
                if not field.hasFocus():
                    field.setText(fg.name().upper())
            if not self.opacity_row.slider.isSliderDown():
                self.opacity_row.set_value(fg.alphaF() * 100.0)
        finally:
            self._syncing = False
        self._fill_recent()
