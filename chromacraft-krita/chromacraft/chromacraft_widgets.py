"""Custom painted widgets and styling for ChromaCraft."""

from __future__ import annotations

import math
import typing

from .qt_compat import (
    FRAME_NOFRAME,
    QColor,
    QConicalGradient,
    QFont,
    QFrame,
    QHBoxLayout,
    QImage,
    QLabel,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPointF,
    QPushButton,
    QRectF,
    QSize,
    QSizePolicy,
    QSlider,
    Qt,
    QVBoxLayout,
    QWidget,
    pyqtSignal,
)

try:
    import numpy as _np
except Exception:  # numpy is optional; the scalar paths still work
    _np = None

from .color_math import (
    compute_rgb,
    get_luminance,
    hsv_to_rgb,
    perceptual_hsv_to_rgb,
    rgb_to_hex,
    wheel_angle_to_rgb_hue,
)
from .harmonies import get_offsets_for_mode

BG = "#0f1115"
SURFACE = "#181b21"
SURFACE_2 = "#121419"
SURFACE_3 = "#222630"
BORDER = "#2a2f3a"
BORDER_HOVER = "#3f4656"
TEXT = "#f3f4f6"
MUTED = "#9ca3af"
ACCENT = "#4f8ff7"
ACCENT_HOVER = "#3b7be0"


def _perceptual_rgb_numpy(np, rgb_hue, s, v):
    """Vector form of color_math.perceptual_hsv_to_rgb for image grids.

    It uses the same constants and the same 12-step bisection, so each cell
    matches the scalar function pixel for pixel.
    """
    rgb_hue, s, v = np.broadcast_arrays(
        np.asarray(rgb_hue, dtype=np.float64),
        np.asarray(s, dtype=np.float64),
        np.asarray(v, dtype=np.float64))
    shape = rgb_hue.shape
    hue = rgb_hue.ravel()
    target_c = (s * 0.32).ravel()
    L = (0.12 + v * 0.80).ravel()
    hrad = ((hue + 28) % 360) * (math.pi / 180.0)
    ca = np.cos(hrad)
    sb = np.sin(hrad)

    def lin_of(lum, chroma, cos_h, sin_h):
        a = chroma * cos_h
        b = chroma * sin_h
        l_ = lum + 0.3963377774 * a + 0.2158037573 * b
        m_ = lum - 0.1055613458 * a - 0.0638541728 * b
        s_ = lum - 0.0894841775 * a - 1.2914855480 * b
        l = l_ * l_ * l_
        m = m_ * m_ * m_
        ss = s_ * s_ * s_
        return np.stack((
            4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * ss,
            -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * ss,
            -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * ss,
        ), axis=-1)

    lin = lin_of(L, target_c, ca, sb)
    eps = 0.0005
    ok = np.all((lin >= -eps) & (lin <= 1 + eps), axis=-1)
    if not ok.all():
        # Only the out-of-gamut cells need the 12-step bisection.
        bad = np.nonzero(~ok)[0]
        Lb = L[bad]
        cab = ca[bad]
        sbb = sb[bad]
        lo = np.zeros(bad.shape[0], dtype=np.float64)
        hi = target_c[bad].copy()
        for _ in range(12):
            mid = (lo + hi) * 0.5
            midlin = lin_of(Lb, mid, cab, sbb)
            midok = np.all((midlin >= -eps) & (midlin <= 1 + eps), axis=-1)
            lo = np.where(midok, mid, lo)
            hi = np.where(midok, hi, mid)
        lin[bad] = lin_of(Lb, lo, cab, sbb)
    clamped = np.clip(lin, 0.0, 1.0)
    srgb = np.where(clamped <= 0.0031308, 12.92 * clamped,
                    1.055 * np.power(clamped, 1.0 / 2.4) - 0.055)
    rgb = np.floor(srgb * 255.0 + 0.5).astype(np.int32)
    rgb = np.clip(rgb, 0, 255)
    return rgb.reshape(shape + (3,))


def _hsv1_rgb_numpy(np, rgb_hue):
    """Vector form of color_math.hsv_to_rgb(rgb_hue, 1.0, 1.0)."""
    h = ((rgb_hue % 360.0) + 360.0) % 360.0
    c = np.ones_like(h)
    x = c * (1 - np.abs(((h / 60.0) % 2) - 1))
    zero = np.zeros_like(h)
    conds = [h < 60, h < 120, h < 180, h < 240, h < 300, h >= 300]
    r1 = np.select(conds, [c, x, zero, zero, x, c])
    g1 = np.select(conds, [x, c, c, x, zero, zero])
    b1 = np.select(conds, [zero, zero, x, c, c, x])
    rgb = np.stack((
        np.floor(r1 * 255.0 + 0.5),
        np.floor(g1 * 255.0 + 0.5),
        np.floor(b1 * 255.0 + 0.5),
    ), axis=-1).astype(np.int32)
    return np.clip(rgb, 0, 255)


def style_combo(combo) -> None:
    """Give a combo box its own stylesheet so the popup list is opaque in Krita."""
    combo.setStyleSheet(
        f"""
QComboBox {{
    background: {SURFACE_2};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 8px 10px;
    font-size: 13px;
    combobox-popup: 0;
}}
QComboBox:focus {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background-color: {SURFACE_2};
    color: {TEXT};
    border: 1px solid {BORDER};
    selection-background-color: {ACCENT};
    selection-color: #ffffff;
    outline: 0;
}}
QComboBox[cc="compact"] {{
    padding: 5px 8px;
    font-size: 11px;
}}
"""
    )


def build_stylesheet() -> str:
    return f"""
QWidget#ccRoot {{
    background: {BG};
    color: {TEXT};
    font-family: "Segoe UI", "Roboto", "Inter", "DejaVu Sans", sans-serif;
    font-size: 13px;
}}
QWidget#ccHeader {{
    background: {SURFACE};
    border-bottom: 1px solid {BORDER};
}}
QFrame[cc="card"] {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 12px;
}}
QFrame[cc="subcard"] {{
    background: {SURFACE_2};
    border: 1px solid {BORDER};
    border-radius: 10px;
}}
QFrame[cc="sliderGroup"] {{
    background: {SURFACE_2};
    border: 1px solid {BORDER};
    border-radius: 8px;
}}
QFrame[cc="toneBox"] {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 7px;
}}
QFrame[cc="hexwrap"] {{
    background: {SURFACE_2};
    border: 1px solid {BORDER};
    border-radius: 8px;
}}
QFrame[cc="hexwrap"] QLineEdit {{
    background: transparent;
    border: none;
    padding: 4px 0px;
    font-family: "DejaVu Sans Mono", "Consolas", monospace;
    font-size: 13px;
    color: {TEXT};
}}
QLabel[cc="h1"] {{
    font-size: 16px;
    font-weight: 700;
    color: {TEXT};
}}
QLabel[cc="badge"] {{
    font-size: 11px;
    color: {MUTED};
    background: {SURFACE_2};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 2px 8px;
}}
QLabel[cc="section"] {{
    font-size: 12px;
    font-weight: 700;
    color: {MUTED};
}}
QLabel[cc="muted"] {{ color: {MUTED}; }}
QLabel[cc="small"] {{ font-size: 11px; color: {MUTED}; }}
QLabel[cc="footnote"] {{ font-size: 10px; color: {MUTED}; }}
QLabel[cc="tiny"] {{ font-size: 9px; color: {MUTED}; }}
QLabel[cc="strongMono"] {{
    color: {TEXT};
    font-family: "DejaVu Sans Mono", "Consolas", monospace;
    font-size: 12px;
}}
QLabel[cc="monoSmall"] {{
    color: {TEXT};
    font-family: "DejaVu Sans Mono", "Consolas", monospace;
    font-size: 11px;
}}
QLabel[cc="ratioSummary"] {{
    color: {TEXT};
    font-family: "DejaVu Sans Mono", "Consolas", monospace;
    font-size: 11px;
}}
QLabel[cc="toast"] {{
    background: #1f2430;
    border: 1px solid {ACCENT};
    border-radius: 8px;
    color: #ffffff;
    padding: 10px 16px;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton[cc="btn"] {{
    background: {SURFACE_3};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 7px;
    padding: 7px 12px;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton[cc="btn"]:hover {{
    border-color: {BORDER_HOVER};
    background: #2a2f3c;
}}
QPushButton[cc="btnPrimary"] {{
    background: {ACCENT};
    color: #ffffff;
    border: 1px solid {ACCENT};
    border-radius: 7px;
    padding: 7px 12px;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton[cc="btnPrimary"]:hover {{
    background: {ACCENT_HOVER};
    border-color: {ACCENT_HOVER};
}}
QPushButton[cc="btnSm"] {{
    background: {SURFACE_3};
    color: {MUTED};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 600;
}}
QPushButton[cc="btnSm"]:hover {{
    color: {TEXT};
    border-color: {BORDER_HOVER};
}}
QPushButton[cc="segbtn"] {{
    background: transparent;
    border: none;
    color: {MUTED};
    font-size: 11px;
    font-weight: 600;
    padding: 6px 4px;
    border-radius: 5px;
}}
QPushButton[cc="segbtn"]:hover {{ color: {TEXT}; }}
QPushButton[cc="segbtn"]:checked {{
    background: {ACCENT};
    color: #ffffff;
}}
QFrame[cc="segmented"] {{
    background: {SURFACE_2};
    border: 1px solid {BORDER};
    border-radius: 8px;
}}
QComboBox {{
    background: {SURFACE_2};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 8px 10px;
    font-size: 13px;
}}
QComboBox:focus {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QSlider::groove:horizontal {{
    height: 4px;
    background: {BORDER};
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: {ACCENT};
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    background: {TEXT};
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
}}
QSlider::handle:horizontal:hover {{ background: #ffffff; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: #2a2f3a; border-radius: 5px; min-height: 24px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: #2a2f3a; border-radius: 5px; min-width: 24px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QToolButton[cc="plus"] {{
    background: {SURFACE_3};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 5px;
    font-size: 14px;
    font-weight: 700;
    padding: 1px 7px;
}}
QToolButton[cc="plus"]:hover {{
    border-color: {ACCENT};
    background: #2a2f3c;
}}
"""


class BrandLogo(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(28, 28)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(1, 1, self.width() - 2, self.height() - 2)
        path = QPainterPath()
        path.addRoundedRect(rect, 7, 7)
        painter.setClipPath(path)
        gradient = QConicalGradient(self.width() / 2, self.height() / 2, 0)
        gradient.setColorAt(0.0, QColor("#ff3b30"))
        gradient.setColorAt(1 / 6, QColor("#ffcc00"))
        gradient.setColorAt(2 / 6, QColor("#34c759"))
        gradient.setColorAt(3 / 6, QColor("#00c7be"))
        gradient.setColorAt(4 / 6, QColor("#007aff"))
        gradient.setColorAt(5 / 6, QColor("#af52de"))
        gradient.setColorAt(1.0, QColor("#ff3b30"))
        painter.fillRect(rect, gradient)
        painter.setClipping(False)
        painter.setPen(QPen(QColor(255, 255, 255, 64), 2))
        painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 6, 6)
        painter.end()


class SegmentedControl(QFrame):
    changed = pyqtSignal(str)

    def __init__(self, options: typing.Sequence[typing.Tuple[str, str]], parent=None):
        super().__init__(parent)
        self.setProperty("cc", "segmented")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(3)
        self._buttons: typing.Dict[str, QPushButton] = {}
        self._value = options[0][0] if options else ""
        for value, label in options:
            button = QPushButton(label)
            button.setProperty("cc", "segbtn")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda checked=False, v=value: self._select(v, True))
            layout.addWidget(button, 1)
            self._buttons[value] = button
        if self._value:
            self._buttons[self._value].setChecked(True)

    def value(self) -> str:
        return self._value

    def set_value(self, value: str):
        if value in self._buttons and value != self._value:
            self._value = value
            for key, button in self._buttons.items():
                button.setChecked(key == value)

    def _select(self, value: str, emit: bool):
        if value not in self._buttons:
            return
        self._value = value
        for key, button in self._buttons.items():
            button.setChecked(key == value)
        if emit:
            self.changed.emit(value)


class ColorWheelCanvas(QWidget):
    changed = pyqtSignal()

    CANVAS_SIZE = 310
    OUTER_R = 145
    INNER_R = 115

    def __init__(self, generator, parent=None):
        super().__init__(parent)
        self.generator = generator
        self.setFixedSize(self.CANVAS_SIZE, self.CANVAS_SIZE)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self._drag_target: typing.Optional[str] = None
        self._ring_cache: typing.Dict[typing.Tuple[str, str], QImage] = {}
        self._square_cache: typing.Dict[typing.Tuple, QImage] = {}
        self._ring_image: typing.Optional[QImage] = None
        self._cx = self.CANVAS_SIZE / 2
        self._cy = self.CANVAS_SIZE / 2
        self._sq_half = int((self.INNER_R - 10) / math.sqrt(2))
        self._sq_left = self._cx - self._sq_half
        self._sq_top = self._cy - self._sq_half
        self._sq_size = self._sq_half * 2
        self._palette: typing.List[typing.Dict[str, typing.Any]] = []
        self._rebuild_ring()

    def set_palette(self, palette):
        self._palette = palette
        self.update()

    def rebuild_ring(self):
        self._rebuild_ring()

    def _ring_key(self):
        return self.generator.wheel_type, self.generator.color_space

    def _rebuild_ring(self):
        key = self._ring_key()
        cached = self._ring_cache.get(key)
        if cached is not None:
            self._ring_image = cached
            return
        size = self.CANVAS_SIZE
        cx = self._cx
        cy = self._cy
        inner_r = self.INNER_R
        outer_r = self.OUTER_R
        wheel_type = self.generator.wheel_type
        color_space = self.generator.color_space
        if _np is not None:
            try:
                image = self._ring_image_numpy(size, cx, cy, inner_r, outer_r,
                                               wheel_type, color_space)
                if len(self._ring_cache) > 6:
                    self._ring_cache.clear()
                self._ring_cache[key] = image
                self._ring_image = image
                return
            except Exception:
                pass
        image = QImage(size, size, QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.transparent)
        for y in range(size):
            dy = y - cy
            for x in range(size):
                dx = x - cx
                dist = math.hypot(dx, dy)
                if dist < inner_r - 1 or dist > outer_r + 1:
                    continue
                deg = math.atan2(dy, dx) * 180.0 / math.pi
                if deg < 0:
                    deg += 360.0
                rgb_hue = wheel_angle_to_rgb_hue(deg, wheel_type)
                if color_space == "oklch":
                    r, g, b = perceptual_hsv_to_rgb(rgb_hue, 0.95, 0.85)
                else:
                    r, g, b = hsv_to_rgb(rgb_hue, 1.0, 1.0)
                alpha = 255
                if dist < inner_r:
                    alpha = max(0, int((dist - (inner_r - 1)) * 255))
                if dist > outer_r:
                    alpha = max(0, int((outer_r + 1 - dist) * 255))
                image.setPixelColor(x, y, QColor(r, g, b, alpha))
        if len(self._ring_cache) > 6:
            self._ring_cache.clear()
        self._ring_cache[key] = image
        self._ring_image = image

    def _ring_image_numpy(self, size, cx, cy, inner_r, outer_r, wheel_type,
                          color_space):
        np = _np
        coords = np.arange(size, dtype=np.float64)
        xx, yy = np.meshgrid(coords, coords)
        dx = xx - cx
        dy = yy - cy
        dist = np.hypot(dx, dy)
        mask = (dist >= inner_r - 1) & (dist <= outer_r + 1)
        deg = np.degrees(np.arctan2(dy[mask], dx[mask]))
        deg = np.where(deg < 0, deg + 360.0, deg)
        if wheel_type == "ryb":
            stops_x = [0, 60, 120, 180, 240, 300, 360]
            stops_y = [0, 30, 60, 120, 240, 285, 360]
            rgb_hue = np.interp(deg % 360.0, stops_x, stops_y)
        else:
            rgb_hue = ((deg % 360.0) + 360.0) % 360.0
        if color_space == "oklch":
            rgb = _perceptual_rgb_numpy(
                np, rgb_hue,
                np.full_like(rgb_hue, 0.95),
                np.full_like(rgb_hue, 0.85))
        else:
            rgb = _hsv1_rgb_numpy(np, rgb_hue)
        d = dist[mask]
        alpha = np.full(d.shape, 255, dtype=np.int32)
        alpha = np.where(d < inner_r,
                         np.maximum(0, ((d - (inner_r - 1)) * 255).astype(np.int32)),
                         alpha)
        alpha = np.where(d > outer_r,
                         np.maximum(0, ((outer_r + 1 - d) * 255).astype(np.int32)),
                         alpha)
        out = np.zeros((size, size, 4), dtype=np.uint8)
        out[mask, 0] = rgb[:, 2]
        out[mask, 1] = rgb[:, 1]
        out[mask, 2] = rgb[:, 0]
        out[mask, 3] = alpha
        data = out.tobytes()
        return QImage(data, size, size, size * 4,
                      QImage.Format.Format_ARGB32).copy()

    def _square_image(self):
        g = self.generator
        if g.color_space == "hsv":
            return None
        rgb_hue = wheel_angle_to_rgb_hue(g.wheel_hue, g.wheel_type)
        key = ("oklch", g.wheel_type, round(g.wheel_hue, 1))
        cached = self._square_cache.get(key)
        if cached is not None:
            return cached
        sq_size = self._sq_size
        if _np is not None:
            try:
                np = _np
                axis = np.arange(sq_size, dtype=np.float64) / (sq_size - 1)
                s_grid, v_grid = np.meshgrid(axis, 1.0 - axis)
                rgb = _perceptual_rgb_numpy(
                    np, np.full_like(s_grid, rgb_hue), s_grid, v_grid)
                out = np.empty((sq_size, sq_size, 4), dtype=np.uint8)
                out[:, :, 0] = rgb[:, :, 2]
                out[:, :, 1] = rgb[:, :, 1]
                out[:, :, 2] = rgb[:, :, 0]
                out[:, :, 3] = 255
                data = out.tobytes()
                image = QImage(data, sq_size, sq_size, sq_size * 4,
                               QImage.Format.Format_ARGB32).copy()
                if len(self._square_cache) > 10:
                    self._square_cache.clear()
                self._square_cache[key] = image
                return image
            except Exception:
                pass
        image = QImage(sq_size, sq_size, QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.transparent)
        for y in range(sq_size):
            v_norm = 1 - y / (sq_size - 1)
            for x in range(sq_size):
                s_norm = x / (sq_size - 1)
                r, gg, b = perceptual_hsv_to_rgb(rgb_hue, s_norm, v_norm)
                image.setPixelColor(x, y, QColor(r, gg, b, 255))
        if len(self._square_cache) > 10:
            self._square_cache.clear()
        self._square_cache[key] = image
        return image

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if self._ring_image is not None:
            painter.drawImage(0, 0, self._ring_image)
        self._draw_square(painter)
        palette = self._palette
        ring_mid_r = (self.INNER_R + self.OUTER_R) / 2
        if len(palette) > 1:
            ring_order = sorted(palette, key=lambda item: item["wheelHue"])
            painter.save()
            painter.setPen(QPen(QColor(255, 255, 255, 115), 1.5))
            path = QPainterPath()
            for idx, item in enumerate(ring_order):
                rad = item["wheelHue"] * math.pi / 180.0
                rx = self._cx + ring_mid_r * math.cos(rad)
                ry = self._cy + ring_mid_r * math.sin(rad)
                if idx == 0:
                    path.moveTo(rx, ry)
                else:
                    path.lineTo(rx, ry)
            if len(ring_order) > 2:
                path.closeSubpath()
            painter.drawPath(path)
            painter.restore()
        for item in palette:
            rad = item["wheelHue"] * math.pi / 180.0
            rx = self._cx + ring_mid_r * math.cos(rad)
            ry = self._cy + ring_mid_r * math.sin(rad)
            self._draw_handle(painter, rx, ry, 8.5 if item["isPrimary"] else 5.5, item["isPrimary"])
        sv_x = self._sq_left + self.generator.s * self._sq_size
        sv_y = self._sq_top + (1 - self.generator.v) * self._sq_size
        self._draw_handle(painter, sv_x, sv_y, 7, True)
        painter.end()

    def _draw_square(self, painter: QPainter):
        g = self.generator
        rect = QRectF(self._sq_left, self._sq_top, self._sq_size, self._sq_size)
        if g.color_space == "hsv":
            pure = hsv_to_rgb(wheel_angle_to_rgb_hue(g.wheel_hue, g.wheel_type), 1.0, 1.0)
            sat_grad = QLinearGradient(self._sq_left, self._sq_top, self._sq_left + self._sq_size, self._sq_top)
            sat_grad.setColorAt(0, QColor("#FFFFFF"))
            sat_grad.setColorAt(1, QColor(*pure))
            painter.fillRect(rect, sat_grad)
            val_grad = QLinearGradient(self._sq_left, self._sq_top, self._sq_left, self._sq_top + self._sq_size)
            val_grad.setColorAt(0, QColor(0, 0, 0, 0))
            val_grad.setColorAt(1, QColor("#000000"))
            painter.fillRect(rect, val_grad)
        else:
            image = self._square_image()
            if image is not None:
                painter.drawImage(int(self._sq_left), int(self._sq_top), image)
        painter.setPen(QPen(QColor(255, 255, 255, 64), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(rect)

    def _draw_handle(self, painter: QPainter, x: float, y: float, radius: float, is_primary: bool):
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#FFFFFF"), 2.5 if is_primary else 2.0))
        painter.drawEllipse(QPointF(x, y), radius, radius)
        painter.setPen(QPen(QColor(0, 0, 0, 217), 1.0))
        painter.drawEllipse(QPointF(x, y), radius + 1.5, radius + 1.5)
        painter.restore()

    def _position(self, event):
        point = event.position()
        return float(point.x()), float(point.y())

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        x, y = self._position(event)
        dist = math.hypot(x - self._cx, y - self._cy)
        if self.INNER_R - 4 <= dist <= self.OUTER_R + 6:
            self._drag_target = "ring"
            self._update_from_pointer(x, y)
            event.accept()
        elif (
            self._sq_left <= x <= self._sq_left + self._sq_size
            and self._sq_top <= y <= self._sq_top + self._sq_size
        ):
            self._drag_target = "square"
            self._update_from_pointer(x, y)
            event.accept()

    def mouseMoveEvent(self, event):
        if not self._drag_target:
            return
        x, y = self._position(event)
        self._update_from_pointer(x, y)

    def mouseReleaseEvent(self, event):
        self._drag_target = None

    def _update_from_pointer(self, x: float, y: float):
        if self._drag_target == "ring":
            deg = math.atan2(y - self._cy, x - self._cx) * 180.0 / math.pi
            if deg < 0:
                deg += 360.0
            self.generator.wheel_hue = deg
            self.changed.emit()
        elif self._drag_target == "square":
            clamped_x = max(self._sq_left, min(self._sq_left + self._sq_size, x))
            clamped_y = max(self._sq_top, min(self._sq_top + self._sq_size, y))
            self.generator.s = (clamped_x - self._sq_left) / self._sq_size
            self.generator.v = 1 - (clamped_y - self._sq_top) / self._sq_size
            self.changed.emit()


class ColorBoxTile(QFrame):
    clicked = pyqtSignal()
    lockToggled = pyqtSignal(int)

    def __init__(self, index: int, parent=None):
        super().__init__(parent)
        self.index = index
        self.setObjectName("ccTile")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumSize(104, 84)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._bg = QColor("#222630")
        self._fg = ""
        self._texts = {}
        self._locked = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(6)
        self.role_label = QLabel()
        self.role_label.setStyleSheet("background: transparent; border: none; font-size: 10px; font-weight: 700;")
        self.lock_button = QPushButton("Lock")
        self.lock_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lock_button.setFixedHeight(20)
        self.lock_button.setStyleSheet(
            "QPushButton {\n"
            "    background: rgba(15, 17, 21, 115);\n"
            "    border: 1px solid rgba(255, 255, 255, 71);\n"
            "    color: #ffffff;\n"
            "    border-radius: 5px;\n"
            "    padding: 2px 6px;\n"
            "    font-size: 10px;\n"
            "    font-weight: 700;\n"
            "}\n"
            "QPushButton:hover { border-color: #ffffff; }\n"
            "QPushButton[locked=\"true\"] {\n"
            "    background: rgba(245, 158, 11, 230);\n"
            "    border-color: #fde68a;\n"
            "    color: #111827;\n"
            "}"
        )
        self.lock_button.clicked.connect(lambda: self.lockToggled.emit(self.index))
        top.addWidget(self.role_label, 1)
        top.addWidget(self.lock_button)
        layout.addLayout(top)
        layout.addStretch(1)
        self.hex_label = QLabel()
        self.hex_label.setStyleSheet("background: transparent; border: none; font-family: 'DejaVu Sans Mono', monospace; font-size: 13px; font-weight: 700;")
        layout.addWidget(self.hex_label)
        self.meta_label = QLabel()
        self.meta_label.setStyleSheet("background: transparent; border: none; font-family: 'DejaVu Sans Mono', monospace; font-size: 10px;")
        layout.addWidget(self.meta_label)
        self._label_bases = {
            label: label.styleSheet()
            for label in (self.role_label, self.hex_label, self.meta_label)
        }

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 9, 9)
        painter.fillPath(path, self._bg)
        border = QColor("#ffffff") if self.underMouse() else QColor(255, 255, 255, 56)
        painter.setPen(QPen(border, 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.end()

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def set_item(self, item):
        hex_value = item["hex"]
        rgb = item["rgb"]
        fg = "#111827" if get_luminance(*rgb) > 0.55 else "#F9FAFB"
        if hex_value != getattr(self, "_hex", None):
            self._hex = hex_value
            self._bg = QColor(hex_value)
            if self._fg:
                self.update()
        if fg != self._fg:
            self._fg = fg
            for label, base in self._label_bases.items():
                label.setStyleSheet(f"color: {fg}; {base}")
            self.update()
        texts = (
            (self.role_label, f"{item['role']['label']} {item['role']['pct']}%"),
            (self.hex_label, hex_value),
            (self.meta_label,
             f"{item['stepLabel']} · {int(round(item['wheelHue']))}°"),
            (self.lock_button, "Locked" if item["isLocked"] else "Lock"),
        )
        for widget, text in texts:
            if self._texts.get(widget) != text:
                self._texts[widget] = text
                widget.setText(text)
        locked = bool(item["isLocked"])
        if locked != self._locked:
            self._locked = locked
            self.lock_button.setProperty("locked", "true" if locked else "false")
            self.lock_button.style().unpolish(self.lock_button)
            self.lock_button.style().polish(self.lock_button)
        tip = f"Click to copy {hex_value}"
        if tip != getattr(self, "_tip", None):
            self._tip = tip
            self.setToolTip(tip)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


class VerticalRatioPreview(QWidget):
    copyRequested = pyqtSignal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(180)
        self.setMaximumHeight(180)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._items: typing.List[typing.Dict[str, typing.Any]] = []
        self._segment_rects: typing.List[typing.Tuple[QRectF, typing.Dict[str, typing.Any]]] = []
        self._pct_font = QFont(self.font())
        self._pct_font.setPixelSize(11)
        self._pct_font.setBold(True)
        self._pct_font.setFamily("DejaVu Sans Mono")
        self._meta_font = QFont(self.font())
        self._meta_font.setPixelSize(9)
        self._meta_font.setBold(True)
        self._tip = None

    def set_palette(self, palette):
        self._items = list(palette)
        tip = (
            "Palette distribution: "
            + ", ".join(f"{item['role']['label']} {item['role']['pct']}%" for item in self._items)
        )
        if tip != self._tip:
            self._tip = tip
            self.setToolTip(tip)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 8, 8)
        painter.setClipPath(clip)
        self._segment_rects = []
        y = 0.0
        total = sum(max(0, item["role"]["pct"]) for item in self._items) or 100
        height = self.height()
        for item in self._items:
            seg_h = height * max(0, item["role"]["pct"]) / total
            seg_rect = QRectF(0, y, self.width(), seg_h)
            painter.fillRect(seg_rect, QColor(item["hex"]))
            self._segment_rects.append((seg_rect, item))
            fg = QColor("#111827") if get_luminance(*item["rgb"]) > 0.55 else QColor("#F9FAFB")
            painter.setPen(fg)
            center_y = y + seg_h / 2
            painter.setFont(self._pct_font)
            pct_text = f"{item['role']['pct']}%"
            if seg_h >= 12:
                pct_y = center_y - (5 if item["role"]["pct"] >= 12 else -4)
                painter.drawText(QRectF(6, pct_y - 8, self.width() - 12, 16), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, pct_text)
            if item["role"]["pct"] >= 12 and seg_h >= 12:
                painter.setFont(self._meta_font)
                meta_text = f"{item['role']['label']} · {item['hex']}"
                painter.drawText(QRectF(6, center_y + 1, self.width() - 12, 14), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, meta_text)
            y += seg_h
        painter.setClipping(False)
        painter.setPen(QPen(QColor(255, 255, 255, 41), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect, 8, 8)
        painter.end()

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        y = event.position().y()
        for rect, item in self._segment_rects:
            if rect.top() <= y <= rect.bottom():
                self.copyRequested.emit(
                    item["hex"],
                    f"Copied {item['role']['label']} {item['hex']}",
                )
                event.accept()
                return


class SavedSwatchStrip(QWidget):
    clicked = pyqtSignal()

    def __init__(self, colors: typing.Sequence[str], parent=None):
        super().__init__(parent)
        self.colors = list(colors)
        self.setMinimumHeight(20)
        self.setMaximumHeight(20)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Click to load this palette")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if not self.colors:
            painter.end()
            return
        gap = 4
        width = self.width()
        count = len(self.colors)
        item_width = (width - gap * (count - 1)) / count if count else width
        x = 0.0
        for hex_value in self.colors:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(hex_value))
            painter.drawRoundedRect(QRectF(x, 0, max(1.0, item_width), 20), 4, 4)
            x += item_width + gap
        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()


class ProportionField(QWidget):
    valueChanged = pyqtSignal(int, int)

    def __init__(self, index: int, parent=None):
        super().__init__(parent)
        self.index = index
        self.setMinimumWidth(120)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(1)
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(5)
        self.chip = QLabel()
        self.chip.setFixedSize(9, 9)
        self.chip.setStyleSheet("border-radius: 3px; border: 1px solid rgba(127,127,127,77);")
        self.label = QLabel()
        self.label.setStyleSheet(f"color: {TEXT}; font-size: 10px; font-weight: 600;")
        self.output = QLabel()
        self.output.setStyleSheet(f"color: {TEXT}; font-family: 'DejaVu Sans Mono', monospace; font-size: 10px;")
        self.output.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        head.addWidget(self.chip, 0)
        head.addWidget(self.label, 1)
        head.addWidget(self.output, 0)
        layout.addLayout(head)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setSingleStep(1)
        self.slider.setPageStep(10)
        self.slider.setFixedHeight(15)
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.slider.valueChanged.connect(lambda value: self.valueChanged.emit(self.index, value))
        layout.addWidget(self.slider)
        self._chip_hex = None
        self._label_text = None
        self._output_text = None
        self._slider_value = None

    def set_item(self, item, preserve_value: bool = False):
        hex_value = item["hex"]
        if hex_value != self._chip_hex:
            self._chip_hex = hex_value
            self.chip.setStyleSheet(
                f"background-color: {hex_value}; border-radius: 3px; border: 1px solid rgba(127,127,127,77);"
            )
        label = item["role"]["label"]
        if label != self._label_text:
            self._label_text = label
            self.label.setText(label)
            self.slider.setAccessibleName(label + " palette proportion")
            self.slider.setToolTip(f"{label} palette proportion")
        output = f"{item['role']['pct']}% · {hex_value}"
        if output != self._output_text:
            self._output_text = output
            self.output.setText(output)
        if not preserve_value:
            pct = int(item["role"]["pct"])
            if self._slider_value != pct:
                self._slider_value = pct
                self.slider.blockSignals(True)
                self.slider.setValue(pct)
                self.slider.blockSignals(False)
