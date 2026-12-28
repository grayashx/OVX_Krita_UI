"""Lasso Fill and Lasso Erase: a freehand lasso tool that fills or erases.

The Lasso Fill and Lasso Erase rows in the Lasso button switch this tool on.
No brush preset is loaded or changed. A stroke closes on release and fills its
inside with the foreground colour, or erases it to full transparency in erase
mode. Both draw the closed shape through Krita's scripted path painter, so
the stroke is one undo step, obeys the layer and any active selection, and
never leaves a selection mask behind.
"""

import traceback

try:
    from PyQt6.QtCore import Qt, QObject, QPointF, QTimer, QEvent
    from PyQt6.QtGui import QPainter, QColor, QPen, QPainterPath
    from PyQt6.QtWidgets import QWidget, QApplication
except ImportError:  # Krita 5
    from PyQt5.QtCore import Qt, QObject, QPointF, QTimer, QEvent
    from PyQt5.QtGui import QPainter, QColor, QPen, QPainterPath
    from PyQt5.QtWidgets import QWidget, QApplication

from ..core import bridge
from ..core.log import log
from ..core.surface import FloatingSurface
from .shape import canvas_to_image, _foreground

_LEFT = getattr(Qt, "MouseButton", Qt).LeftButton
_NO_PEN = getattr(getattr(Qt, "PenStyle", Qt), "NoPen")
_ANTIALIAS = getattr(getattr(QPainter, "RenderHint", QPainter), "Antialiasing")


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
        view = None
        old_blend = None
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
            if len(image_points) < 3:
                self.last_fill = (False, mode)
                return
            path = QPainterPath()
            path.moveTo(image_points[0])
            for point in image_points[1:]:
                path.lineTo(point)
            path.closeSubpath()
            if mode == "erase":
                # Paint the same solid shape with the erase blending mode.
                # The mode is restored at once, before the stroke finishes,
                # so the current brush and its blending mode do not change.
                try:
                    old_blend = view.currentBlendingMode()
                except Exception:
                    old_blend = None
                try:
                    view.setCurrentBlendingMode("erase")
                    node.paintPath(path, "None", "ForegroundColor")
                finally:
                    if old_blend:
                        try:
                            view.setCurrentBlendingMode(old_blend)
                        except Exception:
                            pass
            else:
                node.paintPath(path, "None", "ForegroundColor")
            doc.waitForDone()
            self.last_fill = (True, mode)
        except Exception:
            if old_blend:
                try:
                    if view is not None:
                        view.setCurrentBlendingMode(old_blend)
                except Exception:
                    pass
            self.last_fill = (False, mode)
            log("lasso %s failed:\n%s" % (mode, traceback.format_exc()))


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
