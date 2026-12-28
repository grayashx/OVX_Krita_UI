"""The floating brush Size / Opacity card.

A permanent, draggable card with no title bar text. It opens above the bottom
strip as one horizontal row; drag it and it snaps to the nearest corner of the
workspace, stacking its two controls vertically and narrowing when it lands in
a left or right corner, and returning to a single row in a top or bottom
corner. Both controls drive the real brush through the same API the Brush
window footer uses, so the two surfaces can never disagree.
"""

try:
    from PyQt6.QtWidgets import QWidget, QBoxLayout
    from PyQt6.QtCore import Qt, QSize, QPoint
except ImportError:  # Krita 5
    from PyQt5.QtWidgets import QWidget, QBoxLayout
    from PyQt5.QtCore import Qt, QSize, QPoint

from . import kapi
from .brush import _RangeRow
from .floating import FloatingPanel

HORIZONTAL_SIZE = (520, 74)
VERTICAL_SIZE = (250, 96)


def _direction(name):
    holder = getattr(QBoxLayout, "Direction", QBoxLayout)
    return getattr(holder, name)


def _divider():
    line = QWidget()
    line.setStyleSheet("background:rgba(255,255,255,0.20);")
    return line


class QuickBar(FloatingPanel):
    panel_id = "quickbar"
    default_size = HORIZONTAL_SIZE
    min_size = (236, 74)
    resizable = False
    header_height = 20
    # The controls name themselves, so the card carries no header icon either.
    panel_icon = ""
    anchor_spec = ("center", "bottom")
    anchor_offset = (0, -4)
    snap_corners = True

    def __init__(self, host):
        # Permanent (no close button) and untitled: the two controls say what
        # they are, so the card needs no caption above them.
        super().__init__("", show_close=False)
        self._host = host
        self._syncing = False
        self._vertical = False

        self.row = QBoxLayout(_direction("LeftToRight"))
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(10)

        self.size_row = _RangeRow("Size", 1, 300, "px", fixed_width=58,
                                  label_width=34)
        self.opacity_row = _RangeRow("Opacity", 0, 100, "%", fixed_width=52,
                                     label_width=48)
        self.size_row.slider.valueChanged.connect(self._on_size)
        self.opacity_row.slider.valueChanged.connect(self._on_opacity)
        self.size_row.slider.valueChanged.connect(
            lambda v: self.size_row.show_value(v))
        self.opacity_row.slider.valueChanged.connect(
            lambda v: self.opacity_row.show_value(v))

        self.divider = _divider()
        self.row.addWidget(self.size_row, 1)
        self.row.addWidget(self.divider)
        self.row.addWidget(self.opacity_row, 1)
        self.body_layout.addLayout(self.row)
        self.body_layout.addStretch(0)

        self._apply_orientation(False)

    # -- orientation
    def _apply_orientation(self, vertical, resize=True):
        """One horizontal row, or two rows stacked when docked to a side."""
        self._vertical = bool(vertical)
        self.row.setDirection(_direction("TopToBottom" if vertical
                                         else "LeftToRight"))
        if vertical:
            self.divider.setFixedSize(QSize(24, 1))
            self.setMinimumSize(QSize(236, 90))
            self.setMaximumSize(QSize(16777215, 16777215))
            target = VERTICAL_SIZE
        else:
            self.setFixedHeight(HORIZONTAL_SIZE[1])
            self.setMinimumWidth(420)
            self.setMaximumWidth(16777215)
            target = HORIZONTAL_SIZE
        if resize:
            self.resize(*target)
            self.move(self._clamp(self.pos(), self.size()))

    # -- placement
    def end_drag(self):
        self._dragging = False
        self.snap_to_corner()

    def snap_to_corner(self):
        """Snap to the nearest corner and pick the row that fits that side."""
        area = self._area()
        centre = self.geometry().center()
        near_left = (centre.x() - area.left()) <= area.width() * 0.30
        near_right = (area.right() - centre.x()) <= area.width() * 0.30
        near_top = (centre.y() - area.top()) <= area.height() * 0.30

        self._apply_orientation(near_left or near_right, resize=True)

        width, height = self.width(), self.height()
        if near_left:
            x = area.left() + self.EDGE
        elif near_right:
            x = area.right() - width - self.EDGE + 1
        else:
            x = area.center().x() - width // 2
        if near_top:
            y = area.top() + self.TOP_MARGIN
        else:
            y = area.bottom() - height - self.BOTTOM_MARGIN + 1
        self.move(self._clamp(QPoint(x, y), self.size()))
        self.save_geometry()

    def show_panel(self, anchor=None):
        super().show_panel(anchor)
        # A stored card that is much taller than it is wide was docked to a
        # side, so reopen it in the vertical form.
        self._apply_orientation(self.height() > self.width() * 0.34)

    # -- state
    def refresh(self):
        if not self.isVisible() or self._syncing:
            return
        self._syncing = True
        try:
            if not self.size_row.slider.isSliderDown():
                self.size_row.set_value(kapi.brush_size())
            if not self.opacity_row.slider.isSliderDown():
                self.opacity_row.set_value(kapi.brush_opacity() * 100.0)
        finally:
            self._syncing = False

    def _on_size(self, value):
        kapi.set_brush_size(float(value))

    def _on_opacity(self, value):
        kapi.set_brush_opacity(value / 100.0)
