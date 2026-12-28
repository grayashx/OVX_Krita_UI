"""Floating panel base: frameless, draggable, resizable, remembered.

A panel is a Qt tool window parented to the Krita main window, so it stays
above the canvas and never appears in the taskbar. It is dragged by its header
only, so slider drags never move the window, and its geometry is stored per
panel id in kritarc, clamped to the visible screen when restored.
"""

try:
    from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                                 QToolButton, QSizeGrip, QApplication)
    from PyQt6.QtCore import Qt, QPoint, QSize, QRect
    from PyQt6.QtGui import QGuiApplication, QPainter, QPen, QColor
except ImportError:  # Krita 5
    from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                                 QToolButton, QSizeGrip, QApplication)
    from PyQt5.QtCore import Qt, QPoint, QSize, QRect
    from PyQt5.QtGui import QGuiApplication, QPainter, QPen, QColor

from . import icons, kapi
from .style import STYLE, PANEL, LINE

# Bumped whenever a panel's default size or place changes, so geometry saved
# by an older layout is dropped instead of reopening at the old, wrong size.
GEOMETRY_REVISION = 3


def main_qwindow():
    win = kapi.window()
    if win is None:
        return None
    try:
        return win.qwindow()
    except Exception:
        return None


def _flags():
    # No WindowStaysOnTopHint: a tool window parented to Krita already floats
    # above the canvas, and staying globally on top left the panels hovering
    # over the desktop after Krita was minimised or closed.
    window_flags = getattr(Qt, "WindowType", Qt)
    return (getattr(window_flags, "Tool") |
            getattr(window_flags, "FramelessWindowHint"))


class _Header(QWidget):
    """Drag handle. Only the header moves the panel."""

    def __init__(self, panel, height=30):
        super().__init__()
        self._panel = panel
        self._drag_from = None
        self.setFixedHeight(height)
        self.setCursor(getattr(Qt, "CursorShape", Qt).OpenHandCursor)

    def mousePressEvent(self, event):
        if event.button() == getattr(Qt, "MouseButton", Qt).LeftButton:
            self._drag_from = event.globalPosition().toPoint() \
                if hasattr(event, "globalPosition") else event.globalPos()
            self._panel.begin_drag()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_from is None:
            return
        point = event.globalPosition().toPoint() \
            if hasattr(event, "globalPosition") else event.globalPos()
        delta = point - self._drag_from
        self._drag_from = point
        self._panel.move(self._panel.pos() + delta)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag_from is not None:
            self._drag_from = None
            self._panel.end_drag()
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        self._panel.reset_position()
        super().mouseDoubleClickEvent(event)


class _TitleLabel(QLabel):
    def __init__(self, panel, text):
        super().__init__(text)
        self._panel = panel
        self.setObjectName("ibisTitle")
        self._drag_from = None

    def mousePressEvent(self, event):
        if event.button() == getattr(Qt, "MouseButton", Qt).LeftButton:
            self._drag_from = event.globalPosition().toPoint() \
                if hasattr(event, "globalPosition") else event.globalPos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_from is None:
            return
        point = event.globalPosition().toPoint() \
            if hasattr(event, "globalPosition") else event.globalPos()
        delta = point - self._drag_from
        self._drag_from = point
        self._panel.move(self._panel.pos() + delta)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_from = None
        super().mouseReleaseEvent(event)


class FloatingPanel(QWidget):
    """Base class for every ibis floating window."""

    panel_id = "panel"
    default_size = (420, 520)
    min_size = (260, 180)
    resizable = True
    header_height = 30
    # Where a fresh panel opens: (left|center|right, top|middle|bottom) plus
    # a pixel offset, so each panel starts in its own useful spot.
    anchor_spec = ("left", "top")
    anchor_offset = (0, 0)
    panel_icon = ""
    # Panels that opt in snap to the nearest corner when the drag ends.
    snap_corners = False
    TOP_MARGIN = 58      # clear of the 44 px top strip
    BOTTOM_MARGIN = 66   # clear of the 52 px bottom strip
    EDGE = 24

    def __init__(self, title, parent=None, show_close=True):
        super().__init__(parent if parent is not None else main_qwindow())
        self.panel_title = title
        self.setObjectName("ibisFloat")
        self.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_StyledBackground,
                          True)
        self.setWindowFlags(_flags())
        self.setAttribute(
            getattr(Qt, "WidgetAttribute", Qt).WA_TranslucentBackground, True)
        self.setStyleSheet(STYLE)
        self.setMinimumSize(QSize(*self.min_size))

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        header = _Header(self, self.header_height)
        header_row = QHBoxLayout(header)
        header_row.setContentsMargins(10, 2, 6, 0)
        header_row.setSpacing(6)
        if self.panel_icon:
            badge = QLabel()
            badge.setFixedSize(QSize(18, 18))
            badge.setAlignment(getattr(Qt, "AlignmentFlag", Qt).AlignCenter)
            badge.setPixmap(icons.pixmap(self.panel_icon, 17, "#e9eef5"))
            header_row.addWidget(badge)
        self.title_label = _TitleLabel(self, title)
        self.title_label.setVisible(bool(title))
        header_row.addWidget(self.title_label, 1)
        self.header_extra = QHBoxLayout()
        self.header_extra.setSpacing(4)
        header_row.addLayout(self.header_extra)
        if show_close:
            close = QToolButton()
            close.setObjectName("ibisIcon")
            close.setIcon(icons.icon("close", 18))
            close.setFixedSize(QSize(22, 22))
            close.setToolTip("Close")
            close.clicked.connect(self.close)
            header_row.addWidget(close)
        outer.addWidget(header)

        self.body = QWidget()
        self.body.setObjectName("ibisFloatBody")
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(8, 2, 8, 8)
        self.body_layout.setSpacing(6)
        outer.addWidget(self.body, 1)

        if self.resizable:
            grip_row = QHBoxLayout()
            grip_row.setContentsMargins(0, 0, 2, 2)
            grip_row.addStretch(1)
            grip = QSizeGrip(self)
            grip.setFixedSize(QSize(14, 14))
            grip_row.addWidget(grip)
            outer.addLayout(grip_row)

        self._dragging = False
        self._geometry_ready = False
        self.setWindowTitle(title)

    def paintEvent(self, event):
        """A rounded, translucent card like the reference panels."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QPen(QColor(255, 255, 255, 72), 1.0))
        painter.setBrush(QColor(PANEL))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -2, -2), 13, 13)

    # -- geometry persistence
    def begin_drag(self):
        self._dragging = True

    def end_drag(self):
        self._dragging = False
        if self.snap_corners:
            self.snap_to_corner()
        self.save_geometry()

    def _key(self, suffix):
        return "%s.%s" % (self.panel_id, suffix)

    def save_geometry(self):
        if not self.isVisible():
            return
        geo = self.geometry()
        kapi.set_value(self._key("geometry"),
                       "%d,%d,%d,%d,%d" % (geo.x(), geo.y(), geo.width(),
                                           geo.height(), GEOMETRY_REVISION))

    def _area(self):
        """The available geometry of the screen this panel belongs to."""
        parent = self.parentWidget()
        screen = QGuiApplication.primaryScreen()
        if parent is not None:
            screen = QGuiApplication.screenAt(parent.geometry().center()) or screen
        if screen is None:
            return QRect(0, 0, 1024, 768)
        return screen.availableGeometry()

    def _limits(self, area):
        min_w = max(self.minimumWidth(), 220)
        min_h = max(self.minimumHeight(), 140)
        max_w = max(min_w, area.width() - 2 * self.EDGE)
        max_h = max(min_h, area.height() - 2 * self.EDGE)
        return min_w, min_h, max_w, max_h

    def load_geometry(self):
        """Restore saved geometry, but only if it still makes sense.

        Stored sizes are clamped to the panel minimum and to the screen, and
        geometry written by an older layout revision is discarded so the
        panel opens at its current default instead of an old oversized size.
        """
        raw = kapi.get_value(self._key("geometry"), "")
        if not raw:
            return False
        try:
            parts = [int(v) for v in raw.split(",")]
        except Exception:
            return False
        # Older geometry has no revision field: drop it, use the new default.
        if len(parts) != 5 or parts[4] != GEOMETRY_REVISION:
            kapi.set_value(self._key("geometry"), "")
            return False
        x, y, w, h = parts[0], parts[1], parts[2], parts[3]
        screen = self._screen_at(QPoint(x, y))
        if screen is None:
            return False
        min_w, min_h, max_w, max_h = self._limits(screen.availableGeometry())
        width = max(min_w, min(w, max_w))
        height = max(min_h, min(h, max_h))
        self.resize(width, height)
        self.move(self._clamp(QPoint(x, y), self.size()))
        return True

    @staticmethod
    def _screen_at(point):
        screen = QGuiApplication.screenAt(point)
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        return screen

    def _clamp(self, point, size):
        screen = self._screen_at(point)
        if screen is None:
            return point
        area = screen.availableGeometry()
        width = min(size.width(), area.width())
        height = min(size.height(), area.height())
        x = max(area.x(), min(point.x(), area.right() - width + 1))
        y = max(area.y(), min(point.y(), area.bottom() - height + 1))
        return QPoint(x, y)

    def reset_position(self):
        kapi.set_value(self._key("geometry"), "")
        self.resize(*self.default_size)
        self.move(self._clamp(self.anchor_position(), self.size()))

    def anchor_position(self):
        """The panel's own starting spot, between the two strips."""
        area = self._area()
        width, height = self.default_size
        min_w, min_h, max_w, max_h = self._limits(area)
        width = max(min_w, min(width, max_w))
        height = max(min_h, min(height, max_h))
        horizontal, vertical = self.anchor_spec
        if horizontal == "right":
            x = area.right() - width - self.EDGE + 1
        elif horizontal == "center":
            x = area.center().x() - width // 2
        else:
            x = area.x() + self.EDGE
        if vertical == "bottom":
            y = area.bottom() - height - self.BOTTOM_MARGIN + 1
        elif vertical == "middle":
            y = area.center().y() - height // 2
        else:
            y = area.y() + self.TOP_MARGIN
        dx, dy = self.anchor_offset
        return QPoint(x + dx, y + dy)

    def _fit_screen(self):
        """Never let a panel be bigger than its screen or off its edge."""
        area = self._area()
        min_w, min_h, max_w, max_h = self._limits(area)
        width = max(min_w, min(self.width(), max_w))
        height = max(min_h, min(self.height(), max_h))
        if (width, height) != (self.width(), self.height()):
            self.resize(width, height)

    def show_panel(self, anchor=None):
        if not self._geometry_ready:
            self._geometry_ready = True
            if not self.load_geometry():
                self.resize(*self.default_size)
                self.move(self._clamp(anchor or self.anchor_position(),
                                      self.size()))
        self._fit_screen()
        self.move(self._clamp(self.pos(), self.size()))
        self.show()
        self.raise_()
        self.activateWindow()
        self.refresh()

    def closeEvent(self, event):
        self.save_geometry()
        super().closeEvent(event)

    def keyPressEvent(self, event):
        key = getattr(Qt, "Key", Qt)
        if event.key() == getattr(key, "Key_Escape"):
            self.close()
            return
        super().keyPressEvent(event)

    # -- content
    def refresh(self):
        """Update live values; subclasses override."""


class PanelHost:
    """Creates panels lazily, one instance per panel id, and toggles them."""

    def __init__(self):
        self._panels = {}
        self._factories = {}

    def register(self, panel_id, factory):
        self._factories[panel_id] = factory

    def get(self, panel_id):
        panel = self._panels.get(panel_id)
        if panel is None:
            factory = self._factories.get(panel_id)
            if factory is None:
                return None
            panel = factory()
            panel.panel_id = panel_id
            self._panels[panel_id] = panel
        return panel

    def toggle(self, panel_id, anchor=None):
        panel = self.get(panel_id)
        if panel is None:
            return None
        if panel.isVisible():
            panel.close()
            return panel
        panel.show_panel(anchor)
        return panel

    def close_all(self):
        for panel in self._panels.values():
            try:
                panel.close()
            except Exception:
                pass

    def hide_all(self):
        """Hide without closing, so each panel keeps its geometry."""
        for panel in self._panels.values():
            try:
                panel.hide()
            except Exception:
                pass

    def visible_panels(self):
        return [p for p in self._panels.values() if p.isVisible()]

    def refresh_all(self):
        for panel in self.visible_panels():
            try:
                panel.refresh()
            except Exception:
                pass
