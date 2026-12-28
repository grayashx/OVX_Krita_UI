"""Lasso fill and lasso erase for Krita, ported from ProCraft's Lasso system.

A freehand loop drawn on the canvas fills everything it encloses with the
foreground colour, or erases everything it encloses from the current layer.
Both are solid fills: the enclosed region is laid as one flat shape, not as a
brush stroke. The loop closes with a straight edge back to where it began and
fills by the non-zero winding rule, the way ProCraft's lasso fill does.

One mode is live at a time. The main bar has one Lasso button that opens the
same flyout list as the other tool buttons; it lists Lasso Fill and Lasso
Erase, and picking the active entry again turns the lasso off.
"""

import math
import traceback

try:
    from PyQt6.QtCore import Qt, QObject, QPointF, QRectF, QPoint, QRect, QTimer
    from PyQt6.QtGui import QPainter, QColor, QPen, QBrush, QImage, QPainterPath, QPixmap
    from PyQt6.QtWidgets import QWidget, QApplication
    from krita import Selection
except ImportError:  # Krita 5
    from PyQt5.QtCore import Qt, QObject, QPointF, QRectF, QPoint, QRect, QTimer
    from PyQt5.QtGui import QPainter, QColor, QPen, QBrush, QImage, QPainterPath, QPixmap
    from PyQt5.QtWidgets import QWidget, QApplication
    from krita import Selection

from ..core import bridge
from ..core.log import log
from ..core.surface import FloatingSurface
from .shape import canvas_to_image, image_to_canvas, _foreground

MODE_KEY = "lasso.mode"
MODES = ("fill", "erase")
MIN_STEP = 2.0

_LEFT = getattr(Qt, "MouseButton", Qt).LeftButton
_NO_PEN = getattr(getattr(Qt, "PenStyle", Qt), "NoPen")
_ANTIALIAS = getattr(getattr(QPainter, "RenderHint", QPainter), "Antialiasing")
_WINDING = getattr(getattr(Qt, "FillRule", Qt), "WindingFill")
_FORMAT_ARGB32 = getattr(getattr(QImage, "Format", QImage),
                         "Format_ARGB32_Premultiplied")


def _checker_brush():
    """A small two-grey tile: the usual sign for 'this becomes transparent'."""
    size = 8
    half = size // 2
    tile = QPixmap(size, size)
    painter = QPainter(tile)
    painter.fillRect(0, 0, size, size, QColor(120, 120, 120, 255))
    painter.fillRect(0, 0, half, half, QColor(180, 180, 180, 255))
    painter.fillRect(half, half, half, half, QColor(180, 180, 180, 255))
    painter.end()
    return QBrush(tile)


_CHECKER = None


def checker_brush():
    global _CHECKER
    if _CHECKER is None:
        _CHECKER = _checker_brush()
    return _CHECKER


def _alpha_bytes(image):
    """The alpha of every pixel of `image`, one byte each, rows from the top."""
    width, height = image.width(), image.height()
    if width <= 0 or height <= 0:
        return b""
    raw = b""
    try:
        bits = image.constBits()
        size = (image.sizeInBytes() if hasattr(image, "sizeInBytes")
                else image.byteCount())
        try:
            bits.setsize(size)
        except Exception:
            pass
        raw = bytes(bits)
    except Exception:
        raw = b""
    if len(raw) >= width * height * 4:
        return raw[3::4][:width * height]
    # Very small or unusual Qt binding: read the pixels one by one.
    out = bytearray(width * height)
    for y in range(height):
        for x in range(width):
            out[y * width + x] = image.pixelColor(x, y).alpha()
    return bytes(out)


def rasterise(points, width, height):
    """Coverage of the closed loop `points` (image pixels) on the canvas.

    Returns ``(x, y, w, h, mask)`` where `mask` holds one coverage byte per
    pixel, 255 fully inside. None when the loop is too small or outside.
    """
    if len(points) < 3 or width <= 0 or height <= 0:
        return None
    min_x = min(point.x() for point in points)
    max_x = max(point.x() for point in points)
    min_y = min(point.y() for point in points)
    max_y = max(point.y() for point in points)
    x0 = max(0, int(math.floor(min_x)) - 1)
    y0 = max(0, int(math.floor(min_y)) - 1)
    x1 = min(width, int(math.ceil(max_x)) + 1)
    y1 = min(height, int(math.ceil(max_y)) + 1)
    w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0:
        return None
    path = QPainterPath()
    path.setFillRule(_WINDING)
    first = points[0]
    path.moveTo(first.x() - x0, first.y() - y0)
    for point in points[1:]:
        path.lineTo(point.x() - x0, point.y() - y0)
    path.closeSubpath()
    image = QImage(w, h, _FORMAT_ARGB32)
    image.fill(QColor(0, 0, 0, 0))
    painter = QPainter(image)
    painter.setRenderHint(_ANTIALIAS, True)
    painter.setPen(_NO_PEN)
    painter.setBrush(QBrush(QColor(255, 255, 255, 255)))
    painter.drawPath(path)
    painter.end()
    mask = _alpha_bytes(image)
    if len(mask) != w * h or not any(mask):
        return None
    return x0, y0, w, h, mask


def _paintable(node):
    try:
        if node.locked():
            return False
    except Exception:
        pass
    try:
        return node.paintAbility() == "PAINT"
    except Exception:
        return True


def _topmost_paintable(parent):
    """The first paintable layer at or under `parent`, top-most first."""
    if _paintable(parent):
        return parent
    try:
        children = list(parent.childNodes())
    except Exception:
        children = []
    for child in reversed(children):
        found = _topmost_paintable(child)
        if found is not None:
            return found
    return None


def _siblings(node, doc):
    try:
        parent = node.parentNode()
    except Exception:
        parent = None
    if parent is None:
        try:
            parent = doc.rootNode()
        except Exception:
            return []
    try:
        return list(parent.childNodes())
    except Exception:
        return []


def _node_type(node):
    try:
        return str(node.type() or "").lower()
    except Exception:
        return ""


def paint_target(doc):
    """The layer a lasso stroke may paint on, without changing layers.

    The active layer is used when it takes pixels. A group layer paints on
    its top-most paintable child. A mask (for example a selection mask that
    Krita makes active) paints on its parent layer, or on the top-most
    paintable layer when the mask sits at the document root. Any other
    unpaintable layer (vector, clone, fill, file) gives no target: the lasso
    never paints on a different layer without the artist choosing it.
    """
    try:
        node = doc.activeNode()
    except Exception:
        node = None
    if node is None:
        return None
    if _paintable(node):
        return node
    try:
        is_group = bool(node.childNodes())
    except Exception:
        is_group = False
    if is_group:
        return _topmost_paintable(node)
    # A locked paint layer is a deliberate choice: leave it alone.
    if _node_type(node) == "paintlayer":
        return None
    if "mask" not in _node_type(node):
        return None
    # A mask is not a layer the artist paints on. Use the layer it sits on,
    # or the top-most paintable layer in the document for a root mask.
    try:
        parent = node.parentNode()
    except Exception:
        parent = None
    while parent is not None:
        found = _topmost_paintable(parent)
        if found is not None:
            return found
        try:
            parent = parent.parentNode()
        except Exception:
            parent = None
    return None


def _canvas_clip(view, canvas, width, height):
    """The visible canvas widget as a region in document pixels.

    The canvas widget can show only part of the image when zoomed in. A loop
    drawn to the widget edge must not fill image pixels outside the visible
    canvas, so the fill/erase mask is always cut to this region.
    """
    if canvas is None:
        return None
    try:
        cw, ch = int(canvas.width()), int(canvas.height())
    except Exception:
        return None
    if cw <= 0 or ch <= 0:
        return None
    corners = [QPointF(0, 0), QPointF(cw, 0), QPointF(cw, ch), QPointF(0, ch)]
    image_points = [canvas_to_image(view, point) for point in corners]
    return rasterise(image_points, width, height)


def apply_lasso(mode, points, view=None, canvas=None):
    """Fill or erase the region `points` (canvas widget pixels) enclose."""
    switched = False
    original = None
    doc = None
    before = None
    act = None
    was_enabled = None
    selection_changed = False
    saved_eraser = None
    try:
        view = view or bridge.view()
        if mode not in MODES or view is None:
            return False
        doc = view.document()
        if doc is None:
            return False
        canvas = canvas or FloatingSurface._canvas_widget()
        original = doc.activeNode()
        node = paint_target(doc)
        if node is None:
            log("lasso: the active layer cannot take paint; nothing was filled")
            return False
        # Krita's fill action paints the active node, so make the target layer
        # active for the fill and put the user's layer back afterwards.
        if original is None or node is not original:
            doc.setActiveNode(node)
            doc.waitForDone()
            switched = True
        width, height = int(doc.width()), int(doc.height())
        image_points = [canvas_to_image(view, point) for point in points]
        region = rasterise(image_points, width, height)
        if region is None:
            return False
        x, y, w, h, mask = region
        clip = _canvas_clip(view, canvas, width, height)
        if clip is None:
            clip_region = None
        else:
            clip_region = clip
        previous = doc.selection()
        if previous is not None:
            try:
                before = previous.duplicate()
            except Exception:
                before = None
        temp = Selection()
        temp.setPixelData(bytes(mask), x, y, w, h)
        if clip_region is not None:
            cx, cy, cw, ch, cmask = clip_region
            clip_selection = Selection()
            clip_selection.setPixelData(bytes(cmask), cx, cy, cw, ch)
            temp.intersect(clip_selection)
        if before is not None:
            temp.intersect(before)
        doc.setSelection(temp)
        selection_changed = True
        doc.waitForDone()
        # Fill and erase both use the verified fill action. Erase turns on
        # Krita's eraser mode for the one trigger, so the same fill paints
        # with the erase composite operation (with undo) instead of relying
        # on the Clear action, which depends on the active tool.
        action = "fill_selection_foreground_color"
        if mode == "erase":
            try:
                saved_eraser = bool(view.eraserMode())
                view.setEraserMode(True)
            except Exception:
                saved_eraser = None
        # Krita updates this action's enabled state lazily, so it can still
        # be disabled right after the target layer became active. Enable it
        # for the one trigger and put its state back afterwards.
        act = bridge.action(action)
        if act is not None:
            try:
                was_enabled = act.isEnabled()
                if not was_enabled:
                    act.setEnabled(True)
            except Exception:
                was_enabled = None
        ok = bridge.trigger(action)
        doc.waitForDone()
        return bool(ok)
    except Exception:
        log("lasso %s failed:\n%s" % (mode, traceback.format_exc()))
        return False
    finally:
        if doc is not None:
            if act is not None and was_enabled is False:
                try:
                    act.setEnabled(False)
                except Exception:
                    pass
            if selection_changed:
                try:
                    if before is not None:
                        doc.setSelection(before)
                    else:
                        doc.setSelection(None)
                except Exception:
                    pass
                try:
                    doc.waitForDone()
                except Exception:
                    pass
            if saved_eraser is not None:
                try:
                    view.setEraserMode(saved_eraser)
                except Exception:
                    pass
            if switched and original is not None:
                try:
                    doc.setActiveNode(original)
                    doc.waitForDone()
                except Exception:
                    pass


class LassoOverlay(QWidget):
    """The loop's enclosed region shown over the canvas while it is drawn.

    The overlay is a top-level window laid over the canvas, not a child of
    it: Krita's canvas is an OpenGL widget, and a translucent child on top
    of one forces Qt to pull every GL frame back through the raster
    compositor. That froze the whole window during the drag and the preview
    never reached the screen. A separate window is composited by the window
    manager and costs one small repaint per move.

    The path is kept and extended in place, and only the changed area is
    repainted. It takes no input: the pointer events go to the canvas, where
    the filter already handles them.
    """

    PAD = 3.0

    def __init__(self, canvas, owner):
        # A transient tool window owned by Krita's main window: a parentless
        # one showed up in the desktop taskbar every time the drag started.
        try:
            owner_window = canvas.window() if canvas is not None else None
        except Exception:
            owner_window = None
        super().__init__(owner_window)
        self.canvas = canvas
        self.owner = owner
        kinds = getattr(Qt, "WindowType", Qt)
        flags = (getattr(kinds, "Tool", 0)
                 | getattr(kinds, "FramelessWindowHint", 0)
                 | getattr(kinds, "WindowStaysOnTopHint", 0)
                 | getattr(kinds, "WindowTransparentForInput", 0))
        if hasattr(kinds, "WindowDoesNotAcceptFocus"):
            flags |= getattr(kinds, "WindowDoesNotAcceptFocus")
        self.setWindowFlags(flags)
        attrs = getattr(Qt, "WidgetAttribute", Qt)
        self.setAttribute(getattr(attrs, "WA_TransparentForMouseEvents"), True)
        self.setAttribute(getattr(attrs, "WA_NoSystemBackground"), True)
        self.setAttribute(getattr(attrs, "WA_TranslucentBackground"), True)
        self.setAttribute(getattr(attrs, "WA_ShowWithoutActivating"), True)
        self.setFocusPolicy(getattr(Qt, "FocusPolicy", Qt).NoFocus)
        self._path = QPainterPath()
        self._path.setFillRule(_WINDING)
        self._mode = "fill"
        self.hide()

    def _regeom(self):
        canvas = self.canvas
        if canvas is None:
            return
        try:
            top = canvas.mapToGlobal(QPoint(0, 0))
        except Exception:
            return
        rect = QRect(top.x(), top.y(), canvas.width(), canvas.height())
        if self.geometry() != rect:
            self.setGeometry(rect)

    def reset(self, points, mode):
        self._path = QPainterPath()
        self._path.setFillRule(_WINDING)
        if points:
            self._path.moveTo(points[0][0], points[0][1])
            for point in points[1:]:
                self._path.lineTo(point[0], point[1])
        self._mode = mode
        self._regeom()
        self.update()

    def add(self, point, mode=None):
        # isEmpty() is true for a path that holds only a move: check the count.
        if self._path.elementCount() == 0:
            self.reset([point], mode or self._mode)
            return
        last = self._path.currentPosition()
        x, y = point[0], point[1]
        self._path.lineTo(x, y)
        pad = self.PAD
        # The fill is the implicit closed loop, so two edges move: the new
        # segment and the closing edge back to the first point.
        dirty = QRectF(min(last.x(), x) - pad, min(last.y(), y) - pad,
                       abs(x - last.x()) + 2 * pad, abs(y - last.y()) + 2 * pad)
        first = self._path.elementAt(0)
        dirty = dirty.united(QRectF(min(first.x, x) - pad,
                                    min(first.y, y) - pad,
                                    abs(x - first.x) + 2 * pad,
                                    abs(y - first.y) + 2 * pad))
        self.update(dirty.toAlignedRect())

    def clear(self):
        self._path = QPainterPath()
        self.hide()

    def _image_rect(self):
        """The document image on the canvas, in overlay (widget) pixels."""
        view = bridge.view()
        if view is None:
            return QRectF(self.rect())
        try:
            doc = view.document()
            if doc is None:
                return QRectF(self.rect())
            width, height = float(doc.width()), float(doc.height())
            corners = [image_to_canvas(view, QPointF(x, y))
                       for x, y in ((0, 0), (width, 0),
                                    (width, height), (0, height))]
            xs = [point.x() for point in corners]
            ys = [point.y() for point in corners]
            rect = QRectF(min(xs), min(ys),
                          max(xs) - min(xs), max(ys) - min(ys))
            return rect.intersected(QRectF(self.rect()))
        except Exception:
            return QRectF(self.rect())

    def paintEvent(self, event):
        if self._path.elementCount() < 2:
            return
        clip = self._image_rect()
        if clip.isEmpty():
            return
        painter = QPainter(self)
        painter.setRenderHint(_ANTIALIAS, True)
        # The preview is cut to the image: the canvas widget is larger than
        # the document, and a loop that runs past the image must not paint
        # a checker or fill preview on the empty pasteboard.
        painter.setClipRect(clip)
        colour = _foreground()
        if self._mode == "erase":
            fill = checker_brush()
            line = QColor(40, 40, 40, 200)
            width = 1.5
        else:
            fill = QBrush(QColor(colour.red(), colour.green(),
                                 colour.blue(), 110))
            line = QColor(colour)
            line.setAlpha(220)
            width = 1.5
        painter.setPen(QPen(line, width))
        painter.setBrush(fill)
        painter.drawPath(self._path)
        painter.end()


class LassoFilter(QObject):
    """Watches the canvas and fills or erases the loop drawn in lasso mode."""

    _EVENT_KINDS = None

    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self._app = None
        self._canvas = None
        self._overlay = None
        self._press = None
        self._types = _Types()
        self.mode = None
        saved = (bridge.read_setting(MODE_KEY, "") or "").strip().lower()
        if saved in MODES:
            self.mode = saved
        self.last_commit = None

    # -------------------------------------------------------------- state
    def set_mode(self, mode):
        mode = mode if mode in MODES else None
        if mode == self.mode:
            return
        self.mode = mode
        self._cancel()
        if mode is not None:
            # Build the top-level preview window now, never inside a press
            # event: creating it during event delivery stalled the UI.
            self._ensure_overlay()
        try:
            bridge.write_setting(MODE_KEY, mode or "")
        except Exception:
            pass

    def install(self):
        self._app = QApplication.instance()
        if self._app is not None:
            self._app.installEventFilter(self)
        if self.mode is not None:
            self._ensure_overlay()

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

    # -------------------------------------------------------------- helpers
    def _ensure_overlay(self):
        canvas = self._canvas
        if canvas is None:
            canvas = FloatingSurface._canvas_widget()
            if canvas is None:
                return None
            self._canvas = canvas
        if self._overlay is None or self._overlay.canvas is not canvas:
            if self._overlay is not None:
                try:
                    self._overlay.deleteLater()
                except Exception:
                    pass
            try:
                self._overlay = LassoOverlay(canvas, self)
            except Exception:
                log("lasso overlay create failed:\n" + traceback.format_exc())
                self._overlay = None
        return self._overlay

    def _update_overlay(self):
        if self._press is None:
            return
        try:
            overlay = self._overlay
            if overlay is not None and overlay.canvas is self._canvas:
                overlay.reset(self._press["points"], self._press["mode"])
            # Build and show the preview after the press event returns.
            QTimer.singleShot(0, self._show_overlay)
        except Exception:
            log("lasso overlay update failed:\n" + traceback.format_exc())

    def _show_overlay(self):
        if self._press is None:
            return
        try:
            overlay = self._ensure_overlay()
            if overlay is None:
                return
            overlay.reset(self._press["points"], self._press["mode"])
            overlay.show()
            overlay.raise_()
        except Exception:
            log("lasso overlay show failed:\n" + traceback.format_exc())

    def _release_mouse(self):
        canvas = self._canvas
        if canvas is None:
            return
        try:
            canvas.releaseMouse()
        except Exception:
            pass

    def _cancel(self):
        self._press = None
        self._release_mouse()
        if self._overlay is not None:
            try:
                self._overlay.clear()
            except Exception:
                pass

    @staticmethod
    def _local(event):
        if hasattr(event, "position"):
            pos = event.position()
            return QPointF(pos.x(), pos.y())
        pos = event.pos()
        return QPointF(pos.x(), pos.y())

    @staticmethod
    def _global(event):
        if hasattr(event, "globalPosition"):
            return event.globalPosition().toPoint()
        return event.globalPos()

    def _point(self, event):
        """Pointer position in canvas-widget pixels.

        Mapped from the global position: during a drag the events can arrive
        through another widget, and its local coordinates would be wrong.
        """
        if self._canvas is not None:
            try:
                local = self._canvas.mapFromGlobal(self._global(event))
                return QPointF(local.x(), local.y())
            except Exception:
                pass
        return self._local(event)

    @staticmethod
    def _lands_on_canvas(obj, canvas, event):
        """True when this press really belongs to the canvas widget.

        The receiver is not always the canvas itself: some tools and
        decorations get the press first, which made the lasso miss it.
        """
        try:
            if obj is canvas or canvas.isAncestorOf(obj):
                return True
        except Exception:
            pass
        try:
            widget = QApplication.widgetAt(LassoFilter._global(event))
            while widget is not None:
                if widget is canvas:
                    return True
                widget = widget.parentWidget()
        except Exception:
            pass
        return False

    def _dismiss_hover(self):
        """Close a hover-opened tool list while the lasso is in use."""
        try:
            sessions = list(getattr(self.controller, "_sessions", {}).values())
        except Exception:
            sessions = []
        seen = set()
        for session in sessions:
            for name in ("toolbox", "controls"):
                part = session.get(name)
                if part is None:
                    continue
                fly = getattr(part, "flyout", None)
                if fly is None:
                    bar = getattr(part, "toolbox", None)
                    fly = getattr(bar, "flyout", None) if bar is not None else None
                if fly is None or id(fly) in seen:
                    continue
                seen.add(id(fly))
                try:
                    if (fly.isVisible()
                            and not getattr(fly, "_pinned", False)):
                        fly.dismiss_if_away()
                except Exception:
                    pass

    def _start(self, event, canvas):
        self._dismiss_hover()
        self._canvas = canvas
        # The press is consumed before any widget grabs the mouse, so grab it
        # here: moves and the release keep arriving when the pointer leaves
        # the canvas or Krita's window. Without this a drag that ended
        # outside left the filter stuck and the lasso stopped working.
        try:
            canvas.grabMouse()
        except Exception:
            pass
        point = self._point(event)
        self._press = {
            "points": [(point.x(), point.y())],
            "down": True,
            "mode": self.mode,
        }
        self._update_overlay()

    def _add(self, event):
        self._dismiss_hover()
        point = self._point(event)
        points = self._press["points"]
        last = points[-1]
        if math.hypot(point.x() - last[0], point.y() - last[1]) >= MIN_STEP:
            points.append((point.x(), point.y()))
            overlay = self._overlay
            if overlay is not None:
                try:
                    overlay.add((point.x(), point.y()))
                except Exception:
                    self._update_overlay()

    def _end(self, event):
        self._dismiss_hover()
        press = self._press
        self._press = None
        self._release_mouse()
        if self._overlay is not None:
            try:
                self._overlay.clear()
            except Exception:
                pass
        if press is None:
            return
        point = self._point(event)
        points = press["points"]
        last = points[-1]
        if math.hypot(point.x() - last[0], point.y() - last[1]) >= MIN_STEP:
            points.append((point.x(), point.y()))
        view = bridge.view()
        if view is None or self._canvas is None:
            return
        image_points = [QPointF(x, y) for x, y in points]
        ok = apply_lasso(press["mode"], image_points, view, self._canvas)
        self.last_commit = (ok, press["mode"], len(points))

    # -------------------------------------------------------------- events
    def eventFilter(self, obj, event):
        types = self._types
        try:
            kind = event.type()
        except Exception:
            return False
        if kind == types.key_press:
            if self._press is not None and event.key() == types.key_escape:
                self._cancel()
                return True
            return False
        if kind not in (types.mouse_press, types.mouse_move,
                        types.mouse_release,
                        types.tablet_press, types.tablet_move,
                        types.tablet_release):
            return False
        if self._press is not None:
            # A live drag: keep it wherever the events land, Krita may hand
            # them to another widget mid-stroke.
            if kind in (types.mouse_move, types.tablet_move):
                if (kind == types.mouse_move
                        and not (event.buttons() & _LEFT)):
                    # The release was lost (it landed off the window): finish
                    # the loop here instead of staying stuck in a drag.
                    self._end(event)
                    return True
                self._add(event)
                return True
            if kind in (types.mouse_release, types.tablet_release):
                if kind == types.mouse_release and event.button() != _LEFT:
                    return False
                self._end(event)
                return True
            if kind in (types.mouse_press, types.tablet_press):
                # A new press means the old drag never saw its release.
                if kind == types.mouse_press and event.button() != _LEFT:
                    return False
                self._cancel()
            else:
                return True
        if self.mode is None or kind not in (types.mouse_press,
                                             types.tablet_press):
            return False
        if kind == types.mouse_press and event.button() != _LEFT:
            return False
        canvas = FloatingSurface._canvas_widget()
        if canvas is None or not self._lands_on_canvas(obj, canvas, event):
            return False
        self._start(event, canvas)
        return True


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
        self.tablet_press = getattr(kinds, "TabletPress", None)
        self.tablet_move = getattr(kinds, "TabletMove", None)
        self.tablet_release = getattr(kinds, "TabletRelease", None)
        self.key_escape = keys.Key_Escape
