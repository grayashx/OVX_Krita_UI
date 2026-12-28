"""Side bar: brush size and opacity sliders with live brush previews.

Ported from ProCraft's desktop side chrome. The bar stands upright against
the left or right edge of the workspace, or stays free. It carries a colour
dot, brush and eraser tool buttons, two hand-painted vertical slider tracks
(Size and Opacity) with saved notches, a modify handle that drags the bar,
and undo and redo. The old numeric value boxes are gone: tapping or dragging
a track shows a panel with the name and percentage, a live brush shape at the
current size (at the current opacity for the Opacity slider) and the notch
button (+ to save the value, - to take that notch away).
"""

import json
import math
import time

try:
    from PyQt6.QtCore import Qt, QPoint, QPointF, QRect, QRectF, QSize, QTimer, QEvent
    from PyQt6.QtGui import (QPainter, QColor, QPen, QBrush, QPixmap, QImage,
                             QRadialGradient, QFont, QFontMetricsF, QIcon,
                             QPainterPath)
    from PyQt6.QtWidgets import (QWidget, QToolButton, QHBoxLayout, QBoxLayout,
                                 QColorDialog, QApplication)
    from krita import Krita, ManagedColor
except ImportError:  # Krita 5
    from PyQt5.QtCore import Qt, QPoint, QPointF, QRect, QRectF, QSize, QTimer, QEvent
    from PyQt5.QtGui import (QPainter, QColor, QPen, QBrush, QPixmap, QImage,
                             QRadialGradient, QFont, QFontMetricsF, QIcon,
                             QPainterPath)
    from PyQt5.QtWidgets import (QWidget, QToolButton, QHBoxLayout, QBoxLayout,
                                 QColorDialog, QApplication)
    from krita import Krita, ManagedColor

from ..core import bridge, appearance, bar_settings, icons, side_slider
from ..core.surface import FloatingSurface, arrow_cursor, push_cursor
from ..style import STYLE

# Side bar geometry, in points (as ProCraft's side bar).
BAR_WIDTH = 51
TRACK_WIDTH = 40
TRACK_HEIGHT = 150
THUMB_WIDTH = 32
THUMB_HEIGHT = 18
THUMB_INSET = 4
SLIDER_CORNER = 13
SLIDER_RIM_WIDTH = 0.8
DOT = 31
MODIFY_SIZE = 22.5
MODIFY_STROKE = 2.4
MODIFY_CORNER = 6.0
SLIDER_PANEL_SIDE = 190
SLIDER_PANEL_GAP = 8
SLIDER_PANEL_RISE = 10

ACCENT = QColor(0, 118, 253)
TRACK_FILL = QColor(62, 62, 62, 201)
TRACK_RIM = QColor(110, 110, 110, 185)
THUMB_FILL = QColor(166, 166, 166, 255)
NOTCH_MARK = QColor(128, 128, 128, 179)
GLYPH = QColor(150, 150, 150)
GLYPH_DISABLED = QColor(255, 255, 255, 26)
PANEL_FILL = QColor(62, 62, 62, 201)
PANEL_INK = QColor(240, 240, 240)
PANEL_RIM = QColor(255, 255, 255, 36)
NOTCH_KEY = "side_bar.notches"

_LEFT = getattr(Qt, "MouseButton", Qt).LeftButton
_NO_PEN = getattr(getattr(Qt, "PenStyle", Qt), "NoPen")
_NO_BRUSH = getattr(getattr(Qt, "BrushStyle", Qt), "NoBrush")
_ALIGN = getattr(Qt, "AlignmentFlag", Qt)
_ANTIALIAS = getattr(getattr(QPainter, "RenderHint", QPainter), "Antialiasing")
_SMOOTH_PIXMAP = getattr(getattr(QPainter, "RenderHint", QPainter),
                         "SmoothPixmapTransform")
_COMPOSITE = getattr(getattr(QPainter, "CompositionMode", QPainter),
                     "CompositionMode_SourceIn")


# ------------------------------------------------------------------ helpers
def _set_foreground(color):
    view = bridge.view()
    if view is None:
        return False
    try:
        managed = ManagedColor.fromQColor(color, view.canvas())
        view.setForeGroundColor(managed)
        return True
    except Exception:
        return False


def _foreground():
    view = bridge.view()
    if view is None:
        return QColor(0, 0, 0)
    try:
        color = view.foregroundColor().colorForCanvas(view.canvas())
        return QColor(color)
    except Exception:
        return QColor(0, 0, 0)


def _icon_color():
    """The bar's icon tint, or the default side glyph colour."""
    color = appearance.read_icon_color("side_bar")
    return color if color is not None else GLYPH


def _preset_key():
    view = bridge.view()
    if view is None:
        return "default"
    try:
        preset = view.currentBrushPreset()
        key = None
        if preset is not None:
            key = preset.filename() or preset.name()
        return key or "default"
    except Exception:
        return "default"


def _read_notch_map():
    raw = bridge.read_setting(NOTCH_KEY, "")
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_notch_map(data):
    try:
        bridge.write_setting(NOTCH_KEY, json.dumps(data))
    except Exception:
        pass


def slider_notches(size, preset=None):
    """Saved notch values (0..1) on the Size or Opacity slider."""
    key = preset or _preset_key()
    entry = _read_notch_map().get(key) or {}
    values = entry.get("size" if size else "opacity") or []
    result = []
    for value in values:
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(number):
            result.append(max(0.0, min(1.0, number)))
    return sorted(result)


def slider_notch_at(size, value, preset=None):
    """The notch `value` is on (within NOTCH_NEAR), or None."""
    return side_slider.notch_at(slider_notches(size, preset), value)


def can_save_slider_notch(size, value, preset=None):
    return (slider_notch_at(size, value, preset) is None
            and len(slider_notches(size, preset)) < side_slider.NOTCH_MOST)


def toggle_slider_notch(size, value, preset=None):
    """Save the value as a notch, or take away the notch it is on."""
    key = preset or _preset_key()
    data = _read_notch_map()
    entry = data.get(key)
    if not isinstance(entry, dict):
        entry = {}
    field = "size" if size else "opacity"
    values = [float(v) for v in (entry.get(field) or [])]
    hit = side_slider.notch_at(values, value)
    if hit is not None:
        values = [v for v in values if abs(v - hit) > 1e-9]
    elif len(values) >= side_slider.NOTCH_MOST:
        return False
    else:
        values.append(max(0.0, min(1.0, value)))
    values.sort()
    entry[field] = values
    data[key] = entry
    _write_notch_map(data)
    return True


def _zoom():
    view = bridge.view()
    if view is None:
        return 1.0
    try:
        return max(0.01, float(view.canvas().zoomLevel()))
    except Exception:
        return 1.0


def brush_stamp_image(side, alpha=1.0):
    """A white brush-shape picture `side` pixels square at `alpha`.

    Krita's Python API does not expose the live brush mask, so the picture is
    the current preset's own real thumbnail used as a shape stencil, tinted
    white. When no thumbnail exists a soft round dot stands in for it.
    """
    side = max(2, int(side))
    alpha = max(0.0, min(1.0, float(alpha)))
    pixmap = QPixmap(side, side)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    painter.setRenderHint(_ANTIALIAS, True)
    painter.setRenderHint(_SMOOTH_PIXMAP, True)
    image = None
    try:
        view = bridge.view()
        preset = view.currentBrushPreset() if view is not None else None
        if preset is not None:
            candidate = preset.image()
            if candidate is not None and not candidate.isNull():
                image = QImage(candidate)
    except Exception:
        image = None
    if image is not None and not image.isNull():
        # Resource.image() is usually an opaque preview thumbnail, not a stamp
        # mask. Keep it only when most of it is transparent (a real mask); a
        # thumbnail would draw as a plain square.
        opaque = 0
        total = 0
        width, height = image.width(), image.height()
        for gy in range(8):
            for gx in range(8):
                px = int((gx + 0.5) * width / 8.0)
                py = int((gy + 0.5) * height / 8.0)
                if px < width and py < height:
                    total += 1
                    if image.pixelColor(px, py).alpha() > 64:
                        opaque += 1
        if total == 0 or opaque * 2 > total:
            image = None
    if image is not None and not image.isNull():
        scaled = image.scaled(side, side,
                              getattr(Qt, "AspectRatioMode", Qt).KeepAspectRatio,
                              getattr(Qt, "TransformationMode", Qt).SmoothTransformation)
        x = (side - scaled.width()) // 2
        y = (side - scaled.height()) // 2
        painter.drawImage(x, y, scaled)
        painter.setCompositionMode(_COMPOSITE)
        painter.fillRect(pixmap.rect(),
                         QColor(255, 255, 255, int(round(255 * alpha))))
    else:
        centre = QPointF(side / 2.0, side / 2.0)
        gradient = QRadialGradient(centre, side / 2.0)
        gradient.setColorAt(0.0, QColor(255, 255, 255, int(round(255 * alpha))))
        gradient.setColorAt(0.7, QColor(255, 255, 255, int(round(220 * alpha))))
        gradient.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(_NO_PEN)
        painter.setBrush(QBrush(gradient))
        painter.drawEllipse(QRectF(0, 0, side, side))
    painter.end()
    return pixmap


# ------------------------------------------------------------------ widgets
class _Track(QWidget):
    """A slider track: pill track, thumb, notches and snapping."""

    def __init__(self, owner, which):
        super().__init__()
        self.owner = owner
        self.which = which
        self.is_size = which == "size"
        self.horizontal = False
        self._value = 0.0
        self._press = None
        self.setFixedSize(TRACK_WIDTH, TRACK_HEIGHT)
        self.setCursor(arrow_cursor())
        self._hold = QTimer(self)
        self._hold.setSingleShot(True)
        self._hold.setInterval(int(side_slider.HOLD_SECONDS * 1000))
        self._hold.timeout.connect(self._held)

    def set_horizontal(self, horizontal):
        horizontal = bool(horizontal)
        if horizontal == self.horizontal:
            return
        self.horizontal = horizontal
        if horizontal:
            self.setFixedSize(TRACK_HEIGHT, TRACK_WIDTH)
        else:
            self.setFixedSize(TRACK_WIDTH, TRACK_HEIGHT)
        self.updateGeometry()
        self.update()

    # geometry
    def _travel(self):
        if self.horizontal:
            return max(1.0, self.width() - THUMB_HEIGHT - THUMB_INSET * 2.0)
        return max(1.0, self.height() - THUMB_HEIGHT - THUMB_INSET * 2.0)

    def _thumb_rect(self, value=None):
        value = self._value if value is None else value
        travel = self._travel()
        if self.horizontal:
            x = THUMB_INSET + travel * value
            y = (self.height() - THUMB_WIDTH) / 2.0
            return QRectF(x, y, THUMB_HEIGHT, THUMB_WIDTH)
        x = (self.width() - THUMB_WIDTH) / 2.0
        y = THUMB_INSET + travel * (1.0 - value)
        return QRectF(x, y, THUMB_WIDTH, THUMB_HEIGHT)

    def _value_at(self, along):
        travel = self._travel()
        if self.horizontal:
            value = (along - THUMB_INSET - THUMB_HEIGHT / 2.0) / travel
        else:
            value = 1.0 - (along - THUMB_INSET - THUMB_HEIGHT / 2.0) / travel
        return max(0.0, min(1.0, value))

    def _thumb_reach(self):
        return (THUMB_HEIGHT / 2.0) / self._travel()

    def value(self):
        return self._value

    def set_value(self, value):
        value = max(0.0, min(1.0, float(value)))
        if abs(value - self._value) < 1e-6:
            return
        self._value = value
        self.update()

    def notches(self):
        return slider_notches(self.is_size)

    def _snap(self, value):
        hit = slider_notch_at(self.is_size, value)
        return hit if hit is not None else value

    # events
    def mousePressEvent(self, event):
        if event.button() != _LEFT:
            return super().mousePressEvent(event)
        point = (event.position() if hasattr(event, "position")
                 else QPointF(event.pos()))
        y = point.x() if self.horizontal else point.y()
        at = self._value_at(y)
        thumb = self._thumb_rect().center()
        if self.horizontal:
            off = math.hypot(y - thumb.x(), point.y() - self.height() / 2.0)
        else:
            off = math.hypot(point.x() - self.width() / 2.0, y - thumb.y())
        reach = self._thumb_reach()
        panel_was_up = self.owner.panel_shown_for(self)
        self._press = {
            "raw": self._value,
            "from": self._value,
            "origin_y": y,
            "at": time.monotonic(),
            "panel_was_up": panel_was_up,
            "jumped": False,
            "dragged": False,
            "last": y,
            "held": False,
        }
        landing = side_slider.land(at, off, False, reach, self.notches())
        if landing is not None:
            landing = self._snap(landing)
            self._press["raw"] = landing
            self._press["jumped"] = True
            self.owner.apply_slider(self.which, landing)
            self._press["from"] = self._value
            self.owner.close_panel()
        self._hold.start()
        event.accept()

    def mouseMoveEvent(self, event):
        if self._press is None:
            return super().mouseMoveEvent(event)
        point = (event.position() if hasattr(event, "position")
                 else QPointF(event.pos()))
        y = point.x() if self.horizontal else point.y()
        if (not self._press["dragged"]
                and side_slider.drags(y - self._press["origin_y"])):
            self._press["dragged"] = True
            self._press["from"] = self._value
            self.owner.show_panel(self)
        travel = self._travel()
        dy = y - self._press["last"]
        if self._press["dragged"] and dy != 0.0:
            if self.horizontal:
                across = point.y() - self.height() / 2.0
                raw = self._press["raw"] + (dy / travel) * side_slider.drag_share(across)
            else:
                across = point.x() - self.width() / 2.0
                raw = self._press["raw"] - (dy / travel) * side_slider.drag_share(across)
            raw = max(0.0, min(1.0, raw))
            self._press["raw"] = raw
            self.owner.apply_slider(self.which, self._snap(raw))
            self._press["last"] = y
        event.accept()

    def mouseReleaseEvent(self, event):
        press = self._press
        if press is None or event.button() != _LEFT:
            return super().mouseReleaseEvent(event)
        self._press = None
        self._hold.stop()
        point = (event.position() if hasattr(event, "position")
                 else QPointF(event.pos()))
        if press["held"]:
            return
        seconds = time.monotonic() - press["at"]
        along = point.x() if self.horizontal else point.y()
        result = side_slider.lift(self._value_at(along), press["from"],
                                  self._thumb_reach(), press["jumped"],
                                  press["dragged"], seconds,
                                  press["panel_was_up"])
        if result == "panel":
            self.owner.show_panel(self)
        elif result == "close":
            self.owner.close_panel()
        elif result == "fade":
            self.owner.fade_panel()

    def _held(self):
        if self._press is not None and not self._press["dragged"]:
            self._press["held"] = True
            self.owner.show_panel(self)

    # painting
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(_ANTIALIAS, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = SLIDER_CORNER
        # track fill with a lighter rim
        painter.setPen(QPen(TRACK_RIM, SLIDER_RIM_WIDTH))
        painter.setBrush(TRACK_FILL)
        painter.drawRoundedRect(rect, radius, radius)
        # notches: short bars across the track
        painter.setPen(_NO_PEN)
        painter.setBrush(NOTCH_MARK)
        for notch in self.notches():
            centre = self._thumb_rect(notch).center()
            if self.horizontal:
                painter.drawRoundedRect(
                    QRectF(centre.x() - 2.0, centre.y() - 10.0, 4.0, 20.0), 2.0, 2.0)
            else:
                painter.drawRoundedRect(
                    QRectF(centre.x() - 10.0, centre.y() - 2.0, 20.0, 4.0), 2.0, 2.0)
        # thumb shadow steps (black, dropped a point, fading)
        thumb = self._thumb_rect()
        for step in range(3, 0, -1):
            shade = thumb.adjusted(-step * 0.6, -step * 0.6 + 1.0,
                                   step * 0.6, step * 0.6 + 1.0)
            alpha = int(22 * (4 - step))
            painter.setBrush(QColor(0, 0, 0, alpha))
            painter.drawRoundedRect(shade, THUMB_HEIGHT / 2.0 + step * 0.6,
                                    THUMB_HEIGHT / 2.0 + step * 0.6)
        painter.setBrush(THUMB_FILL)
        painter.drawRoundedRect(thumb, THUMB_HEIGHT / 2.0, THUMB_HEIGHT / 2.0)
        # on a notch the thumb shows an accent bar
        if slider_notch_at(self.is_size, self._value) is not None:
            painter.setBrush(ACCENT)
            centre = thumb.center()
            if self.horizontal:
                painter.drawRoundedRect(
                    QRectF(centre.x() - 2.0, centre.y() - 10.0, 4.0, 20.0), 2.0, 2.0)
            else:
                painter.drawRoundedRect(
                    QRectF(centre.x() - 10.0, centre.y() - 2.0, 20.0, 4.0), 2.0, 2.0)
        painter.end()


class _DotButton(QWidget):
    """The colour dot: shows the foreground colour, a click picks a new one."""

    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.setFixedSize(DOT, DOT)
        self.setCursor(arrow_cursor())
        self.setToolTip("Foreground colour")

    def mousePressEvent(self, event):
        if event.button() != _LEFT:
            return super().mousePressEvent(event)
        options = getattr(QColorDialog, "ColorDialogOption", QColorDialog)
        picked = QColorDialog.getColor(_foreground(), self, "Foreground colour",
                                       options.ShowAlphaChannel)
        if picked.isValid():
            _set_foreground(picked)
            self.owner.sync()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(_ANTIALIAS, True)
        color = _foreground()
        centre = QPointF(self.width() / 2.0, self.height() / 2.0)
        painter.setPen(_NO_PEN)
        painter.setBrush(color)
        painter.drawEllipse(centre, DOT / 2.0, DOT / 2.0)
        painter.setPen(QPen(_icon_color(), 1.0))
        painter.setBrush(_NO_BRUSH)
        painter.drawEllipse(centre, DOT / 2.0 - 0.5, DOT / 2.0 - 0.5)
        painter.end()


class _ModifyButton(QWidget):
    """The modify handle: drag it to move the side bar."""

    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self._drag = None
        self.setFixedSize(TRACK_WIDTH, 41)
        self.setCursor(arrow_cursor())
        self.setToolTip("Drag to move the side bar")

    def mousePressEvent(self, event):
        if event.button() != _LEFT:
            return super().mousePressEvent(event)
        window = self.window()
        global_pos = (event.globalPosition().toPoint()
                      if hasattr(event, "globalPosition") else event.globalPos())
        self._drag = (global_pos - window.pos(), window)
        event.accept()

    def mouseMoveEvent(self, event):
        if self._drag is None:
            return super().mouseMoveEvent(event)
        offset, window = self._drag
        global_pos = (event.globalPosition().toPoint()
                      if hasattr(event, "globalPosition") else event.globalPos())
        window.move(global_pos - offset)
        event.accept()

    def mouseReleaseEvent(self, event):
        if self._drag is not None and event.button() == _LEFT:
            self._drag = None
            self.owner._settle()
            self.owner._persist()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(_ANTIALIAS, True)
        colour = _icon_color()
        half = MODIFY_SIZE / 2.0
        rect = QRectF(self.width() / 2.0 - half,
                      self.height() / 2.0 - half, MODIFY_SIZE, MODIFY_SIZE)
        painter.setPen(QPen(colour, MODIFY_STROKE))
        painter.setBrush(_NO_BRUSH)
        painter.drawRoundedRect(rect.adjusted(MODIFY_STROKE / 2, MODIFY_STROKE / 2,
                                              -MODIFY_STROKE / 2, -MODIFY_STROKE / 2),
                                MODIFY_CORNER, MODIFY_CORNER)
        painter.end()


class _SliderPanel(QWidget):
    """The slider's panel: name and percent, live brush shape, notch button."""

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.which = "size"
        self.track = None
        types = getattr(Qt, "WindowType", Qt)
        flags = getattr(types, "Tool") | getattr(types, "FramelessWindowHint")
        if hasattr(types, "WindowStaysOnTopHint"):
            flags |= getattr(types, "WindowStaysOnTopHint")
        self.setWindowFlags(flags)
        attrs = getattr(Qt, "WidgetAttribute", Qt)
        self.setAttribute(getattr(attrs, "WA_TranslucentBackground"), True)
        self.setAttribute(getattr(attrs, "WA_ShowWithoutActivating"), True)
        self.setFixedSize(SLIDER_PANEL_SIDE, SLIDER_PANEL_SIDE)
        self.setCursor(arrow_cursor())
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.setInterval(120)
        self._hide_timer.timeout.connect(self.hide)
        self._notch_rect = QRectF(SLIDER_PANEL_SIDE - 40.0, 6.0, 32.0, 32.0)
        self._stamp_key = None
        self._stamp = None
        self.hide()

    def showEvent(self, event):
        super().showEvent(event)
        push_cursor(self)
        QTimer.singleShot(0, lambda: push_cursor(self))

    def set_slider(self, which, track):
        self.which = which
        self.track = track

    def refresh(self):
        if self.isVisible():
            self.update()

    def fade_out(self):
        self._hide_timer.start()

    def cancel_fade(self):
        self._hide_timer.stop()

    def _value(self):
        return self.track.value() if self.track is not None else 0.0

    def _notch_available(self):
        size = self.which == "size"
        value = self._value()
        return (slider_notch_at(size, value) is not None
                or can_save_slider_notch(size, value))

    def _stamp_picture(self):
        size = self.which == "size"
        value = self._value()
        if size:
            diameter = side_slider.size_to_pixels(value) * _zoom()
            alpha = 1.0
        else:
            diameter = side_slider.size_to_pixels(
                self.owner.size_from_brush()) * _zoom()
            alpha = max(0.02, min(1.0, value))
        limit = SLIDER_PANEL_SIDE - 16.0
        radius = max(1.5, min(limit / 2.0, diameter / 2.0))
        side = max(2, int(math.ceil(radius * 2.0)))
        if self.which == "opacity":
            side = max(6, side)
        key = (side, round(alpha, 3), _preset_key())
        if key != self._stamp_key or self._stamp is None:
            self._stamp_key = key
            self._stamp = brush_stamp_image(side, alpha)
        return self._stamp, radius

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(_ANTIALIAS, True)
        painter.setRenderHint(_SMOOTH_PIXMAP, True)
        full = QRectF(self.rect())
        # soft shadow
        for grow, alpha in ((6.0, 20), (3.0, 34)):
            painter.setPen(_NO_PEN)
            painter.setBrush(QColor(0, 0, 0, alpha))
            painter.drawRoundedRect(full.adjusted(grow, grow + 2.0, -grow, -grow + 2.0),
                                    22.0 + grow, 22.0 + grow)
        card = full.adjusted(1.0, 1.0, -1.0, -1.0)
        painter.setPen(QPen(PANEL_RIM, 1.0))
        painter.setBrush(PANEL_FILL)
        painter.drawRoundedRect(card, 22.0, 22.0)
        # live brush shape under the label, so the name stays readable
        stamp, radius = self._stamp_picture()
        centre = card.center()
        target = QRectF(centre.x() - radius, centre.y() - radius,
                        radius * 2.0, radius * 2.0)
        painter.drawPixmap(target, stamp, QRectF(stamp.rect()))
        # name and percent
        name = "Size" if self.which == "size" else "Opacity"
        percent = side_slider.shown_percent(self.which == "size", self._value())
        ink = (appearance.read_icon_color(self.owner.kind)
               if self.owner is not None else None) or PANEL_INK
        font = QFont(self.font())
        font.setPixelSize(17)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(ink)
        left = QRectF(card.left() + 16.0, card.top() + 6.0, 120.0, 32.0)
        painter.drawText(left, _ALIGN.AlignLeft | _ALIGN.AlignVCenter, name)
        width = QFontMetricsF(font).horizontalAdvance(name)
        font.setBold(False)
        painter.setFont(font)
        painter.drawText(left.adjusted(width + 4.0, 0, 0, 0),
                         _ALIGN.AlignLeft | _ALIGN.AlignVCenter,
                         " %d%%" % percent)
        # notch button
        size = self.which == "size"
        value = self._value()
        on_notch = slider_notch_at(size, value) is not None
        if on_notch or can_save_slider_notch(size, value):
            painter.setPen(QPen(ink, 2.2))
            rect = self._notch_rect
            centre = rect.center()
            painter.drawLine(QPointF(centre.x() - 8.0, centre.y()),
                             QPointF(centre.x() + 8.0, centre.y()))
            if not on_notch:
                painter.drawLine(QPointF(centre.x(), centre.y() - 8.0),
                                 QPointF(centre.x(), centre.y() + 8.0))
        painter.end()

    def mousePressEvent(self, event):
        if event.button() != _LEFT:
            return super().mousePressEvent(event)
        point = (event.position() if hasattr(event, "position")
                 else QPointF(event.pos()))
        if self._notch_rect.contains(point) and self._notch_available():
            size = self.which == "size"
            toggle_slider_notch(size, self._value())
            if self.track is not None:
                self.track.update()
            self.owner.sync_notches()
            self.update()
            event.accept()
            return
        event.accept()


class BrushEditor(FloatingSurface):
    """ProCraft-style slider bar: only the Size and Opacity tracks."""

    kind = "side_bar"
    icon_tint = True

    def __init__(self, parent):
        super().__init__(parent, horizontal=False)
        self.setStyleSheet(STYLE)
        self._syncing = False
        self._building = True
        self._icon_overrides = bar_settings.load_overrides(self.kind)
        self._default_icons = {}
        self._default_sources = {}
        self._borrowed = {}
        self._borrowed_edit = {}
        self._moved_out = set()
        self._moved_out_icons = set()
        self.peer = None
        self._bars = []
        self.size_track = _Track(self, "size")
        self.opacity_track = _Track(self, "opacity")
        self.tracks = {"size": self.size_track, "opacity": self.opacity_track}
        self.edit = bar_settings.EditMode(self, self.kind)
        for key, track in self.tracks.items():
            self.edit.register(key, track)
        self._layout_widgets()
        self.edit.load_order()
        self.panel = _SliderPanel(self)
        self._panel_track = None
        # A click anywhere outside the slider panel closes it.
        self._app = QApplication.instance()
        if self._app is not None:
            self._app.installEventFilter(self)
        self._timer = QTimer(self)
        self._timer.setInterval(160)
        self._timer.timeout.connect(self.sync)
        self._building = False
        self._timer.start()
        self.sync()

    # ------------------------------------------------------------- building
    def _layout_widgets(self):
        layout = self.body_layout
        direction = getattr(QBoxLayout, "Direction", QBoxLayout)
        layout.setDirection(direction.TopToBottom)
        layout.setContentsMargins(5, 6, 5, 6)
        layout.setSpacing(4)
        alignment = _ALIGN.AlignHCenter
        for widget in (self.size_track, self.opacity_track):
            layout.addWidget(widget, 0, alignment)
            layout.setAlignment(widget, _ALIGN.AlignCenter)
        self.adjustSize()

    # ------------------------------------------------------------- look
    def _apply_icon_colors(self):
        bar_settings.apply_icon_colors(self)

    def reload_appearance(self):
        super().reload_appearance()
        self._apply_icons()
        if self.panel.isVisible():
            self.panel.update()

    # -------------------------------------------------------- bar settings
    def bar_label(self):
        return "Slider bar"

    def _local_key_for(self, origin_kind, origin_key):
        for local_key, entry in self._borrowed.items():
            if (entry["origin"].kind == origin_kind
                    and entry["origin_key"] == origin_key):
                return local_key
        return None

    def icon_keys_for_edit(self, key):
        if key in self.tracks:
            return []
        return [key]

    def icon_label(self, key):
        if key in self._borrowed:
            return self._borrowed[key]["label"]
        return key

    def _button_for(self, key):
        entry = self._borrowed.get(key)
        return entry["button"] if entry is not None else None

    def icon_targets(self):
        targets = []
        for key, entry in self._borrowed.items():
            if key in self._moved_out_icons:
                continue
            targets.append((key, entry["label"], entry["button"]))
        return targets

    def default_button_icon(self, key):
        icon = self._default_icons.get(key)
        return icon if icon is not None else QIcon()

    def icon_tokens(self, key):
        entry = self._borrowed.get(key)
        if entry is not None:
            return entry["origin"].icon_tokens(entry["origin_key"])
        return [], []

    def _render_icon(self, key):
        bar_settings.render_icon(self, key, self._button_for(key))

    def _apply_icons(self):
        bar_settings.apply_icon_colors(self)

    def _after_layout(self):
        layout = self.body_layout
        for key in self.edit.order:
            widget = self.edit.items.get(key)
            if widget is not None and widget.parent() is self.body:
                layout.setAlignment(widget, _ALIGN.AlignCenter)

    def set_orientation(self, horizontal):
        self.horizontal = bool(horizontal)
        for track in self.tracks.values():
            if track.parent() is self.body:
                track.set_horizontal(self.horizontal)
        super().set_orientation(self.horizontal)
        layout = self.body_layout
        direction = getattr(QBoxLayout, "Direction", QBoxLayout)
        layout.setDirection(direction.LeftToRight if self.horizontal
                            else direction.TopToBottom)
        layout.setContentsMargins(5, 6, 5, 6)
        layout.setSpacing(4)
        layout.setAlignment(_ALIGN.AlignCenter)
        layout.invalidate()
        layout.activate()
        self.updateGeometry()
        self.adjustSize()

    # ------------------------------------------------------------- values
    def size_from_brush(self):
        pixels = bridge.brush_value("brushSize", 20.0)
        return side_slider.pixels_to_size(pixels)

    def apply_slider(self, which, value):
        """Apply a 0..1 slider value to the real Krita brush."""
        if which == "size":
            bridge.set_brush("setBrushSize", side_slider.size_to_pixels(value))
            self.size_track.set_value(value)
        else:
            bridge.set_brush("setPaintingOpacity", max(0.0, min(1.0, value)))
            self.opacity_track.set_value(value)
        if self.panel.isVisible():
            self.panel.refresh()

    def sync(self):
        if self._building:
            return
        if self.size_track._press is None:
            self.size_track.set_value(self.size_from_brush())
        if self.opacity_track._press is None:
            value = bridge.brush_value("paintingOpacity", 1.0)
            self.opacity_track.set_value(max(0.0, min(1.0, value)))
        if self.panel.isVisible():
            self.panel.refresh()

    def sync_notches(self):
        self.size_track.update()
        self.opacity_track.update()
        if self.panel.isVisible():
            self.panel.refresh()

    # ------------------------------------------------------------- panel
    def panel_shown_for(self, track):
        return self.panel.isVisible() and self._panel_track is track

    def show_panel(self, track):
        self._panel_track = track
        self.panel.set_slider(track.which, track)
        self.panel.cancel_fade()
        self._place_panel(track)
        self.panel.show()
        self.panel.raise_()
        self.panel.update()

    def close_panel(self):
        self.panel._hide_timer.stop()
        self.panel.hide()
        self._panel_track = None

    def fade_panel(self):
        self.panel.fade_out()

    def _place_panel(self, track):
        area = self.screen_area()
        geo = self.frameGeometry()
        panel = self.panel
        if self.horizontal or self.edge in ("top", "bottom"):
            corner = track.mapToGlobal(QPoint(0, 0))
            x = corner.x() + track.width() / 2.0 - panel.width() / 2.0
            if self.edge == "top":
                y = geo.bottom() + 1 + SLIDER_PANEL_GAP
            elif self.edge == "bottom":
                y = geo.top() - panel.height() - SLIDER_PANEL_GAP
            elif geo.center().y() > area.center().y():
                y = geo.top() - panel.height() - SLIDER_PANEL_GAP
            else:
                y = geo.bottom() + 1 + SLIDER_PANEL_GAP
        else:
            if self.edge == "right":
                x = geo.left() - panel.width() - SLIDER_PANEL_GAP
            elif self.edge == "left":
                x = geo.right() + 1 + SLIDER_PANEL_GAP
            elif geo.center().x() > area.center().x():
                x = geo.left() - panel.width() - SLIDER_PANEL_GAP
            else:
                x = geo.right() + 1 + SLIDER_PANEL_GAP
            top = track.mapToGlobal(QPoint(0, 0)).y()
            y = top - SLIDER_PANEL_RISE
        x = max(area.left() + 6, min(x, area.right() - panel.width() - 5))
        y = max(area.top() + 6, min(y, area.bottom() - panel.height() - 5))
        panel.move(QPoint(int(round(x)), int(round(y))))

    def on_moved(self):
        if self.panel.isVisible() and self._panel_track is not None:
            self._place_panel(self._panel_track)

    def mousePressEvent(self, event):
        # A click anywhere off the bar and its panel closes the panel.
        if self.panel.isVisible():
            self.close_panel()
        super().mousePressEvent(event)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.MouseButtonPress and self.panel.isVisible():
            point = (event.globalPosition().toPoint()
                     if hasattr(event, "globalPosition") else event.globalPos())
            inside = (self.panel.frameGeometry().contains(point)
                      or self.frameGeometry().contains(point))
            if not inside and QApplication.activePopupWidget() is None:
                self.close_panel()
        return super().eventFilter(obj, event)

    # ------------------------------------------------------------- surface
    def default_position(self):
        area = self.screen_area()
        return QPoint(area.left(), area.center().y() - 260)

    def present(self):
        super().present()
        self.edge = self.edge or "left"
        self.apply_edge()
        self.sync()

    def hideEvent(self, event):
        self.close_panel()
        super().hideEvent(event)

    def closeEvent(self, event):
        app = getattr(self, "_app", None)
        if app is not None:
            app.removeEventFilter(self)
            self._app = None
        self.close_panel()
        super().closeEvent(event)


# The side bar's older name, kept for callers that import it.
SideBar = BrushEditor
