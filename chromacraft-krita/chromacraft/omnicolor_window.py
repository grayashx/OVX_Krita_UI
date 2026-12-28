"""OmniColor Studio window: material-aware palettes beside ChromaCraft."""

from __future__ import annotations

import json
import math
import os
import tempfile
import time
from pathlib import Path

from .qt_compat import (
    DIALOG_ACCEPTED,
    FRAME_NOFRAME,
    MESSAGE_NO,
    MESSAGE_YES,
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QColor,
    QColorDialog,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QImage,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPainter,
    QPainterPath,
    QPen,
    QPushButton,
    QRectF,
    QScrollArea,
    QSizePolicy,
    QSlider,
    Qt,
    QTimer,
    QVBoxLayout,
    QWidget,
    pyqtSignal,
)

from . import omnicolor_engine as engine
from .chromacraft_widgets import BrandLogo, build_stylesheet, style_combo

BG = "#0f1115"
SURFACE = "#181b21"
SURFACE_2 = "#121419"
SURFACE_3 = "#222630"
BORDER = "#2a2f3a"
BORDER_HOVER = "#3f4656"
TEXT = "#f3f4f6"
MUTED = "#9ca3af"
ACCENT = "#4f8ff7"


class PreviewStrip(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(42)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._colors = ["#222630"] * 10

    def set_colors(self, colors):
        self._colors = list(colors) or ["#222630"]
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        count = max(1, len(self._colors))
        gap = 4.0
        width = self.width()
        height = self.height()
        seg = (width - gap * (count - 1)) / count
        for i, color in enumerate(self._colors):
            rect = QRectF(i * (seg + gap), 1, seg, height - 2)
            path = QPainterPath()
            path.addRoundedRect(rect, 6, 6)
            painter.fillPath(path, QColor(color))
            painter.setPen(QColor(255, 255, 255, 28))
            painter.drawPath(path)
        painter.end()


def _materials_path() -> Path:
    from .palette_storage import krita_data_dir

    override = os.environ.get("CHROMACRAFT_DATA_DIR")
    base = (Path(override) if override else krita_data_dir() / "chromacraft")
    return base / "omnicolor_materials.json"


def _linear_to_hex(value) -> str:
    if not isinstance(value, (list, tuple)) or len(value) < 3:
        value = [1.0, 1.0, 1.0]
    return engine.rgb_hex(engine.linear_to_srgb([float(x) for x in value[:3]]))


class SpherePreview(QWidget):
    """Painted sphere preview, ported from the reference HTML drawPreview().

    Every colored area comes from a swatch; the same anchor falloff, key
    light, bounce light and shade curve are used with the HTML's 700x700
    coordinate system.
    """

    clicked = pyqtSignal()
    COORD = 700.0
    STEP = 2

    ANCHORS = [
        (350, 350, 0, 270, 3.2), (150, 380, 0, 140), (190, 175, 2, 165),
        (385, 150, 3, 165), (540, 220, 8, 185), (570, 395, 9, 160),
        (540, 550, 6, 155), (340, 570, 5, 180), (165, 545, 4, 155),
        (340, 355, 1, 180),
    ]

    def __init__(self, size=220, parent=None, clickable=True):
        super().__init__(parent)
        self._items = []
        self._image = QImage()
        self._render_key = None
        self._show_fast = False
        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.setInterval(140)
        self._idle_timer.timeout.connect(self._upgrade_idle)
        self.setFixedSize(size, size)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setToolTip("Painted sphere preview \u2014 click to enlarge")

    def set_items(self, items, fast: bool = False):
        items = [dict(item) for item in (items or [])]
        key = tuple(item.get("hex") for item in items)
        self._items = items
        need_render = key != self._render_key or self._image.isNull()
        if fast:
            if need_render:
                self._render_key = key
                self._render(fast=True)
                self._show_fast = True
                self.update()
            self._idle_timer.start(140)
            return
        self._idle_timer.stop()
        if need_render or self._show_fast:
            self._render_key = key
            self._render(fast=False)
            self._show_fast = False
            self.update()

    def _upgrade_idle(self):
        if not self._show_fast:
            return
        # Never run the full sphere render while the pointer is down or a
        # render is still queued: a 150-200 ms block mid-drag feels frozen.
        busy = False
        try:
            busy = QApplication.mouseButtons() != Qt.MouseButton.NoButton
        except Exception:
            busy = False
        check = getattr(self, "_interaction_check", None)
        if not busy and callable(check):
            try:
                busy = bool(check())
            except Exception:
                busy = False
        if busy:
            self._idle_timer.start(140)
            return
        self._render(fast=False)
        self._show_fast = False
        self.update()

    def items(self):
        return list(self._items)

    def _hex_list(self):
        out = []
        for item in self._items:
            rgb = engine.hex_rgb(item.get("hex"))
            if rgb is not None:
                out.append(rgb)
        return out

    @staticmethod
    def _color_at(values, index):
        n = len(values)
        if n <= 0:
            return [0, 0, 0]
        pos = engine.js_round(index * (n - 1) / 9.0)
        pos = max(0, min(n - 1, pos))
        return values[pos]

    def _render(self, fast: bool = False):
        values = self._hex_list()
        if not values:
            self._image = QImage()
            return
        try:
            import numpy as np
        except Exception:
            np = None
        if np is not None:
            step = self.STEP * 4 if fast else self.STEP
            self._image = self._render_numpy(np, values, step)
        else:
            self._image = self._render_python(values)

    _GRIDS = {}

    @classmethod
    def _grid(cls, np, step=None):
        """Fixed geometry/shading grids, computed once per pixel step."""
        step = cls.STEP if step is None else step
        cached = cls._GRIDS.get(step)
        if cached is not None:
            return cached
        pixels = int(cls.COORD) // step
        # Sample the same 700 coordinate grid every step pixels.
        coords = np.arange(pixels, dtype=np.float64) * step
        xx, yy = np.meshgrid(coords, coords)
        distance = np.hypot(xx - 350.0, yy - 350.0)
        alpha = np.clip((300.0 - distance) * 1.5, 0.0, 1.0)
        alpha8 = np.clip(np.floor(alpha * 255.0 + 0.5), 0, 255).astype(np.uint8)
        dx = xx - 245.0
        dy = yy - 190.0
        u = dx * 0.82 - dy * 0.57
        v = dx * 0.57 + dy * 0.82
        light = np.exp(-0.5 * ((u / 64.0) ** 2 + (v / 34.0) ** 2)) * 0.92
        rx = xx - 540.0
        ry = yy - 525.0
        ru = rx * 0.8 - ry * 0.6
        rv = rx * 0.6 + ry * 0.8
        bounce = np.exp(-0.5 * ((ru / 95.0) ** 2 + (rv / 70.0) ** 2)) * 0.3
        shade = (1.0 - 0.12 * (distance / 300.0) ** 3
                 - 0.06 * np.maximum(0.0, (yy - 350.0) / 300.0))
        anchor_count = len(cls.ANCHORS)
        ex = np.zeros((anchor_count, pixels), dtype=np.float64)
        ey = np.zeros((anchor_count, pixels), dtype=np.float64)
        for a, anchor in enumerate(cls.ANCHORS):
            ax, ay, _index, spread = anchor[:4]
            strength = anchor[4] if len(anchor) > 4 else 1.0
            # The falloff is separable: exp(a + b) = exp(a) * exp(b).
            ex[a] = strength * np.exp(-4.5 * (coords - ax) ** 2 / (2.0 * spread * spread))
            ey[a] = np.exp(-4.5 * (coords - ay) ** 2 / (2.0 * spread * spread))
        ey_t = ey.T
        denom = np.maximum(ey_t @ ex, 1e-12)
        mask = alpha8 > 0
        cached = (coords, alpha8, light, bounce, shade, ex, ey_t, denom, mask)
        cls._GRIDS[step] = cached
        return cached

    def _render_numpy(self, np, values, step=None):
        size = int(self.COORD) // (self.STEP if step is None else step)
        (coords, alpha8, light, bounce, shade,
         ex, ey_t, denom, mask) = self._grid(np, step)
        colors = np.array([[c * 255.0 for c in rgb] for rgb in values], dtype=np.float64)
        linear = np.array([engine.srgb_to_linear(rgb) for rgb in values], dtype=np.float64)
        anchor_count = len(self.ANCHORS)
        anchor_colors = np.zeros((anchor_count, 3), dtype=np.float64)
        for a, anchor in enumerate(self.ANCHORS):
            anchor_colors[a] = self._color_at(linear, anchor[2])
        mixed = np.empty((size, size, 3), dtype=np.float64)
        for channel in range(3):
            mixed[:, :, channel] = ey_t @ (ex * anchor_colors[:, channel][:, None])
        # Only pixels inside the sphere are visible; skip the rest.
        lin = mixed[mask] / denom[mask, None] * shade[mask, None]
        encoded = np.where(lin <= 0.0031308, 12.92 * lin,
                           1.055 * np.power(np.maximum(0.0, lin), 1.0 / 2.4) - 0.055)
        value = 255.0 * encoded
        value = value * (1.0 - light[mask, None]) + 255.0 * light[mask, None]
        reflection = np.array(self._color_at(colors, 6), dtype=np.float64)
        rgb = value * (1.0 - bounce[mask, None]) + reflection[None, :] * bounce[mask, None]
        rgb = np.clip(rgb, 0.0, 255.0)
        # QImage ARGB32_Premultiplied: bytes are B, G, R, A with RGB premultiplied.
        premul = rgb * (alpha8[mask] / 255.0)[:, None]
        out = np.zeros((size, size, 4), dtype=np.uint8)
        out[:, :, 3] = alpha8
        out[mask, 0] = np.clip(np.floor(premul[:, 2] + 0.5), 0, 255)
        out[mask, 1] = np.clip(np.floor(premul[:, 1] + 0.5), 0, 255)
        out[mask, 2] = np.clip(np.floor(premul[:, 0] + 0.5), 0, 255)
        data = out.tobytes()
        image = QImage(data, size, size, size * 4,
                       QImage.Format.Format_ARGB32_Premultiplied)
        return image.copy()

    def _render_python(self, values):
        # No numpy: same math on a smaller grid, scaled to the 700 grid.
        size = 175
        step = self.COORD / size
        colors = [[c * 255.0 for c in rgb] for rgb in values]
        linear = [engine.srgb_to_linear(rgb) for rgb in values]
        anchors = []
        for anchor in self.ANCHORS:
            ax, ay, index, spread = anchor[:4]
            strength = anchor[4] if len(anchor) > 4 else 1.0
            anchors.append((ax, ay, self._color_at(linear, index),
                            2.0 * spread * spread, strength))
        reflection = self._color_at(colors, 6)
        data = bytearray(size * size * 4)
        for py in range(size):
            y = (py + 0.5) * step
            for px in range(size):
                x = (px + 0.5) * step
                distance = math.hypot(x - 350.0, y - 350.0)
                alpha = min(1.0, max(0.0, (300.0 - distance) * 1.5))
                if alpha <= 0.0:
                    continue
                mixed = [0.0, 0.0, 0.0]
                total = 0.0
                for ax, ay, color, spread, strength in anchors:
                    weight = strength * math.exp(
                        -4.5 * ((x - ax) ** 2 + (y - ay) ** 2) / spread)
                    total += weight
                    mixed[0] += color[0] * weight
                    mixed[1] += color[1] * weight
                    mixed[2] += color[2] * weight
                dx, dy = x - 245.0, y - 190.0
                u = dx * 0.82 - dy * 0.57
                v = dx * 0.57 + dy * 0.82
                light = math.exp(-0.5 * ((u / 64.0) ** 2 + (v / 34.0) ** 2)) * 0.92
                rx, ry = x - 540.0, y - 525.0
                ru = rx * 0.8 - ry * 0.6
                rv = rx * 0.6 + ry * 0.8
                bounce = math.exp(-0.5 * ((ru / 95.0) ** 2 + (rv / 70.0) ** 2)) * 0.3
                shade = (1.0 - 0.12 * (distance / 300.0) ** 3
                         - 0.06 * max(0.0, (y - 350.0) / 300.0))
                index = (py * size + px) * 4
                for channel in range(3):
                    value = mixed[channel] / total * shade
                    value = 255.0 * (12.92 * value if value <= 0.0031308
                                     else 1.055 * value ** (1.0 / 2.4) - 0.055)
                    value = value * (1.0 - light) + 255.0 * light
                    value = value * (1.0 - bounce) + reflection[channel] * bounce
                    value = min(255.0, max(0.0, value))
                    premul = value * alpha
                    data[index + (2 - channel)] = int(math.floor(premul + 0.5))
                data[index + 3] = int(math.floor(alpha * 255.0 + 0.5))
        image = QImage(bytes(data), size, size, size * 4,
                       QImage.Format.Format_ARGB32_Premultiplied)
        return image.copy()

    def paintEvent(self, event):
        if self._image.isNull():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.drawImage(self.rect(), self._image)
        painter.end()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class PreviewDialog(QDialog):
    """The enlarged sphere preview (same image, 520 px)."""

    def __init__(self, items, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Preview")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.addWidget(SpherePreview(520, self, clickable=False))
        widget = layout.itemAt(0).widget()
        widget.set_items(items)
        close = QPushButton("Close")
        close.setProperty("cc", "btn")
        close.clicked.connect(self.accept)
        layout.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)


class _SwatchChip(QFrame):
    """Painted colour block: no stylesheet parse on every colour change."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._color = QColor("#222630")
        self.setMinimumHeight(64)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_color(self, hex_value: str):
        color = QColor(hex_value)
        if color != self._color:
            self._color = color
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 7, 7)
        painter.fillPath(path, self._color)
        painter.setPen(QPen(QColor(BORDER), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.end()


class SwatchCard(QFrame):
    copyRequested = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty("cc", "subcard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMinimumHeight(148)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(9, 9, 9, 9)
        layout.setSpacing(4)
        self.chip = _SwatchChip()
        layout.addWidget(self.chip, 1)
        self.name_label = QLabel("")
        self.name_label.setWordWrap(True)
        self.name_label.setStyleSheet("color: #f3f4f6; font-size: 11px; font-weight: 700; background: transparent; border: none;")
        layout.addWidget(self.name_label)
        self.relation_label = QLabel("")
        self.relation_label.setStyleSheet("color: #9ca3af; font-size: 10px; background: transparent; border: none;")
        layout.addWidget(self.relation_label)
        self.hex_label = QLabel("")
        self.hex_label.setStyleSheet("color: #f3f4f6; font-family: 'DejaVu Sans Mono', 'Consolas', monospace; font-size: 11px; background: transparent; border: none;")
        layout.addWidget(self.hex_label)
        self._hex = "#000000"
        self._name = None
        self._relation = None
        self._shown_hex = None
        self._tip = None

    def set_item(self, name: str, relation: str, hex_value: str):
        self._hex = hex_value
        if hex_value != self._shown_hex:
            self._shown_hex = hex_value
            self.chip.set_color(hex_value)
            if self.hex_label.text() != hex_value:
                self.hex_label.setText(hex_value)
        if name != self._name:
            self._name = name
            self.name_label.setText(name)
        if relation != self._relation:
            self._relation = relation
            self.relation_label.setText(relation)
        tip = f"{name} · {hex_value} — click to copy"
        if tip != self._tip:
            self._tip = tip
            self.setToolTip(tip)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.copyRequested.emit(self._hex)
        super().mouseReleaseEvent(event)


class MaterialEditorDialog(QDialog):
    """Add or edit a material profile (port of the HTML material editor)."""

    RANGE_FIELDS = [
        ("Diffuse weight", "diffuse_weight", 0.0, 1.0, 0.01),
        ("Diffuse roughness", "diffuse_roughness", 0.0, 1.0, 0.01),
        ("Surface roughness", "roughness", 0.0, 1.0, 0.01),
        ("Specular level", "specular_weight", 0.0, 1.0, 0.01),
        ("Metallic behavior", "metalness", 0.0, 1.0, 0.01),
        ("Subsurface weight", "subsurface_weight", 0.0, 1.0, 0.01),
        ("Transmission weight", "transmission_weight", 0.0, 1.0, 0.01),
        ("Sheen weight", "sheen_weight", 0.0, 1.0, 0.01),
        ("Sheen roughness", "sheen_roughness", 0.0, 1.0, 0.01),
        ("Anisotropy", "anisotropy", -0.99, 0.99, 0.01),
        ("Clear coat weight", "coat_weight", 0.0, 1.0, 0.01),
        ("Coat roughness", "coat_roughness", 0.0, 1.0, 0.01),
        ("Emission accent weight (stylized)", "emission_weight", 0.0, 1.0, 0.01),
        ("Micro-relief (stored only; not rendered)", "micro_relief", 0.0, 1.0, 0.01),
    ]
    NUMBER_FIELDS = [
        ("Index of refraction (IOR)", "ior"),
        ("Mean free path (mm; informational)", "mean_free_path_mm"),
        ("Thickness (mm)", "thickness_mm"),
        ("Anisotropy angle (degrees)", "anisotropy_angle_degrees"),
        ("Coat IOR", "coat_ior"),
        ("Thin-film thickness (nm; stored only)", "thin_film_thickness_nm"),
    ]
    COLOR_FIELDS = [
        ("F0 / conductor tint", "f0_color", "f0_linear", [0.04, 0.04, 0.04]),
        ("Subsurface tint", "subsurface_color", "subsurface_color_linear", [1.0, 0.55, 0.43]),
        ("Transmission tint", "transmission_color", "transmission_color_linear", [1.0, 1.0, 1.0]),
        ("Sheen tint", "sheen_color", "sheen_color_linear", [1.0, 1.0, 1.0]),
        ("Coat tint", "coat_color", "coat_color_linear", [1.0, 1.0, 1.0]),
        ("Emission tint", "emission_color", "emission_color_linear", [1.0, 1.0, 1.0]),
    ]
    TRIPLET_FIELDS = [
        ("Conductor n (R,G,B)", "conductor_n", "0, 0, 0"),
        ("Conductor k (R,G,B)", "conductor_k", "0, 0, 0"),
        ("Absorption \u03c3a (R,G,B)", "absorption_mm_inv", "0, 0, 0"),
        ("Scattering \u03c3s (R,G,B)", "scattering_mm_inv", "1, 1, 1"),
    ]

    def __init__(self, editing_id, existing, parent=None):
        super().__init__(parent)
        self.editing_id = editing_id
        self.existing = existing or {}
        self.result_data = None
        self.setWindowTitle("Edit custom material" if editing_id
                            else "Add a custom material")
        self.setMinimumWidth(620)
        self.setMinimumHeight(520)
        self.setStyleSheet(build_stylesheet())
        self.fields = {}
        self.color_values = {}
        self._build_ui()

    def _field_label(self, text):
        label = QLabel(text)
        label.setStyleSheet(f"color: {MUTED}; font-size: 11px;")
        return label

    def _line(self, text, value):
        edit = QLineEdit(str(value) if value not in (None, "") else "")
        edit.setPlaceholderText(text)
        return edit

    def _build_ui(self):
        profile = dict(self.existing.get("profile") or engine.default_custom_profile())
        label_value = self.existing.get("label") or ""
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 14)
        outer.setSpacing(10)
        title = QLabel("Edit custom material" if self.editing_id
                       else "Add a custom material")
        title.setProperty("cc", "h1")
        outer.addWidget(title)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(FRAME_NOFRAME)
        body = QWidget()
        body.setStyleSheet("background: transparent;")
        grid = QGridLayout(body)
        grid.setContentsMargins(0, 0, 6, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        row = 0

        def add_pair(column, label_text, widget):
            nonlocal row
            box = QVBoxLayout()
            box.setContentsMargins(0, 0, 0, 0)
            box.setSpacing(3)
            box.addWidget(self._field_label(label_text))
            box.addWidget(widget)
            grid.addLayout(box, row, column)

        self.name_edit = self._line("e.g. Weathered copper", label_value)
        self.name_edit.setMaxLength(70)
        add_pair(0, "Material name", self.name_edit)
        self.family_combo = QComboBox()
        style_combo(self.family_combo)
        for value, label in engine.FAMILIES:
            self.family_combo.addItem(label, value)
        idx = self.family_combo.findData(profile.get("family", "synthetic"))
        if idx >= 0:
            self.family_combo.setCurrentIndex(idx)
        add_pair(1, "Family", self.family_combo)
        row += 1
        self.subtype_edit = self._line("generic", profile.get("subtype") or "generic")
        self.subtype_edit.setMaxLength(60)
        add_pair(0, "Subtype", self.subtype_edit)
        self.variant_edit = self._line("artist-default",
                                       profile.get("variant") or "artist-default")
        self.variant_edit.setMaxLength(60)
        add_pair(1, "Physical / artistic variant", self.variant_edit)
        row += 1
        self.hint_label = QLabel("Choose a family. Name suggestions are deterministic and can be overridden.")
        self.hint_label.setWordWrap(True)
        self.hint_label.setStyleSheet(f"color: {MUTED}; font-size: 11px;")
        grid.addWidget(self.hint_label, row, 0, 1, 2)
        row += 1
        self.name_edit.textEdited.connect(self._suggest_family)

        def section(title_text):
            nonlocal row
            heading = QLabel(title_text)
            heading.setStyleSheet(f"color: {TEXT}; font-size: 12px; font-weight: 700; padding-top: 6px;")
            grid.addWidget(heading, row, 0, 1, 2)
            row += 1

        section("Surface and reflection")
        pair_index = 0
        for label_text, key, lo, hi, step in self.RANGE_FIELDS[:5]:
            spin = QDoubleSpinBox()
            spin.setRange(lo, hi)
            spin.setSingleStep(step)
            spin.setDecimals(3)
            spin.setValue(float(profile.get(key, lo) or 0.0))
            self.fields[key] = spin
            add_pair(pair_index % 2, label_text, spin)
            if pair_index % 2 == 1:
                row += 1
            pair_index += 1
        scalar = self._line("1.5", profile.get("ior", 1.5))
        self.fields["ior"] = scalar
        add_pair(pair_index % 2, "Index of refraction (IOR)", scalar)
        row += 1

        for heading, keys in (
            ("Conductor Fresnel / F0", None),
            ("Subsurface and transmission", None),
            ("Sheen, anisotropy and coating", None),
        ):
            section(heading)
            if heading == "Conductor Fresnel / F0":
                items = [
                    ("f0_color", "F0 / conductor tint", "color"),
                    ("conductor_n", "Conductor n (R,G,B)", "triplet"),
                    ("conductor_k", "Conductor k (R,G,B)", "triplet"),
                ]
            elif heading == "Subsurface and transmission":
                items = [
                    ("subsurface_weight", "Subsurface weight", "range"),
                    ("subsurface_color", "Subsurface tint", "color"),
                    ("transmission_weight", "Transmission weight", "range"),
                    ("transmission_color", "Transmission tint", "color"),
                    ("mean_free_path_mm", "Mean free path (mm; informational)", "number"),
                    ("thickness_mm", "Thickness (mm)", "number"),
                    ("absorption_mm_inv", "Absorption \u03c3a (R,G,B)", "triplet"),
                    ("scattering_mm_inv", "Scattering \u03c3s (R,G,B)", "triplet"),
                ]
            else:
                items = [
                    ("sheen_weight", "Sheen weight", "range"),
                    ("sheen_color", "Sheen tint", "color"),
                    ("sheen_roughness", "Sheen roughness", "range"),
                    ("anisotropy", "Anisotropy", "range"),
                    ("anisotropy_angle_degrees", "Anisotropy angle (degrees)", "number"),
                    ("coat_weight", "Clear coat weight", "range"),
                    ("coat_roughness", "Coat roughness", "range"),
                    ("coat_ior", "Coat IOR", "number"),
                    ("coat_color", "Coat tint", "color"),
                    ("emission_weight", "Emission accent weight (stylized)", "range"),
                    ("emission_color", "Emission tint", "color"),
                    ("thin_film_thickness_nm", "Thin-film thickness (nm; stored only)", "number"),
                    ("micro_relief", "Micro-relief (stored only; not rendered)", "range"),
                ]
            pair_index = 0
            for key, label_text, kind in items:
                if kind == "color":
                    source_key = {
                        "f0_color": "f0_linear",
                        "subsurface_color": "subsurface_color_linear",
                        "transmission_color": "transmission_color_linear",
                        "sheen_color": "sheen_color_linear",
                        "coat_color": "coat_color_linear",
                        "emission_color": "emission_color_linear",
                    }[key]
                    default = {
                        "f0_linear": [0.04, 0.04, 0.04],
                        "subsurface_color_linear": [1.0, 0.55, 0.43],
                    }.get(source_key, [1.0, 1.0, 1.0])
                    value = profile.get(source_key)
                    if not isinstance(value, (list, tuple)) or len(value) < 3:
                        value = default
                    hex_value = _linear_to_hex(value)
                    self.color_values[key] = hex_value
                    button = QPushButton()
                    button.setFixedSize(72, 28)
                    button.setCursor(Qt.CursorShape.PointingHandCursor)
                    button.setStyleSheet(
                        f"QPushButton {{ background: {hex_value}; border: 1px solid {BORDER_HOVER}; border-radius: 6px; }}")
                    button.clicked.connect(
                        lambda _checked=False, k=key, b=button: self._pick_color(k, b))
                    widget = button
                elif kind == "triplet":
                    value = profile.get(key)
                    text = ", ".join(str(x) for x in value) if isinstance(value, (list, tuple)) else ""
                    widget = self._line("0, 0, 0", text)
                    self.fields[key] = widget
                elif kind == "range":
                    bounds = {
                        "subsurface_weight": (0, 1), "transmission_weight": (0, 1),
                        "sheen_weight": (0, 1), "sheen_roughness": (0, 1),
                        "anisotropy": (-0.99, 0.99), "coat_weight": (0, 1),
                        "coat_roughness": (0, 1), "emission_weight": (0, 1),
                        "micro_relief": (0, 1),
                    }.get(key, (0, 1))
                    spin = QDoubleSpinBox()
                    spin.setRange(bounds[0], bounds[1])
                    spin.setSingleStep(0.01)
                    spin.setDecimals(3)
                    spin.setValue(float(profile.get(key, 0.0) or 0.0))
                    self.fields[key] = spin
                    widget = spin
                else:
                    widget = self._line("", profile.get(key, "") if key != "thin_film_thickness_nm"
                                        else ("" if profile.get(key) is None else profile.get(key)))
                    self.fields[key] = widget
                add_pair(pair_index % 2, label_text, widget)
                if pair_index % 2 == 1:
                    row += 1
                pair_index += 1
            if pair_index % 2 == 1:
                row += 1

        note = QLabel("Custom values are user-defined unless you attach a verified source. "
                      "Fresnel, GGX and Beer\u2013Lambert are evaluated; dipole diffusion is a "
                      "canonical-sample approximation.")
        note.setWordWrap(True)
        note.setStyleSheet(f"color: {MUTED}; font-size: 11px;")
        grid.addWidget(note, row, 0, 1, 2)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.setProperty("cc", "btn")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Save material")
        save.setProperty("cc", "btnPrimary")
        save.clicked.connect(self._save)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        outer.addLayout(buttons)

    def _suggest_family(self, text):
        suggestion = engine.classify_material_name(text)
        family_label = engine.FAMILY_LABELS.get(suggestion["family"], suggestion["family"])
        self.hint_label.setText(
            f"Suggested family: {family_label} ({int(round(suggestion['confidence'] * 100))}% confidence). "
            f"{suggestion['reason']} You can override it.")
        if suggestion["confidence"] >= 0.7:
            idx = self.family_combo.findData(suggestion["family"])
            if idx >= 0:
                self.family_combo.setCurrentIndex(idx)

    def _pick_color(self, key, button):
        initial = QColor(self.color_values.get(key, "#FFFFFF"))
        colour = QColorDialog.getColor(initial, self, "Choose tint")
        if colour.isValid():
            hex_value = engine.rgb_hex([colour.redF(), colour.greenF(), colour.blueF()])
            self.color_values[key] = hex_value
            button.setStyleSheet(
                f"QPushButton {{ background: {hex_value}; border: 1px solid {BORDER_HOVER}; border-radius: 6px; }}")

    @staticmethod
    def _read_triplet(text, label):
        raw = str(text or "").strip()
        if not raw:
            return None
        try:
            values = [float(part) for part in raw.split(",")]
        except ValueError:
            raise ValueError(f"{label} must be three non-negative comma-separated numbers.")
        if len(values) != 3 or any(not math.isfinite(v) or v < 0 for v in values):
            raise ValueError(f"{label} must be three non-negative comma-separated numbers.")
        return values

    @staticmethod
    def _slug(text):
        import re
        import unicodedata

        normal = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
        slug = re.sub(r"[^a-z0-9]+", "-", normal.lower()).strip("-")[:40]
        return slug or "custom-material"

    def _save(self):
        try:
            name = self.name_edit.text().strip()
            if not name:
                raise ValueError("Material name is required.")
            base = dict(self.existing.get("profile") or engine.default_custom_profile())
            base["family"] = self.family_combo.currentData() or "synthetic"
            base["subtype"] = self.subtype_edit.text().strip() or "generic"
            base["variant"] = self.variant_edit.text().strip() or "artist-default"
            for key, widget in self.fields.items():
                if isinstance(widget, QDoubleSpinBox):
                    base[key] = float(widget.value())
                else:
                    text = widget.text().strip()
                    if key in ("conductor_n", "conductor_k", "absorption_mm_inv",
                               "scattering_mm_inv"):
                        label = {
                            "conductor_n": "Conductor n", "conductor_k": "Conductor k",
                            "absorption_mm_inv": "Absorption",
                            "scattering_mm_inv": "Scattering",
                        }[key]
                        base[key] = self._read_triplet(text, label)
                    elif key in ("mean_free_path_mm", "thickness_mm",
                                 "anisotropy_angle_degrees", "coat_ior", "ior"):
                        label = {
                            "mean_free_path_mm": "Mean free path (mm)",
                            "thickness_mm": "Thickness (mm)",
                            "anisotropy_angle_degrees": "Anisotropy angle (degrees)",
                            "coat_ior": "Coating IOR",
                            "ior": "IOR",
                        }[key]
                        if text == "":
                            base.pop(key, None)
                        else:
                            try:
                                value = float(text)
                            except ValueError:
                                raise ValueError(f"{label} must be a number.")
                            if not math.isfinite(value):
                                raise ValueError(f"{label} must be a finite number.")
                            if value < 0:
                                raise ValueError(f"{label} cannot be negative.")
                            base[key] = value
                    elif key == "thin_film_thickness_nm":
                        if text == "":
                            base[key] = None
                        else:
                            try:
                                value = float(text)
                            except ValueError:
                                raise ValueError(
                                    "Thin-film thickness must be a number of nanometres, or empty.")
                            if not math.isfinite(value) or value < 0:
                                raise ValueError(
                                    "Thin-film thickness must be a non-negative number of nanometres, or empty.")
                            base[key] = value
                    else:
                        base[key] = text
            for key, _label, source_key, _default in self.COLOR_FIELDS:
                hex_value = self.color_values.get(key, "#FFFFFF")
                rgb = engine.hex_rgb(hex_value) or [1.0, 1.0, 1.0]
                base[source_key] = engine.srgb_to_linear(rgb)
            engine.valid_profile(base)
            material_id = self.editing_id or (
                f"{self._slug(name)}-{int(time.time() * 1000):x}")
            base["id"] = material_id
            self.result_data = (material_id, name, base)
            self.accept()
        except Exception as exc:
            QMessageBox.warning(self, "Material editor", str(exc))


class OmniColorStudioWindow(QWidget):
    switchRequested = pyqtSignal()

    def __init__(self, base_hex="#E86E85", parent=None):
        super().__init__(parent)
        self.setObjectName("ccRoot")
        self.setWindowTitle("OmniColor Studio - Material Palette Engine")
        self.setWindowFlags(Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setMinimumSize(820, 580)
        self.resize(1120, 720)
        self.setStyleSheet(build_stylesheet())

        self.base_hex = (engine.rgb_hex(engine.hex_rgb(base_hex)) if engine.hex_rgb(base_hex) else "#E86E85")
        self.style_id = "whimsical"
        self.profile_id = "neutral-diffuse"
        self.custom_profiles = {}
        self._materials_load_error = None
        self._materials_corrupt = False
        self._profile_entries = {}
        self._load_materials()
        self.light_power = 40
        self.depth_value = 28
        self.shift_value = 30
        self.use_light = False
        self.light_color = "#FFE3A1"
        self.use_ambient = False
        self.ambient_color = "#4EC9BD"
        self._palette = []
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._hide_toast)
        # Coalesce slider and drag updates to at most one render per frame.
        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(16)
        self._render_timer.timeout.connect(self._flush_render)
        self._last_summary = None
        self._build_ui()
        check = getattr(self, "sphere_preview", None)
        if check is not None:
            check._interaction_check = self._render_timer.isActive
        self._report_materials_load_error()
        self.render_all()

    # ------------------------------------------------------------------ helpers
    def _make_button(self, text: str, kind: str = "btn", tooltip: str = "") -> QPushButton:
        button = QPushButton(text)
        button.setProperty("cc", kind)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        if tooltip:
            button.setToolTip(tooltip)
        return button

    def _section_label(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setProperty("cc", "section")
        return label

    def _style_color_button(self, button: QPushButton, hex_value: str):
        button.setStyleSheet(
            f"QPushButton {{ background: {hex_value}; border: 1px solid {BORDER_HOVER}; border-radius: 7px; }}"
            f"QPushButton:hover {{ border: 1px solid {ACCENT}; }}"
        )

    def _make_color_button(self, hex_value: str, tooltip: str, callback) -> QPushButton:
        button = QPushButton()
        button.setFixedSize(44, 32)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setToolTip(tooltip)
        self._style_color_button(button, hex_value)
        button.clicked.connect(callback)
        return button

    def _make_slider(self, minimum: int, maximum: int, value: int, label: str, formatter):
        box = QVBoxLayout()
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(4)
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        title = QLabel(label)
        title.setStyleSheet(f"color: {MUTED}; font-size: 12px; background: transparent;")
        value_label = QLabel(formatter(value))
        value_label.setStyleSheet(f"color: {TEXT}; font-size: 11px; font-weight: 600; background: transparent;")
        head.addWidget(title)
        head.addStretch(1)
        head.addWidget(value_label)
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(minimum, maximum)
        slider.setValue(value)
        slider.setCursor(Qt.CursorShape.PointingHandCursor)
        previous_text = [value_label.text()]
        def _update_label(v):
            text = formatter(int(v))
            if text != previous_text[0]:
                previous_text[0] = text
                value_label.setText(text)
        slider.valueChanged.connect(_update_label)
        box.addLayout(head)
        box.addWidget(slider)
        return box, slider, value_label

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QWidget()
        header.setObjectName("ccHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(24, 12, 24, 12)
        header_layout.setSpacing(10)
        header_layout.addWidget(BrandLogo())
        title = QLabel("OmniColor Studio")
        title.setProperty("cc", "h1")
        header_layout.addWidget(title)
        badge = QLabel("MATERIAL ENGINE")
        badge.setProperty("cc", "badge")
        header_layout.addWidget(badge)
        header_layout.addStretch(1)
        self.back_btn = self._make_button("ChromaCraft", "btn", "Switch back to the ChromaCraft harmony engine")
        self.copy_all_btn = self._make_button("Copy HEX", "btn", "Copy every swatch name and HEX code")
        self.add_layer_btn = self._make_button("Add as Layer", "btnPrimary", "Add the generated colors to a new transparent layer in the bottom-right corner of the canvas")
        header_layout.addWidget(self.back_btn)
        header_layout.addWidget(self.copy_all_btn)
        header_layout.addWidget(self.add_layer_btn)
        root.addWidget(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(FRAME_NOFRAME)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setStyleSheet("background: transparent;")
        outer = QHBoxLayout(content)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addStretch(1)
        container = QWidget()
        container.setMaximumWidth(1180)
        container.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        main = QHBoxLayout(container)
        main.setContentsMargins(22, 22, 22, 22)
        main.setSpacing(20)
        outer.addWidget(container, 100)
        outer.addStretch(1)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        # Left column ------------------------------------------------------
        left_widget = QWidget()
        left_widget.setFixedWidth(352)
        left_widget.setStyleSheet("background: transparent;")
        left = QVBoxLayout(left_widget)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(14)

        color_card = QFrame()
        color_card.setProperty("cc", "card")
        color_layout = QVBoxLayout(color_card)
        color_layout.setContentsMargins(16, 16, 16, 16)
        color_layout.setSpacing(10)
        color_layout.addWidget(self._section_label("COLOR & STYLE"))

        base_label = QLabel("Base color or HEX code")
        base_label.setStyleSheet(f"color: {MUTED}; font-size: 12px; background: transparent;")
        color_layout.addWidget(base_label)
        color_row = QHBoxLayout()
        color_row.setContentsMargins(0, 0, 0, 0)
        color_row.setSpacing(8)
        self.base_color_btn = self._make_color_button(self.base_hex, "Choose base color", self._choose_base_color)
        color_row.addWidget(self.base_color_btn)
        hex_frame = QFrame()
        hex_frame.setProperty("cc", "hexwrap")
        hex_layout = QHBoxLayout(hex_frame)
        hex_layout.setContentsMargins(10, 2, 10, 2)
        self.hex_input = QLineEdit(self.base_hex.upper())
        self.hex_input.setMaxLength(7)
        self.hex_input.setPlaceholderText("#E86E85")
        self.hex_input.setFixedHeight(34)
        self.hex_input.setStyleSheet(f"background: transparent; border: none; color: {TEXT}; font-family: 'DejaVu Sans Mono', 'Consolas', monospace; font-size: 13px;")
        self.hex_input.setToolTip("Edit the base color HEX code")
        hex_layout.addWidget(self.hex_input)
        color_row.addWidget(hex_frame, 1)
        color_layout.addLayout(color_row)

        style_label = QLabel("Style")
        style_label.setStyleSheet(f"color: {MUTED}; font-size: 12px; background: transparent;")
        color_layout.addWidget(style_label)
        self.style_combo = QComboBox()
        style_combo(self.style_combo)
        for sid, label in engine.STYLE_LABELS:
            self.style_combo.addItem(label, sid)
        self.style_combo.setToolTip("Palette scaffold style")
        color_layout.addWidget(self.style_combo)

        material_label = QLabel("Material")
        material_label.setStyleSheet(f"color: {MUTED}; font-size: 12px; background: transparent;")
        color_layout.addWidget(material_label)
        self.material_combo = QComboBox()
        style_combo(self.material_combo)
        self.material_combo.setMaxVisibleItems(22)
        self._populate_materials()
        self.material_combo.setToolTip("Material profile applied to the palette")
        color_layout.addWidget(self.material_combo)

        material_actions = QHBoxLayout()
        material_actions.setContentsMargins(0, 0, 0, 0)
        material_actions.setSpacing(6)
        self.add_material_btn = self._make_button("+ Add Material", "btn", "Create a custom material profile")
        self.edit_material_btn = self._make_button("Edit", "btn", "Edit the selected custom material")
        self.delete_material_btn = self._make_button("Delete", "btn", "Delete the selected custom material")
        material_actions.addWidget(self.add_material_btn)
        material_actions.addWidget(self.edit_material_btn)
        material_actions.addWidget(self.delete_material_btn)
        material_actions.addStretch(1)
        color_layout.addLayout(material_actions)

        material_library = QHBoxLayout()
        material_library.setContentsMargins(0, 0, 0, 0)
        material_library.setSpacing(12)
        self.export_materials_btn = self._make_button("Export custom materials", "btnSm", "Save your custom material library to a JSON file")
        self.import_materials_btn = self._make_button("Import materials", "btnSm", "Load custom material profiles from a JSON file")
        material_library.addWidget(self.export_materials_btn)
        material_library.addWidget(self.import_materials_btn)
        material_library.addStretch(1)
        color_layout.addLayout(material_library)
        self.material_status = QLabel("")
        self.material_status.setWordWrap(True)
        self.material_status.setStyleSheet(f"color: {MUTED}; font-size: 11px; background: transparent;")
        color_layout.addWidget(self.material_status)
        left.addWidget(color_card)

        lighting_card = QFrame()
        lighting_card.setProperty("cc", "card")
        lighting = QVBoxLayout(lighting_card)
        lighting.setContentsMargins(16, 16, 16, 16)
        lighting.setSpacing(10)
        lighting.addWidget(self._section_label("LIGHTING & SHADING"))

        light_row = QHBoxLayout()
        light_row.setContentsMargins(0, 0, 0, 0)
        light_row.setSpacing(8)
        self.use_light_cb = QCheckBox("Light color")
        self.use_light_cb.setStyleSheet(f"QCheckBox {{ color: {TEXT}; font-size: 12px; background: transparent; spacing: 8px; }}")
        self.use_light_cb.setCursor(Qt.CursorShape.PointingHandCursor)
        self.light_color_btn = self._make_color_button(self.light_color, "Choose light color", self._choose_light_color)
        light_row.addWidget(self.use_light_cb)
        light_row.addStretch(1)
        light_row.addWidget(self.light_color_btn)
        lighting.addLayout(light_row)

        ambient_row = QHBoxLayout()
        ambient_row.setContentsMargins(0, 0, 0, 0)
        ambient_row.setSpacing(8)
        self.use_ambient_cb = QCheckBox("Ambient color")
        self.use_ambient_cb.setStyleSheet(f"QCheckBox {{ color: {TEXT}; font-size: 12px; background: transparent; spacing: 8px; }}")
        self.use_ambient_cb.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ambient_color_btn = self._make_color_button(self.ambient_color, "Choose ambient color", self._choose_ambient_color)
        ambient_row.addWidget(self.use_ambient_cb)
        ambient_row.addStretch(1)
        ambient_row.addWidget(self.ambient_color_btn)
        lighting.addLayout(ambient_row)

        def light_text(v):
            word = "Soft" if v < 34 else ("Medium" if v < 73 else "Intense")
            return f"{word} · {v}%"

        def depth_text(v):
            word = "Soft" if v < 40 else ("Medium" if v < 72 else "Deep")
            return f"{word} · {v}%"

        light_box, self.light_slider, _ = self._make_slider(0, 100, self.light_power, "Light intensity", light_text)
        lighting.addLayout(light_box)
        depth_box, self.depth_slider, _ = self._make_slider(0, 100, self.depth_value, "Shadow depth", depth_text)
        lighting.addLayout(depth_box)
        shift_box, self.shift_slider, _ = self._make_slider(10, 55, self.shift_value, "Color variation", lambda v: f"{v}°")
        lighting.addLayout(shift_box)
        left.addWidget(lighting_card)

        hint = QLabel("Style builds the palette scaffold. Material and lighting shape each swatch.")
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {MUTED}; font-size: 11px; background: transparent; padding: 2px 2px;")
        left.addWidget(hint)
        left.addStretch(1)
        main.addWidget(left_widget)

        # Right column -----------------------------------------------------
        right_widget = QWidget()
        right_widget.setStyleSheet("background: transparent;")
        right = QVBoxLayout(right_widget)
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(10)

        preview_card = QFrame()
        preview_card.setProperty("cc", "card")
        preview_card_layout = QVBoxLayout(preview_card)
        preview_card_layout.setContentsMargins(16, 16, 16, 16)
        preview_card_layout.setSpacing(8)
        preview_card_layout.addWidget(self._section_label("PREVIEW"))
        preview_row = QHBoxLayout()
        preview_row.setContentsMargins(0, 0, 0, 0)
        preview_row.addStretch(1)
        self.sphere_preview = SpherePreview(220)
        preview_row.addWidget(self.sphere_preview)
        preview_row.addStretch(1)
        preview_card_layout.addLayout(preview_row)
        right.addWidget(preview_card)

        results_head = QHBoxLayout()
        results_head.setContentsMargins(0, 0, 0, 0)
        results_head.addWidget(self._section_label("GENERATED PALETTE"))
        results_head.addStretch(1)
        self.summary_label = QLabel("")
        self.summary_label.setStyleSheet(f"color: {MUTED}; font-size: 11px; background: transparent;")
        results_head.addWidget(self.summary_label)
        right.addLayout(results_head)

        self.preview_strip = PreviewStrip()
        right.addWidget(self.preview_strip)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        self.cards = []
        for i in range(10):
            card = SwatchCard()
            card.copyRequested.connect(self._copy_swatch)
            grid.addWidget(card, i // 5, i % 5)
            self.cards.append(card)
        for col in range(5):
            grid.setColumnStretch(col, 1)
        right.addLayout(grid)
        note = QLabel("Click a swatch to copy its HEX. Add as Layer adds the generated colors to a new transparent layer on the canvas.")
        note.setWordWrap(True)
        note.setStyleSheet(f"color: {MUTED}; font-size: 11px; background: transparent; padding-top: 4px;")
        right.addWidget(note)
        right.addStretch(1)
        main.addWidget(right_widget, 1)

        self.toast = QLabel("Copied to clipboard")
        self.toast.setProperty("cc", "toast")
        self.toast.setParent(self)
        self.toast.hide()

        # Signals ----------------------------------------------------------
        self.back_btn.clicked.connect(self.switchRequested.emit)
        self.copy_all_btn.clicked.connect(self._copy_all)
        self.add_layer_btn.clicked.connect(self.add_as_layer)
        self.style_combo.currentIndexChanged.connect(self._on_style_changed)
        self.material_combo.currentIndexChanged.connect(self._on_material_changed)
        self.add_material_btn.clicked.connect(self._add_material)
        self.edit_material_btn.clicked.connect(self._edit_material)
        self.delete_material_btn.clicked.connect(self._delete_material)
        self.export_materials_btn.clicked.connect(self._export_materials)
        self.import_materials_btn.clicked.connect(self._import_materials)
        self.sphere_preview.clicked.connect(self._open_preview)
        self.hex_input.textEdited.connect(self._on_hex_edited)
        self.hex_input.editingFinished.connect(self._on_hex_finished)
        self.use_light_cb.toggled.connect(self._on_lighting_toggled)
        self.use_ambient_cb.toggled.connect(self._on_lighting_toggled)
        self.light_slider.valueChanged.connect(self._on_slider_changed)
        self.depth_slider.valueChanged.connect(self._on_slider_changed)
        self.shift_slider.valueChanged.connect(self._on_slider_changed)
        self.light_slider.sliderMoved.connect(self._on_slider_changed)
        self.depth_slider.sliderMoved.connect(self._on_slider_changed)
        self.shift_slider.sliderMoved.connect(self._on_slider_changed)

    def _populate_materials(self):
        self.material_combo.blockSignals(True)
        self.material_combo.clear()
        current_family = None
        entries = engine.all_profiles(self.custom_profiles)
        self._profile_entries = {entry["id"]: entry for entry in entries}
        for entry in entries:
            family = entry["family"]
            if current_family is not None and family != current_family:
                self.material_combo.insertSeparator(self.material_combo.count())
            current_family = family
            label = entry["label"] + (" \u00b7 Custom" if entry.get("custom") else "")
            self.material_combo.addItem(label, entry["id"])
        idx = self.material_combo.findData(self.profile_id)
        if idx < 0:
            self.profile_id = "neutral-diffuse"
            idx = self.material_combo.findData(self.profile_id)
        if idx >= 0:
            self.material_combo.setCurrentIndex(idx)
        self.material_combo.blockSignals(False)
        self._sync_material_buttons()

    # ---------------------------------------------------- material library
    def _load_materials(self):
        self._materials_load_error = None
        self._materials_corrupt = False
        self.custom_profiles = {}
        path = _materials_path()
        if not path.exists():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            self._materials_corrupt = True
            self._materials_load_error = (
                f"Could not read the custom materials file: {exc}. "
                "The file was kept and a copy is made before the next save.")
            return
        if not isinstance(data, dict):
            self._materials_corrupt = True
            self._materials_load_error = (
                "The custom materials file has an unexpected format. "
                "The file was kept and a copy is made before the next save.")
            return
        profiles = data.get("profiles")
        if not isinstance(profiles, dict):
            if profiles is not None:
                self._materials_load_error = (
                    "Some invalid custom materials were skipped.")
            profiles = {}
        valid = {}
        skipped = 0
        for pid, entry in profiles.items():
            try:
                if (not isinstance(pid, str) or not isinstance(entry, dict)
                        or not isinstance(entry.get("label"), str)
                        or not isinstance(entry.get("profile"), dict)):
                    raise ValueError("bad entry")
                profile = dict(entry["profile"])
                profile["id"] = pid
                engine.valid_profile(profile)
                valid[pid] = {
                    "label": entry["label"][:70],
                    "profile": profile,
                    "provenance": entry.get("provenance")
                    or "UNSOURCED, ARTIST DEFAULT",
                }
            except Exception:
                skipped += 1
        self.custom_profiles = valid
        if skipped and not self._materials_load_error:
            self._materials_load_error = (
                f"Skipped {skipped} invalid custom material profile(s).")
        active = data.get("active")
        if isinstance(active, str) and (active in engine.BUILTINS
                                        or active in self.custom_profiles):
            self.profile_id = active

    def _report_materials_load_error(self):
        if self._materials_load_error:
            self._show_material_status(self._materials_load_error, True)

    def _save_materials(self) -> bool:
        path = _materials_path()
        data = {"schema_version": 1, "profiles": self.custom_profiles,
                "active": self.profile_id}
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if self._materials_corrupt and path.exists():
                backup = path.with_name(path.name + ".corrupt")
                if not backup.exists():
                    import shutil
                    shutil.copy2(str(path), str(backup))
            fd, temp_name = tempfile.mkstemp(prefix="omnicolor-", suffix=".json",
                                             dir=str(path.parent))
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump(data, handle, ensure_ascii=False, indent=2)
                os.replace(temp_name, path)
            except Exception:
                try:
                    os.unlink(temp_name)
                except OSError:
                    pass
                raise
            self._materials_corrupt = False
            self._materials_load_error = None
            return True
        except Exception as exc:
            self._show_material_status(f"Could not save custom materials: {exc}", True)
            return False

    def _show_material_status(self, message: str, error: bool = False):
        colour = "#ef7d7d" if error else "#8fd18f"
        self.material_status.setStyleSheet(
            f"color: {colour}; font-size: 11px; background: transparent;")
        self.material_status.setText(message)

    def _is_custom(self, profile_id=None) -> bool:
        pid = self.profile_id if profile_id is None else profile_id
        return pid in self.custom_profiles

    def _sync_material_buttons(self):
        if not hasattr(self, "edit_material_btn"):
            return
        custom = self._is_custom()
        self.edit_material_btn.setEnabled(custom)
        self.delete_material_btn.setEnabled(custom)

    def _material_entry(self, profile_id=None):
        pid = self.profile_id if profile_id is None else profile_id
        entry = self._profile_entries.get(pid)
        if entry is not None:
            return entry
        builtin = engine.BUILTINS.get(pid)
        if builtin is not None:
            return {"id": pid, "label": builtin.get("label", pid),
                    "family": builtin.get("profile", {}).get("family", "synthetic"),
                    "profile": builtin.get("profile", {}), "custom": False}
        custom = self.custom_profiles.get(pid)
        if custom is not None:
            return {"id": pid, "label": custom.get("label", pid),
                    "family": custom.get("profile", {}).get("family", "synthetic"),
                    "profile": custom.get("profile", {}), "custom": True}
        return None

    def _add_material(self):
        self._open_material_editor(None)

    def _edit_material(self):
        if self._is_custom():
            self._open_material_editor(self.profile_id)

    def _open_material_editor(self, editing_id):
        existing = self.custom_profiles.get(editing_id) if editing_id else None
        dialog = MaterialEditorDialog(editing_id, existing, self)
        if dialog.exec() != DIALOG_ACCEPTED:
            return
        material_id, label, profile = dialog.result_data
        old_profiles = dict(self.custom_profiles)
        old_profile_id = self.profile_id
        self.custom_profiles[material_id] = {
            "label": label, "profile": profile,
            "provenance": "UNSOURCED, ARTIST DEFAULT \u2014 user-created custom profile",
        }
        self.profile_id = material_id
        if not self._save_materials():
            self.custom_profiles = old_profiles
            self.profile_id = old_profile_id
            return
        self._populate_materials()
        self.render_all()
        self._show_material_status(f"{label} saved and selected.")

    def _delete_material(self):
        if not self._is_custom():
            return
        entry = self.custom_profiles.get(self.profile_id) or {}
        label = entry.get("label", self.profile_id)
        answer = QMessageBox.question(
            self, "Delete material",
            f"Delete custom material \u201c{label}\u201d?",
            MESSAGE_YES | MESSAGE_NO)
        if answer != MESSAGE_YES:
            return
        old_profiles = dict(self.custom_profiles)
        removed_id = self.profile_id
        self.custom_profiles.pop(self.profile_id, None)
        self.profile_id = "neutral-diffuse"
        if not self._save_materials():
            self.custom_profiles = old_profiles
            self.profile_id = removed_id
            return
        self._populate_materials()
        self.render_all()
        self._show_material_status("Custom material deleted.")

    def _export_materials(self):
        path, _filter = QFileDialog.getSaveFileName(
            self, "Export custom materials", "omnicolor-custom-materials.json",
            "JSON files (*.json)")
        if not path:
            return
        try:
            payload = {"schema_version": 1, "profiles": self.custom_profiles}
            Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
            self._show_material_status(
                f"Exported {len(self.custom_profiles)} material profile(s).")
        except Exception as exc:
            self._show_material_status(f"Export failed: {exc}", True)

    def _import_materials(self):
        path, _filter = QFileDialog.getOpenFileName(
            self, "Import materials", "", "JSON files (*.json)")
        if not path:
            return
        try:
            def _no_duplicate_keys(pairs):
                result = {}
                for key, value in pairs:
                    if key in result:
                        raise ValueError(f"Duplicate key: {key}")
                    result[key] = value
                return result

            data = json.loads(Path(path).read_text(encoding="utf-8"),
                              object_pairs_hook=_no_duplicate_keys)
            incoming = data.get("profiles", data) if isinstance(data, dict) else data
            if not isinstance(incoming, dict):
                raise ValueError("Invalid material library JSON.")
            pending = {}
            for pid, entry in incoming.items():
                if (not isinstance(pid, str) or not pid.strip()
                        or not isinstance(entry, dict)
                        or not isinstance(entry.get("profile"), dict)
                        or not isinstance(entry.get("label"), str)):
                    raise ValueError(f"Invalid profile entry: {pid}")
                label = entry["label"].strip()
                if not label:
                    raise ValueError(f"Profile {pid} needs a label.")
                provenance = entry.get("provenance") or "UNSOURCED, ARTIST DEFAULT"
                if not isinstance(provenance, str):
                    raise ValueError(f"Profile {pid} has an invalid source note.")
                profile = dict(entry["profile"])
                profile["id"] = pid
                engine.valid_profile(profile)
                pending[pid] = {
                    "label": label[:70], "profile": profile,
                    "provenance": provenance,
                }
            replaced = len(set(pending) & set(self.custom_profiles))
            old_profiles = dict(self.custom_profiles)
            self.custom_profiles.update(pending)
            if not self._save_materials():
                self.custom_profiles = old_profiles
                return
            self._populate_materials()
            self.render_all()
            message = f"Imported {len(pending)} material profile(s)."
            if replaced:
                message += f" Replaced {replaced} existing profile(s)."
            self._show_material_status(message)
        except Exception as exc:
            self._show_material_status(f"Import failed: {exc}", True)

    def _open_preview(self):
        if not self._palette:
            return
        PreviewDialog(self._palette, self).exec()

    # ------------------------------------------------------------------ events
    def _on_style_changed(self, _index):
        sid = self.style_combo.currentData()
        if sid:
            self.style_id = sid
            self.render_all()

    def _on_material_changed(self, _index):
        pid = self.material_combo.currentData()
        if pid:
            old_id = self.profile_id
            self.profile_id = pid
            if not self._save_materials():
                self.profile_id = old_id
                self._populate_materials()
                return
            self._sync_material_buttons()
            self.render_all()

    def _on_hex_edited(self, text):
        raw = text.strip()
        rgb = engine.hex_rgb(raw)
        if rgb is not None:
            self.base_hex = engine.rgb_hex(rgb)
            self._style_color_button(self.base_color_btn, self.base_hex)
            self._schedule_render()

    def _on_hex_finished(self):
        raw = self.hex_input.text().strip()
        rgb = engine.hex_rgb(raw)
        if rgb is not None:
            self.base_hex = engine.rgb_hex(rgb)
            self.hex_input.setText(self.base_hex)
            self._style_color_button(self.base_color_btn, self.base_hex)
            self.render_all()
        else:
            self.hex_input.setText(self.base_hex)

    def _choose_color(self, initial: str, title: str):
        color = QColorDialog.getColor(QColor(initial), self, title)
        if color.isValid():
            return engine.rgb_hex([color.redF(), color.greenF(), color.blueF()])
        return None

    def _choose_base_color(self):
        picked = self._choose_color(self.base_hex, "Choose base color")
        if picked:
            self.base_hex = picked
            self.hex_input.setText(picked)
            self._style_color_button(self.base_color_btn, picked)
            self.render_all()

    def _choose_light_color(self):
        picked = self._choose_color(self.light_color, "Choose light color")
        if picked:
            self.light_color = picked
            self._style_color_button(self.light_color_btn, picked)
            self.render_all()

    def _choose_ambient_color(self):
        picked = self._choose_color(self.ambient_color, "Choose ambient color")
        if picked:
            self.ambient_color = picked
            self._style_color_button(self.ambient_color_btn, picked)
            self.render_all()

    def _on_lighting_toggled(self, _checked):
        self.use_light = self.use_light_cb.isChecked()
        self.use_ambient = self.use_ambient_cb.isChecked()
        self.render_all()

    def _on_slider_changed(self, _value=None):
        self.light_power = int(self.light_slider.value())
        self.depth_value = int(self.depth_slider.value())
        self.shift_value = int(self.shift_slider.value())
        self._schedule_render()

    def _schedule_render(self):
        if not self._render_timer.isActive():
            self._render_timer.start(16)

    def _flush_render(self):
        self._render_timer.stop()
        self.render_all()

    # ------------------------------------------------------------------ render
    def current_palette(self):
        return engine.generate_palette(
            base_hex=self.base_hex,
            style_id=self.style_id,
            profile_id=self.profile_id,
            light_power=self.light_power,
            depth_value=self.depth_value,
            shift_value=self.shift_value,
            use_light=self.use_light,
            light_color=self.light_color,
            use_ambient=self.use_ambient,
            ambient_color=self.ambient_color,
            custom_profiles=self.custom_profiles,
        )

    def render_all(self):
        self._render_timer.stop()
        was_updates = self.updatesEnabled()
        if was_updates:
            self.setUpdatesEnabled(False)
        try:
            palette = self.current_palette()
            self._palette = palette
            if not palette:
                return
            for card, item in zip(self.cards, palette):
                card.set_item(item["name"], item["relation"], item["hex"].upper())
            self.preview_strip.set_colors([item["hex"] for item in palette])
            # Draw a smaller sphere during updates; it sharpens when idle.
            self.sphere_preview.set_items(palette, fast=True)
            style_label = engine.STYLE_LABEL_BY_ID.get(self.style_id, self.style_id)
            profile = self._material_entry()
            material_label = profile["label"] if profile else self.profile_id
            summary = f"{style_label} · {material_label}"
            if summary != self._last_summary:
                self._last_summary = summary
                self.summary_label.setText(summary)
            self._sync_material_buttons()
        finally:
            if was_updates:
                self.setUpdatesEnabled(True)

    # ------------------------------------------------------------------ actions
    def _position_toast(self):
        if not hasattr(self, "toast") or not self.toast.isVisible():
            return
        self.toast.adjustSize()
        x = max(10, self.width() - self.toast.width() - 20)
        y = max(10, self.height() - self.toast.height() - 20)
        self.toast.move(x, y)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._position_toast()

    def show_toast(self, message: str):
        self.toast.setText(message)
        self.toast.adjustSize()
        self._position_toast()
        self.toast.show()
        self.toast.raise_()
        self._toast_timer.start(2400)

    def _hide_toast(self):
        self.toast.hide()

    def _copy_swatch(self, hex_value: str):
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(hex_value)
        self.show_toast(f"Copied {hex_value}")

    def _copy_all(self):
        text = "\n".join(f"{item['name']}: {item['hex'].upper()}" for item in self._palette)
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(text)
        self.show_toast("Copied palette HEX codes")

    def add_as_layer(self):
        from .canvas_layer import add_palette_layer, omnicolor_groups

        palette = self.current_palette()
        if not palette:
            self.show_toast("No colors to add.")
            return
        groups = omnicolor_groups(palette)
        cursor = getattr(getattr(Qt, "CursorShape", Qt), "WaitCursor")
        QApplication.setOverrideCursor(cursor)
        try:
            ok, result = add_palette_layer("OmniColor", groups)
        finally:
            QApplication.restoreOverrideCursor()
        if ok:
            self.show_toast(f"Added colors to a new layer: {result}")
        else:
            QMessageBox.warning(self, "Add as Layer", str(result))

    def closeEvent(self, event):
        try:
            self._toast_timer.stop()
        except Exception:
            pass
        super().closeEvent(event)
