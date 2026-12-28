"""QuickShape for Krita: a stroke drawn, held, and snapped to its shape.

While the pointer rests at the end of a stroke, the stroke is recognised with
ProCraft's rules. A preview of the shape is drawn over the canvas while it is
still held. On release the freehand stroke is undone and the same brush
repaints the shape's outline through Krita's scripted paint path.
"""

import math
import time

try:
    from PyQt6.QtCore import Qt, QObject, QPoint, QPointF, QRectF, QTimer, QEvent
    from PyQt6.QtGui import QPainter, QColor, QPen, QPainterPath
    from PyQt6.QtWidgets import QWidget, QApplication
    from krita import Krita, ManagedColor
except ImportError:  # Krita 5
    from PyQt5.QtCore import Qt, QObject, QPoint, QPointF, QRectF, QTimer, QEvent
    from PyQt5.QtGui import QPainter, QColor, QPen, QPainterPath
    from PyQt5.QtWidgets import QWidget, QApplication
    from krita import Krita, ManagedColor

from ..core import bridge, quickshape
from ..core.log import log
from ..core.surface import FloatingSurface

HOLD_MS = 450
MIN_POINTS = 5
MIN_LENGTH = 18.0

_LEFT = getattr(Qt, "MouseButton", Qt).LeftButton
_NO_BUTTON = getattr(Qt, "MouseButton", Qt).NoButton
_NO_PEN = getattr(getattr(Qt, "PenStyle", Qt), "NoPen")
_ANTIALIAS = getattr(getattr(QPainter, "RenderHint", QPainter), "Antialiasing")


def _foreground():
    view = bridge.view()
    if view is None:
        return QColor(0, 0, 0)
    try:
        return QColor(view.foregroundColor().colorForCanvas(view.canvas()))
    except Exception:
        return QColor(0, 0, 0)


def _zoom():
    view = bridge.view()
    if view is None:
        return 1.0
    try:
        return max(0.01, float(view.canvas().zoomLevel()))
    except Exception:
        return 1.0


def _as_transform(value):
    if isinstance(value, (list, tuple)):
        if len(value) == 1:
            value = value[0]
        elif len(value) in (6, 9):
            try:
                from PyQt6.QtGui import QTransform
            except ImportError:
                from PyQt5.QtGui import QTransform
            return QTransform(*value)
    return value


def _point(point):
    if isinstance(point, (tuple, list)) and len(point) >= 2:
        return QPointF(point[0], point[1])
    return point


def canvas_to_image(view, point):
    """Map a point in the canvas widget to document image pixels."""
    source = _point(point)
    try:
        canvas_t = _as_transform(view.flakeToCanvasTransform())
        image_t = _as_transform(view.flakeToImageTransform())
        flake = canvas_t.inverted()[0].map(source)
        mapped = image_t.map(flake)
        return QPointF(mapped.x(), mapped.y())
    except Exception:
        return QPointF(source)


def image_to_canvas(view, point):
    """Map a point in document image pixels to the canvas widget."""
    source = _point(point)
    try:
        canvas_t = _as_transform(view.flakeToCanvasTransform())
        image_t = _as_transform(view.flakeToImageTransform())
        flake = image_t.inverted()[0].map(source)
        mapped = canvas_t.map(flake)
        return QPointF(mapped.x(), mapped.y())
    except Exception:
        return QPointF(source)


class ShapeOverlay(QWidget):
    """A live brush-shaped preview drawn over the real Krita canvas."""

    def __init__(self, canvas, shape_filter):
        super().__init__(canvas)
        self.canvas = canvas
        self.owner = shape_filter
        attrs = getattr(Qt, "WidgetAttribute", Qt)
        self.setAttribute(getattr(attrs, "WA_TransparentForMouseEvents"), True)
        self.setAttribute(getattr(attrs, "WA_NoSystemBackground"), True)
        self.setAttribute(getattr(attrs, "WA_TranslucentBackground"), True)
        self.setFocusPolicy(getattr(Qt, "FocusPolicy", Qt).NoFocus)
        self._outline = []
        self.hide()

    def set_outline(self, outline):
        self._outline = list(outline)
        self.setGeometry(self.canvas.rect())
        self.update()

    def clear(self):
        self._outline = []
        self.hide()

    def paintEvent(self, event):
        if len(self._outline) < 2:
            return
        painter = QPainter(self)
        painter.setRenderHint(_ANTIALIAS, True)
        colour = _foreground()
        opacity = bridge.brush_value("paintingOpacity", 1.0)
        colour.setAlpha(max(20, min(255, int(round(255 * opacity)))))
        width = max(1.0, bridge.brush_value("brushSize", 20.0) * _zoom())
        pen = QPen(colour, width)
        pen.setCapStyle(getattr(Qt, "PenCapStyle", Qt).RoundCap)
        pen.setJoinStyle(getattr(Qt, "PenJoinStyle", Qt).RoundJoin)
        painter.setPen(pen)
        painter.setBrush(getattr(Qt, "BrushStyle", Qt).NoBrush)
        path = QPainterPath()
        first = self._outline[0]
        path.moveTo(first[0], first[1])
        for p in self._outline[1:]:
            path.lineTo(p[0], p[1])
        painter.drawPath(path)
        painter.end()


class ShapeFilter(QObject):
    """Watches the canvas for held strokes and snaps them on release."""

    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self._app = None
        self._canvas = None
        self._overlay = None
        self._press = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(HOLD_MS)
        self._timer.timeout.connect(self._held)
        self.last_shape_kind = None
        self.last_commit = None
        self.debug = []

    def install(self):
        try:
            from PyQt6.QtWidgets import QApplication
        except ImportError:
            from PyQt5.QtWidgets import QApplication
        self._app = QApplication.instance()
        if self._app is not None:
            self._app.installEventFilter(self)

    def remove(self):
        if self._app is not None:
            try:
                self._app.removeEventFilter(self)
            except Exception:
                pass
            self._app = None
        if self._overlay is not None:
            try:
                self._overlay.deleteLater()
            except Exception:
                pass
            self._overlay = None

    # -------------------------------------------------------------- helpers
    def _is_brush_tool(self):
        checker = getattr(self.controller, "lasso_active", None)
        if checker is not None:
            try:
                if checker():
                    return False
            except Exception:
                pass
        view = bridge.view()
        if view is None:
            return False
        try:
            if view.eraserMode():
                return False
        except Exception:
            pass
        action = bridge.action("KritaShape/KisToolBrush")
        if action is not None:
            try:
                if action.isChecked():
                    return True
            except Exception:
                pass
        # Krita's toolbox buttons hold the active tool id in their objectName.
        main = bridge.qwindow()
        if main is not None:
            try:
                from PyQt6.QtWidgets import QToolButton
            except ImportError:
                from PyQt5.QtWidgets import QToolButton
            found_checked = False
            for button in main.findChildren(QToolButton):
                try:
                    if not button.isChecked():
                        continue
                    name = button.objectName() or ""
                except Exception:
                    continue
                if "/" not in name:
                    continue
                if name == "KritaShape/KisToolBrush":
                    return True
                if name in ("KritaShape/KisToolEraser", "KritaShape/KisToolDyna"):
                    return False
                if name.startswith(("KritaShape/", "KisTool", "KritaTransform/",
                                    "KritaFill/", "KritaSelected/")):
                    found_checked = True
            if found_checked:
                return False
        return True

    def _widget_point(self, obj, event):
        if hasattr(event, "position"):
            pos = event.position()
            return QPointF(pos.x(), pos.y())
        return QPointF(event.pos())

    def _ensure_overlay(self):
        if self._canvas is None:
            return None
        if self._overlay is None or self._overlay.canvas is not self._canvas:
            if self._overlay is not None:
                try:
                    self._overlay.deleteLater()
                except Exception:
                    pass
            self._overlay = ShapeOverlay(self._canvas, self)
        return self._overlay

    # -------------------------------------------------------------- events
    def eventFilter(self, obj, event):
        try:
            kind = event.type()
        except Exception:
            return False
        types = _Types()
        if kind == types.key_press and self._press is not None:
            if event.key() == types.key_escape:
                self._cancel()
                return False
        if kind not in (types.mouse_press, types.mouse_move, types.mouse_release):
            return False
        canvas = FloatingSurface._canvas_widget()
        if canvas is None or obj is not canvas:
            return False
        if kind == types.mouse_press:
            if event.button() != _LEFT:
                return False
            if not self._is_brush_tool():
                return False
            point = self._widget_point(obj, event)
            if point is None:
                return False
            self._canvas = canvas
            self._press = {
                "points": [(point.x(), point.y())],
                "down": True,
                "snapped": None,
                "snap_point": None,
                "pivot": None,
                "shape": None,
            }
            self._ensure_overlay()
            if self._overlay is not None:
                self._overlay.clear()
            self._timer.start()
            return False
        press = self._press
        if press is None:
            return False
        if kind == types.mouse_move:
            if not press.get("down"):
                return False
            if not (event.buttons() & _LEFT):
                return False
            point = self._widget_point(obj, event)
            if point is None:
                return False
            x, y = point.x(), point.y()
            last = press["points"][-1]
            if math.hypot(x - last[0], y - last[1]) >= 1.0:
                press["points"].append((x, y))
            self._timer.start()
            if press["snapped"] is not None:
                shape = press["snapped"].moved_with(
                    press["pivot"], press["snap_point"], (x, y))
                press["shape"] = shape
                self._show_preview(shape)
            return False
        if kind == types.mouse_release:
            if event.button() != _LEFT:
                return False
            self._timer.stop()
            press["down"] = False
            shape = press.get("shape")
            if shape is not None:
                if self._overlay is not None:
                    self._overlay.clear()
                self._press = None
                context = None
                try:
                    current_view = bridge.view()
                    current_doc = (current_view.document()
                                   if current_view is not None else None)
                    if current_doc is not None:
                        context = {
                            "view": current_view,
                            "doc": current_doc,
                            "node": current_doc.activeNode(),
                        }
                except Exception:
                    context = None
                QTimer.singleShot(
                    90, lambda s=shape, c=context: self._commit(s, c))
            else:
                self._press = None
            return False
        return False

    def _held(self):
        press = self._press
        if press is None or not press.get("down") or press["snapped"] is not None:
            return
        points = press["points"]
        if len(points) < MIN_POINTS:
            return
        length = sum(math.hypot(points[i + 1][0] - points[i][0],
                               points[i + 1][1] - points[i][1])
                     for i in range(len(points) - 1))
        if length < MIN_LENGTH:
            return
        try:
            shape = quickshape.best_shape(points)
        except Exception:
            log("shape recognise failed:\n" + __import__("traceback").format_exc())
            shape = None
        if shape is None:
            return
        press["snapped"] = shape
        press["shape"] = shape
        press["snap_point"] = points[-1]
        press["pivot"] = shape.pivot()
        self.last_shape_kind = shape.kind
        self._show_preview(shape)

    def _show_preview(self, shape):
        overlay = self._ensure_overlay()
        if overlay is None:
            return
        try:
            outline = shape.outline()
            overlay.set_outline(outline)
            overlay.show()
            overlay.raise_()
        except Exception:
            log("shape preview failed:\n" + __import__("traceback").format_exc())

    def _cancel(self):
        self._timer.stop()
        self._press = None
        if self._overlay is not None:
            self._overlay.clear()

    def _commit(self, shape, context=None):
        doc = None
        undo_done = False
        try:
            if context is not None:
                view = context.get("view")
                doc = context.get("doc")
                node = context.get("node")
            else:
                view = bridge.view()
                doc = view.document() if view is not None else None
                node = doc.activeNode() if doc is not None else None
            if view is None or doc is None or node is None:
                self.last_commit = (False, False, shape.kind)
                return
            # The 90 ms delay must not commit into a different document or
            # layer the artist switched to in the meantime.
            try:
                current_view = bridge.view()
                if current_view is None or current_view.document() != doc:
                    self.last_commit = (False, False, shape.kind)
                    return
                if doc.activeNode() != node:
                    self.last_commit = (False, False, shape.kind)
                    return
            except Exception:
                pass
            try:
                if node.paintAbility() != "PAINT":
                    self.last_commit = (False, False, shape.kind)
                    return
            except Exception:
                pass
            outline = [canvas_to_image(view, p) for p in shape.outline()]
            if len(outline) < 2:
                self.last_commit = (False, False, shape.kind)
                return
            path = QPainterPath()
            path.moveTo(outline[0])
            for point in outline[1:]:
                path.lineTo(point)
            undo_done = bridge.trigger("edit_undo")
            doc.waitForDone()
            if not undo_done:
                log("shape commit: undo was not available; freehand stroke kept")
                self.last_commit = (False, False, shape.kind)
                return
            node.paintPath(path, "ForegroundColor", "None")
            doc.waitForDone()
            self.last_commit = (True, undo_done, shape.kind)
        except Exception:
            if doc is not None and undo_done:
                # Put the freehand stroke back instead of losing it.
                try:
                    bridge.trigger("edit_redo")
                    doc.waitForDone()
                except Exception:
                    pass
            self.last_commit = (False, False, shape.kind)
            log("shape commit failed:\n" + __import__("traceback").format_exc())


class _Types:
    def __init__(self):
        try:
            from PyQt6.QtCore import QEvent
            kinds = QEvent.Type
            keys = Qt.Key
        except ImportError:
            from PyQt5.QtCore import QEvent
            kinds = QEvent
            keys = Qt
        self.key_press = kinds.KeyPress
        self.mouse_press = kinds.MouseButtonPress
        self.mouse_move = kinds.MouseMove
        self.mouse_release = kinds.MouseButtonRelease
        self.key_escape = keys.Key_Escape
