"""Frameless floating surface with independent edge snapping.

Each surface owns its own position and orientation. Snapping uses the screen
edge nearest to the dragged position; a hysteresis band keeps the surface from
flickering between states while the pointer rests near a boundary. Two snapped
bars never share the same pixels: the one that arrives second keeps its place
and slides along that edge until it clears the first.
"""

try:
    from PyQt6.QtCore import Qt, QPoint, QRect, QSize, QTimer
    from PyQt6.QtGui import QCursor, QGuiApplication, QPainter, QColor, QPen
    from PyQt6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QBoxLayout
except ImportError:  # Krita 5
    from PyQt5.QtCore import Qt, QPoint, QRect, QSize, QTimer
    from PyQt5.QtGui import QCursor, QGuiApplication, QPainter, QColor, QPen
    from PyQt5.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QBoxLayout

from . import bridge, appearance
from ..style import PANEL, BORDER, RADIUS

SNAP_DISTANCE = 46     # how close before a snap is offered
RELEASE_HYSTERESIS = 22  # how far past the edge before it unsnaps
EDGE_MARGIN = 10
PEER_GAP = 8           # space kept between two bars on the same edge
_CANVAS_CACHE = []     # [(main window, canvas widget)]; avoids rescanning on drag/snap


def arrow_cursor():
    return QCursor(getattr(getattr(Qt, "CursorShape", Qt), "ArrowCursor"))


def push_cursor(widget, cursor=None):
    """Define a cursor for a widget and its native window."""
    cursor = cursor or arrow_cursor()
    try:
        widget.setCursor(cursor)
    except Exception:
        pass
    try:
        handle = widget.windowHandle()
        if handle is not None:
            handle.setCursor(cursor)
    except Exception:
        pass
    return cursor


def is_blank_cursor(cursor):
    """True for the invisible cursor Krita puts over its canvas."""
    if cursor is None:
        return False
    shape = getattr(Qt, "CursorShape", Qt)
    blank = getattr(shape, "BlankCursor")
    bitmap = getattr(shape, "BitmapCursor", None)
    try:
        value = cursor.shape()
    except Exception:
        return False
    return value == blank or (bitmap is not None and value == bitmap)


def _flags():
    types = getattr(Qt, "WindowType", Qt)
    return getattr(types, "Tool") | getattr(types, "FramelessWindowHint")


class FloatingSurface(QWidget):
    """Common shell: rounded card, drag by any empty area, snap on release."""

    kind = "surface"
    horizontal = True
    chrome = True           # False paints no card: controls float on canvas
    movable = True          # panels that must stay put set this to False
    collides = True         # bars avoid each other; boards can set this False
    icon_tint = False       # True on surfaces whose buttons offer an icon colour
    upright = False         # True for a bar that stays standing (left/right only)

    def __init__(self, parent, horizontal=True):
        super().__init__(parent)
        self.horizontal = horizontal
        self.edge = ""            # "top" | "bottom" | "left" | "right" | ""
        self._drag_origin = None
        self._start_pos = None
        self._bar_color = None
        self._wm_bypass = False
        self.setObjectName("csSurface")
        self._arrow = arrow_cursor()
        self.setWindowFlags(_flags())
        self.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_StyledBackground, True)
        self.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_TranslucentBackground, True)
        self.setMouseTracking(True)

        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(0, 0, 0, 0)
        self.outer.setSpacing(0)
        self.body = QWidget()
        self.body.setObjectName("csBody")
        self.body_layout = QHBoxLayout(self.body)
        self.body_layout.setContentsMargins(6, 4, 6, 4)
        self.body_layout.setSpacing(4)
        self.outer.addWidget(self.body)
        # Krita paints its own cursor over the canvas and defines none for the
        # window, so a floating window parented to it can end up with no
        # pointer outside the canvas and the dockers. An explicit cursor on
        # the surface gives the window one that every child inherits.
        self.define_cursor()

    def define_cursor(self):
        """Give this window, and its children, an explicit arrow cursor."""
        push_cursor(self, self._arrow)
        for widget in self.findChildren(QWidget):
            try:
                if is_blank_cursor(widget.cursor()):
                    widget.setCursor(self._arrow)
            except Exception:
                pass

    def showEvent(self, event):
        super().showEvent(event)
        self.define_cursor()
        QTimer.singleShot(0, self.define_cursor)
        QTimer.singleShot(120, self.define_cursor)

    # ------------------------------------------------------------ appearance
    def bar_color(self):
        if self._bar_color is None:
            self._bar_color = appearance.read_color(self.kind)
        return self._bar_color

    def set_bar_color(self, color):
        """Set this bar's card colour, including its alpha."""
        self._bar_color = QColor(color)
        appearance.write_color(self.kind, self._bar_color)
        self.update()

    def set_bar_transparent(self, on=True):
        """Make the card fully transparent, or bring the saved colour back."""
        if on:
            appearance.make_transparent(self.kind)
        else:
            appearance.restore_from_transparent(self.kind)
        self.reload_appearance()

    def reload_appearance(self):
        self._bar_color = None
        self.update()
        for child in self.findChildren(QWidget):
            try:
                child.update()
            except Exception:
                pass

    def contextMenuEvent(self, event):
        point = (event.globalPos() if hasattr(event, "globalPos")
                 else QCursor.pos())
        if getattr(self, "edit", None) is not None:
            from . import bar_settings
            menu = bar_settings.build_settings_menu(self)
        else:
            menu = appearance.build_menu(self, self.kind,
                                         self.reload_appearance,
                                         with_icons=self.icon_tint)
        menu.exec(point)
        event.accept()

    def paintEvent(self, event):
        if not self.chrome:
            return
        painter = QPainter(self)
        radius = RADIUS if self.horizontal else max(RADIUS, 12)
        appearance.paint_bar(painter, self.rect().adjusted(1, 1, -2, -2),
                             self.kind, radius)

    # -------------------------------------------------------------- dragging
    def mousePressEvent(self, event):
        if (self.movable
                and event.button() == getattr(Qt, "MouseButton", Qt).LeftButton):
            self._drag_origin = self._global(event)
            self._start_pos = self.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_origin is None:
            return
        point = self._global(event)
        # Plain free drag: moving a bar must stay as cheap as it was before.
        # Collision pushing runs once on release (and on placement), not on
        # every pointer move.
        self.move(self._start_pos + (point - self._drag_origin))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag_origin is not None:
            self._drag_origin = None
            self._settle()
        super().mouseReleaseEvent(event)

    def moveEvent(self, event):
        super().moveEvent(event)
        try:
            self.on_moved()
        except Exception:
            pass

    def on_moved(self):
        """Hook for surfaces that keep attached panels in step."""

    @staticmethod
    def _global(event):
        return (event.globalPosition().toPoint()
                if hasattr(event, "globalPosition") else event.globalPos())

    # --------------------------------------------------------------- snapping
    def screen_area(self):
        screen = QGuiApplication.screenAt(self.frameGeometry().center())
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        return screen.availableGeometry() if screen else QRect(0, 0, 1280, 800)

    @staticmethod
    def _canvas_widget(main=None):
        """The real Qt canvas widget inside the active Krita view.

        ``View.canvas()`` is a PyKrita wrapper, not a QWidget, so it has no
        geometry to map. The widget is the largest visible KisOpenGLCanvas
        (or KisCanvas2) child of the main window. ``main`` selects the window
        (a bar's own window); None means the active window.
        """
        if main is None:
            main = bridge.qwindow()
        if main is None:
            return None
        for cached_main, cached_canvas in list(_CANVAS_CACHE):
            if cached_main is main:
                try:
                    if cached_canvas is not None and cached_canvas.isVisible():
                        return cached_canvas
                except Exception:
                    pass
                break
        best = None
        try:
            widgets = main.findChildren(QWidget)
        except Exception:
            return None
        for widget in widgets:
            try:
                klass = widget.metaObject().className() or ""
                if not widget.isVisible():
                    continue
                if not (klass.startswith("KisOpenGLCanvas")
                        or klass == "KisCanvas2"):
                    continue
                pixels = widget.width() * widget.height()
                if pixels > 0 and (best is None or pixels > best[0]):
                    best = (pixels, widget)
            except Exception:
                continue
        if best is None:
            return None
        updated = [(m, c) for m, c in _CANVAS_CACHE if m is not main]
        updated.append((main, best[1]))
        _CANVAS_CACHE[:] = updated[-8:]
        return best[1]

    def workspace_area(self):
        """The area Krita draws the canvas in: the workspace around the image.

        Snapping is limited to this area. The screen edge is not a usable
        boundary: Krita's menu bar, toolbars and dockers sit there, and a bar
        snapped to the screen edge landed on top of them instead of beside
        the canvas. The canvas is clipped to the screen's full geometry, not
        its available geometry: canvas-only (Tab) mode is fullscreen and
        covers the panel margin, so available geometry would cut the top of
        the workspace away and leave an extra gap above top-snapped bars.
        """
        area = self.screen_area()
        try:
            canvas = self._canvas_widget(self.parentWidget())
            if canvas is not None:
                box = QRect(canvas.mapToGlobal(QPoint(0, 0)), canvas.size())
                screen = canvas.screen()
                bounds = screen.geometry() if screen is not None else area
                shared = box.intersected(bounds)
                if shared.width() >= 120 and shared.height() >= 120:
                    return shared
        except Exception:
            pass
        return area

    def _allowed_edges(self):
        """The edges this bar may settle on: an upright bar only left or right."""
        if self.upright:
            return ("left", "right")
        return ("left", "right", "top", "bottom")

    def _settle(self):
        """On release: snap within 46, or 22 on the edge it already had."""
        area = self.workspace_area()
        geo = self.geometry()
        distances = {
            "left": geo.left() - area.left(),
            "right": area.right() - geo.right(),
            "top": geo.top() - area.top(),
            "bottom": area.bottom() - geo.bottom(),
        }
        allowed = self._allowed_edges()
        current = self.edge if self.edge in allowed else ""
        nearest = min(allowed, key=distances.get)
        threshold = SNAP_DISTANCE
        if current:
            threshold = (SNAP_DISTANCE if nearest != current
                         else RELEASE_HYSTERESIS)
        if distances[nearest] <= threshold:
            self.edge = nearest
        elif current and distances[current] > RELEASE_HYSTERESIS:
            self.edge = ""
        else:
            self.edge = current
        if self.upright:
            self.edge = self.edge if self.edge in allowed else ""
        self.apply_edge(area)
        self.save_state()

    def _sync_window_bounds(self, area):
        """Allow the surface into screen space the WM reserves for panels.

        In canvas-only (Tab) fullscreen the canvas covers the panel margin,
        so the workspace reaches above the screen's available geometry. A
        managed tool window is clamped to available geometry and could not
        sit at the canvas top (it stopped at y=20 instead of y=10). Bypass
        the window manager only while the workspace extends outside the
        available area, and restore normal management when it does not.
        """
        try:
            avail = self.screen_area()
            needed = (area.left() < avail.left() or area.top() < avail.top()
                      or area.right() > avail.right()
                      or area.bottom() > avail.bottom())
            if needed == self._wm_bypass:
                return
            was_visible = self.isVisible()
            self._wm_bypass = needed
            types = getattr(Qt, "WindowType", Qt)
            flag = getattr(types, "BypassWindowManagerHint")
            self.setWindowFlag(flag, needed)
            if was_visible:
                self.show()
                self.raise_()
        except Exception:
            pass

    def apply_edge(self, area=None):
        area = area or self.workspace_area()
        if self.upright and self.edge in ("top", "bottom"):
            self.edge = ""
        self._sync_window_bounds(area)
        horizontal = self.edge in ("top", "bottom")
        if self.edge in ("left", "right") or self.upright:
            horizontal = False
        if horizontal != self.horizontal:
            self.set_orientation(horizontal)
        # Recompute from the layout: after an orientation change the cached
        # size hint can still describe the previous axis.
        if self.layout() is not None:
            self.layout().invalidate()
            self.layout().activate()
        self.adjustSize()
        if self.size() != self.sizeHint():
            self.resize(self.sizeHint())
        size = self.size()
        # Snapped bars sit against their edge; a free bar keeps 10 points of
        # room inside the workspace.
        margin = 0 if self.edge else EDGE_MARGIN
        if self.edge == "left":
            self.move(area.left(), self.y())
        elif self.edge == "right":
            self.move(area.right() - size.width() + 1, self.y())
        if self.edge == "top":
            self.move(self.x(), area.top())
        elif self.edge == "bottom":
            self.move(self.x(), area.bottom() - size.height() + 1)
        point = self._clamped(self.pos(), self.size(), area, margin)
        point = self._avoid_peers(point, area)
        self.move(point)

    def keep_clear(self, area=None):
        """Push this bar out of every other bar's space."""
        if not self.collides or not self.isVisible():
            return self.pos()
        area = area or self.workspace_area()
        point = self._avoid_peers(self.pos(), area)
        if point != self.pos():
            self.move(point)
        return point

    def _avoid_peers(self, point, area):
        """Move this bar off every other bar, on any edge or free position.

        Steps to the nearest free side with 8 points of clearance on all four
        sides, preferring least overlap then the smallest move.
        """
        if not self.collides:
            return point
        size = self.size()
        peers = [peer.frameGeometry() for peer in self._peers()]
        if not peers:
            return point

        def conflicts(rect):
            grown = PEER_GAP
            for other in peers:
                keep_out = other.adjusted(-grown, -grown, grown, grown)
                if rect.intersects(keep_out):
                    return True
            return False

        margin = 0 if self.edge else EDGE_MARGIN
        if not conflicts(QRect(point, size)):
            return point
        point = self._clamped(point, size, area, margin)

        def clamp_candidate(x, y):
            return self._clamped(QPoint(int(round(x)), int(round(y))), size,
                                 area, margin)

        start = QPoint(point)
        candidates = [QRect(start, size)]
        for other in peers:
            candidates.append(QRect(clamp_candidate(
                other.left() - PEER_GAP - size.width(), start.y()), size))
            candidates.append(QRect(clamp_candidate(
                other.right() + PEER_GAP + 1, start.y()), size))
            candidates.append(QRect(clamp_candidate(
                start.x(), other.top() - PEER_GAP - size.height()), size))
            candidates.append(QRect(clamp_candidate(
                start.x(), other.bottom() + PEER_GAP + 1), size))
        candidates.append(QRect(clamp_candidate(start.x(), start.y()), size))

        def overlap_area(rect):
            total = 0
            for other in peers:
                shared = rect.intersected(other)
                if shared.isValid():
                    total += shared.width() * shared.height()
            return total

        def move_of(rect):
            return ((rect.x() - start.x()) ** 2
                    + (rect.y() - start.y()) ** 2)

        clear = [rect for rect in candidates if not conflicts(rect)]
        if clear:
            best = min(clear, key=move_of)
        else:
            best = min(candidates, key=lambda r: (overlap_area(r), move_of(r)))
        return best.topLeft()

    def _peers(self):
        """Other visible, movable bars that share the same parent window."""
        parent = self.parentWidget()
        if parent is None:
            return []
        return [widget for widget in parent.children()
                if isinstance(widget, FloatingSurface) and widget is not self
                and widget.isVisible() and getattr(widget, "movable", False)
                and getattr(widget, "collides", True)]

    @staticmethod
    def _clamped(point, size, area, margin=0):
        lo_x = area.left() + margin
        hi_x = max(lo_x, area.right() - size.width() + 1 - margin)
        lo_y = area.top() + margin
        hi_y = max(lo_y, area.bottom() - size.height() + 1 - margin)
        return QPoint(max(lo_x, min(point.x(), hi_x)),
                      max(lo_y, min(point.y(), hi_y)))

    def set_orientation(self, horizontal):
        self.horizontal = horizontal
        direction = (QBoxLayout.Direction.LeftToRight if horizontal
                     else QBoxLayout.Direction.TopToBottom)
        self.body_layout.setDirection(direction)
        # A box layout keeps its old size hint after a direction change, so the
        # surface would stay tall/skinny after snapping to a horizontal edge.
        self.body_layout.invalidate()
        self.body_layout.activate()
        try:
            from . import bar_settings
            bar_settings.sync_history_direction(self)
        except Exception:
            pass
        self.updateGeometry()
        self.update()

    # ------------------------------------------------------------ persistence
    def save_state(self):
        if not self.isVisible():
            return
        geo = self.geometry()
        bridge.write_setting(
            "%s.geometry" % self.kind,
            "%d,%d,%d,%d,%s" % (geo.x(), geo.y(), geo.width(), geo.height(),
                                self.edge or "-"))
        bridge.write_setting("%s.horizontal" % self.kind, "1" if self.horizontal else "0")

    def stale_geometry(self, edge, width, height):
        """True when saved geometry belongs to an earlier layout."""
        if self.upright:
            return edge in ("top", "bottom") or width > height
        return False

    def forget_geometry(self):
        """Drop saved geometry and orientation (stale geometry)."""
        bridge.write_setting("%s.geometry" % self.kind, "")
        bridge.write_setting("%s.horizontal" % self.kind, "")

    def restore_state(self, fallback):
        raw = bridge.read_setting("%s.geometry" % self.kind, "")
        self.horizontal = bridge.read_setting(
            "%s.horizontal" % self.kind, "1") == "1"
        restored = False
        if raw:
            try:
                x, y, w, h, edge = raw.split(",")
                edge = "" if edge == "-" else edge
                if self.stale_geometry(edge, int(w), int(h)):
                    self.forget_geometry()
                    self.edge = ""
                    self.horizontal = not self.upright
                else:
                    self.edge = edge
                    self.resize(max(1, int(w)), max(1, int(h)))
                    self.move(self._clamped(QPoint(int(x), int(y)),
                                            self.size(),
                                            self.workspace_area(),
                                            EDGE_MARGIN))
                    restored = True
            except Exception:
                self.edge = ""
        if not restored and not raw:
            self.edge = ""
            self.move(fallback)
        elif not restored and raw:
            self.move(fallback)
        if self.upright:
            self.horizontal = False
        self.set_orientation(self.horizontal)
        self.apply_edge()

    def present(self):
        self.restore_state(self.default_position())
        self.show()
        self.raise_()
        self.keep_clear()
        # Persist only once the subclass has chosen its edge and orientation.
        QTimer.singleShot(0, self._persist)

    def _persist(self):
        try:
            self.save_state()
        except Exception:
            pass

    def default_position(self):
        return QPoint(40, 40)

    def closeEvent(self, event):
        self.save_state()
        super().closeEvent(event)
