"""Lasso Fill and Lasso Erase: a freehand lasso tool that fills or erases.

The Lasso Fill and Lasso Erase rows in the Lasso button switch this tool on.
No brush preset is loaded or changed. A stroke closes on release and fills its
inside with the foreground colour, or clears it to full transparency in erase
mode. Both go through Krita's own selection fill and clear actions, so undo
and layer rules work as usual.
"""

import traceback

try:
    from PyQt6.QtCore import Qt, QObject, QPointF, QRect, QTimer, QEvent
    from PyQt6.QtGui import (QPainter, QColor, QPen, QPainterPath, QImage,
                             QPolygonF)
    from PyQt6.QtWidgets import QWidget, QApplication
    from krita import Selection
except ImportError:  # Krita 5
    from PyQt5.QtCore import Qt, QObject, QPointF, QRect, QTimer, QEvent
    from PyQt5.QtGui import (QPainter, QColor, QPen, QPainterPath, QImage,
                             QPolygonF)
    from PyQt5.QtWidgets import QWidget, QApplication
    from krita import Selection

from ..core import bridge
from ..core.log import log
from ..core.surface import FloatingSurface
from .shape import canvas_to_image, image_to_canvas, _foreground

_LEFT = getattr(Qt, "MouseButton", Qt).LeftButton
_NO_PEN = getattr(getattr(Qt, "PenStyle", Qt), "NoPen")
_NO_BRUSH = getattr(getattr(Qt, "BrushStyle", Qt), "NoBrush")
_ANTIALIAS = getattr(getattr(QPainter, "RenderHint", QPainter), "Antialiasing")
_FORMAT_ARGB = getattr(
    QImage, "Format_ARGB32_Premultiplied",
    getattr(getattr(QImage, "Format", QImage), "Format_ARGB32_Premultiplied"))
_FORMAT_GRAY = getattr(
    QImage, "Format_Grayscale8",
    getattr(getattr(QImage, "Format", QImage), "Format_Grayscale8"))
_WINDING = getattr(Qt, "WindingFill",
                   getattr(getattr(Qt, "FillRule", Qt), "WindingFill"))


def _image_bytes(image):
    """Copy the pixels of a QImage to bytes (PyQt5 and PyQt6 safe)."""
    ptr = image.constBits()
    size = image.bytesPerLine() * image.height()
    if hasattr(ptr, "asstring"):
        try:
            return ptr.asstring(size)
        except Exception:
            pass
    try:
        ptr.setsize(size)
        return bytes(ptr)
    except Exception:
        pass
    raw = bytes(ptr)
    return raw[:size]


def mask_from_path(path, box):
    """Render a path as an 8-bit selection mask inside `box` (x, y, w, h)."""
    x, y, width, height = box
    image = QImage(width, height, _FORMAT_ARGB)
    image.fill(0)
    painter = QPainter(image)
    painter.setRenderHint(_ANTIALIAS, True)
    painter.translate(-x, -y)
    painter.setPen(_NO_PEN)
    painter.setBrush(QColor(255, 255, 255, 255))
    closed = QPainterPath(path)
    closed.setFillRule(_WINDING)
    closed.closeSubpath()
    painter.drawPath(closed)
    painter.end()
    gray = image.convertToFormat(_FORMAT_GRAY)
    raw = _image_bytes(gray)
    stride = gray.bytesPerLine()
    if stride == width:
        return bytes(raw)
    rows = []
    for row in range(height):
        start = row * stride
        rows.append(raw[start:start + width])
    return b"".join(rows)


class _LassoOverlay(QWidget):
    """A live preview of the lasso shape drawn over the real Krita canvas."""

    def __init__(self, canvas, filter_):
        super().__init__(canvas)
        self.canvas = canvas
        self.filter = filter_
        attrs = getattr(Qt, "WidgetAttribute", Qt)
        self.setAttribute(getattr(attrs, "WA_TransparentForMouseEvents"), True)
        self.setAttribute(getattr(attrs, "WA_NoSystemBackground"), True)
        self.setAttribute(getattr(attrs, "WA_TranslucentBackground"), True)
        self.setFocusPolicy(getattr(Qt, "FocusPolicy", Qt).NoFocus)
        self._points = []
        self._mode = "fill"
        self.hide()

    def set_points(self, points, mode):
        self._points = list(points)
        self._mode = mode
        self.setGeometry(self.canvas.rect())
        self.update()

    def clear(self):
        self._points = []
        self.hide()

    def paintEvent(self, event):
        if len(self._points) < 2:
            return
        painter = QPainter(self)
        painter.setRenderHint(_ANTIALIAS, True)
        path = QPainterPath()
        first = self._points[0]
        path.moveTo(QPointF(first[0], first[1]))
        for point in self._points[1:]:
            path.lineTo(QPointF(point[0], point[1]))
        path.closeSubpath()
        if self._mode == "erase":
            fill = QColor(255, 255, 255, 110)
            outline = QColor(0, 0, 0, 160)
        else:
            colour = _foreground()
            fill = QColor(colour)
            fill.setAlpha(110)
            outline = QColor(colour)
            outline.setAlpha(220)
        painter.setPen(QPen(outline, 1.0))
        painter.setBrush(fill)
        painter.drawPath(path)
        painter.end()


class LassoFilter(QObject):
    """Turns freehand canvas strokes into solid lasso fill or erase."""

    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self._app = None
        self._canvas = None
        self._overlay = None
        self._stroke = None
        self.last_fill = None

    def install(self):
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
        self._cancel()
        if self._overlay is not None:
            try:
                self._overlay.deleteLater()
            except Exception:
                pass
            self._overlay = None

    def active_mode(self, canvas=None):
        """Return 'fill', 'erase' or None for the active window."""
        sessions = getattr(self.controller, "_sessions", {}) or {}
        window = None
        if canvas is not None:
            try:
                window = canvas.window()
            except Exception:
                window = None
        fallback = None
        for session in list(sessions.values()):
            controls = session.get("controls")
            if controls is None:
                continue
            try:
                mode = controls._lasso_state()
            except Exception:
                mode = None
            if not mode:
                continue
            if window is not None and session.get("window") is window:
                return mode
            if fallback is None:
                fallback = mode
        return fallback

    def _ensure_overlay(self, canvas):
        if canvas is None:
            return None
        if self._overlay is None or self._overlay.canvas is not canvas:
            if self._overlay is not None:
                try:
                    self._overlay.deleteLater()
                except Exception:
                    pass
            self._overlay = _LassoOverlay(canvas, self)
        return self._overlay

    @staticmethod
    def _widget_point(event):
        if hasattr(event, "position"):
            pos = event.position()
            return QPointF(pos.x(), pos.y())
        pos = event.pos()
        return QPointF(pos.x(), pos.y())

    def _cancel(self):
        self._stroke = None
        if self._overlay is not None:
            self._overlay.clear()

    def eventFilter(self, obj, event):
        try:
            kind = event.type()
        except Exception:
            return False
        types = _Types()
        if kind == types.key_press and self._stroke is not None:
            if event.key() == types.key_escape:
                self._cancel()
                return True
        if kind not in (types.mouse_press, types.mouse_move, types.mouse_release):
            return False
        canvas = FloatingSurface._canvas_widget()
        if canvas is None or obj is not canvas:
            return False
        mode = self.active_mode(canvas)
        if kind == types.mouse_press:
            if event.button() != _LEFT or mode is None:
                return False
            point = self._widget_point(event)
            self._canvas = canvas
            self._stroke = {
                "points": [(point.x(), point.y())],
                "mode": mode,
            }
            overlay = self._ensure_overlay(canvas)
            if overlay is not None:
                overlay.set_points(self._stroke["points"], mode)
                overlay.show()
                overlay.raise_()
            return True
        stroke = self._stroke
        if stroke is None:
            return False
        if kind == types.mouse_move:
            if not (event.buttons() & _LEFT):
                return False
            point = self._widget_point(event)
            x, y = point.x(), point.y()
            last = stroke["points"][-1]
            if ((x - last[0]) ** 2 + (y - last[1]) ** 2) >= 1.0:
                stroke["points"].append((x, y))
                overlay = self._ensure_overlay(self._canvas)
                if overlay is not None:
                    overlay.set_points(stroke["points"], stroke["mode"])
            return True
        if kind == types.mouse_release:
            if event.button() != _LEFT:
                return False
            points = stroke["points"]
            stroke_mode = stroke["mode"]
            self._stroke = None
            overlay = self._ensure_overlay(self._canvas)
            if overlay is not None:
                overlay.clear()
            if len(points) < 3:
                return True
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
                0, lambda p=points, m=stroke_mode, c=context:
                self._commit(p, m, c))
            return True
        return False

    def _commit(self, points, mode, context=None):
        doc = None
        undo_done = False
        selection = None
        existing = None
        action = None
        was_enabled = None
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
                self.last_fill = (False, mode)
                return
            try:
                current_view = bridge.view()
                if current_view is None or current_view.document() != doc:
                    self.last_fill = (False, mode)
                    return
                if doc.activeNode() != node:
                    self.last_fill = (False, mode)
                    return
            except Exception:
                pass
            try:
                if node.paintAbility() != "PAINT" or node.locked():
                    self.last_fill = (False, mode)
                    return
            except Exception:
                pass
            image_points = [canvas_to_image(view, QPointF(x, y))
                            for x, y in points]
            path = QPainterPath()
            path.moveTo(image_points[0])
            for point in image_points[1:]:
                path.lineTo(point)
            path.closeSubpath()
            bounds = path.boundingRect()
            width, height = int(doc.width()), int(doc.height())
            bx = max(0, int(bounds.left()) - 1)
            by = max(0, int(bounds.top()) - 1)
            right = min(width, int(bounds.right()) + 2)
            bottom = min(height, int(bounds.bottom()) + 2)
            bw, bh = right - bx, bottom - by
            if bw <= 0 or bh <= 0:
                self.last_fill = (False, mode)
                return
            mask = mask_from_path(path, (bx, by, bw, bh))
            if not mask:
                self.last_fill = (False, mode)
                return
            selection = doc.selection()
            had_selection = selection is not None
            if had_selection:
                try:
                    existing = selection.duplicate()
                except Exception:
                    existing = None
                if existing is None:
                    self.last_fill = (False, mode)
                    return
            if selection is None:
                selection = Selection()
                doc.setSelection(selection)
                doc.waitForDone()
            if selection is None:
                self.last_fill = (False, mode)
                return
            action_id = ("clear" if mode == "erase"
                         else "fill_selection_foreground_color")
            action = bridge.action(action_id)
            if action is not None:
                try:
                    was_enabled = action.isEnabled()
                except Exception:
                    was_enabled = None
            selection.setPixelData(mask, bx, by, bw, bh)
            doc.waitForDone()
            if existing is not None:
                selection.intersect(existing)
                doc.waitForDone()
            if action is not None and was_enabled is False:
                action.setEnabled(True)
            undo_done = bridge.trigger(action_id)
            doc.waitForDone()
            self.last_fill = (bool(undo_done), mode)
        except Exception:
            self.last_fill = (False, mode)
            log("lasso %s failed:\n%s" % (mode, traceback.format_exc()))
        finally:
            try:
                if existing is not None:
                    doc.setSelection(existing)
                elif selection is not None:
                    doc.setSelection(None)
            except Exception:
                pass
            try:
                if doc is not None:
                    doc.waitForDone()
            except Exception:
                pass
            if action is not None and was_enabled is False:
                try:
                    action.setEnabled(False)
                except Exception:
                    pass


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
