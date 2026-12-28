"""ColorDrop for Krita: drag a colour from Krita's colour holders onto the canvas.

The colour holders are the Wide Gamut selector's history patches, the popup
palette's colour ring and Krita's palette docker. Pressing a swatch and
dragging shows a colour dot; letting it go over the canvas fills the connected
area at that point with the colour, like ProCraft's ColorDrop. A plain click
keeps the normal Krita behaviour.

The `popup_history`, `wide_gamut_history` and `palette_colors` functions read
the same three colour sources directly; tools/live_probe.py uses them to
verify the sources exist.
"""

import math
import os
import re
import sys
import traceback
import zipfile

try:
    from PyQt6.QtCore import Qt, QObject, QPoint, QPointF, QRectF, QTimer
    from PyQt6.QtGui import QPainter, QColor, QPen, QPainterPath
    from PyQt6.QtWidgets import QWidget, QApplication
    from krita import Krita, ManagedColor, Selection
except ImportError:  # Krita 5
    from PyQt5.QtCore import Qt, QObject, QPoint, QPointF, QRectF, QTimer
    from PyQt5.QtGui import QPainter, QColor, QPen, QPainterPath
    from PyQt5.QtWidgets import QWidget, QApplication
    from krita import Krita, ManagedColor, Selection

from ..core import bridge
from ..core.log import log
from ..core.surface import FloatingSurface, arrow_cursor, push_cursor
from .shape import canvas_to_image

SLOP = 8.0
MAX_PER_ROW = 16
SWATCH = 16
THRESHOLD = 0.5

_LEFT = getattr(Qt, "MouseButton", Qt).LeftButton
_NO_PEN = getattr(getattr(Qt, "PenStyle", Qt), "NoPen")
_NO_BRUSH = getattr(getattr(Qt, "BrushStyle", Qt), "NoBrush")
_ANTIALIAS = getattr(getattr(QPainter, "RenderHint", QPainter), "Antialiasing")


# ------------------------------------------------------------------ sources
def _attr(text, name):
    match = re.search(r'%s="([^"]+)"' % name, text)
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def _colors_from_xml(text):
    result = []
    for tag in re.findall(r"<RGB\b[^>]*>", text):
        r, g, b = _attr(tag, "r"), _attr(tag, "g"), _attr(tag, "b")
        if r is None or g is None or b is None:
            continue
        colour = QColor(int(round(max(0.0, min(1.0, r)) * 255)),
                        int(round(max(0.0, min(1.0, g)) * 255)),
                        int(round(max(0.0, min(1.0, b)) * 255)))
        result.append(colour)
    return result


def krita_config_path():
    base = os.environ.get("XDG_CONFIG_HOME")
    if not base:
        try:
            from PyQt6.QtCore import QStandardPaths
        except ImportError:
            from PyQt5.QtCore import QStandardPaths
        location = QStandardPaths.writableLocation(
            getattr(QStandardPaths, "StandardLocation", QStandardPaths).ConfigLocation)
        if location:
            base = location
    if not base:
        base = os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "kritarc")


def krita_palette_dirs():
    """Krita's palette folders on every platform."""
    dirs = []
    try:
        from krita import Krita

        location = str(Krita.getAppDataLocation() or "")
        if location:
            dirs.append(os.path.join(location, "palettes"))
    except Exception:
        pass
    try:
        from PyQt6.QtCore import QStandardPaths
    except ImportError:
        from PyQt5.QtCore import QStandardPaths
    location = ""
    try:
        location = QStandardPaths.writableLocation(
            getattr(QStandardPaths, "StandardLocation", QStandardPaths).AppDataLocation)
    except Exception:
        location = ""
    if location:
        dirs.append(os.path.join(location, "palettes"))
        dirs.append(os.path.join(location, "krita", "palettes"))
    xdg = os.environ.get("XDG_DATA_HOME")
    if xdg:
        dirs.append(os.path.join(xdg, "krita", "palettes"))
    dirs.append(os.path.join(os.path.expanduser("~"), ".local", "share",
                             "krita", "palettes"))
    unique = []
    seen = set()
    for folder in dirs:
        if folder and folder not in seen:
            seen.add(folder)
            unique.append(folder)
    return unique


def popup_history():
    """Colour history kept by Krita's popup palette (LastColorHistory)."""
    raw = ""
    path = krita_config_path()
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if line.startswith("LastColorHistory="):
                    raw = line.split("=", 1)[1]
                    break
    except Exception:
        raw = ""
    if not raw:
        try:
            raw = Krita.instance().readSetting("", "LastColorHistory", "") or ""
        except Exception:
            raw = ""
    raw = raw.replace("\\n", "\n")
    colours = _colors_from_xml(raw)
    unique = []
    seen = set()
    for colour in colours:
        name = colour.name()
        if name not in seen:
            seen.add(name)
            unique.append(colour)
    return unique[:MAX_PER_ROW]


def wide_gamut_history():
    """Colours painted in the Wide Gamut Color Selector's history strip.

    That history lives only in memory inside its widget, so the strip is read
    from the visible swatches Krita draws (16 x 16 patches).
    """
    result = []
    try:
        app = QApplication.instance()
        if app is None:
            return result
        mains = []
        for widget in app.topLevelWidgets():
            if widget.isVisible():
                mains.append(widget)
        patches = []
        for top in mains:
            for child in top.findChildren(QWidget):
                try:
                    klass = child.metaObject().className() or ""
                except Exception:
                    continue
                if "WGColorPatches" in klass and child.isVisible() and child.width() > 0:
                    patches.append(child)
        seen = set()
        for widget in patches:
            image = widget.grab().toImage()
            width, height = image.width(), image.height()
            if width < 8 or height < 8:
                continue
            step = SWATCH
            for gy in range(0, max(1, height - step + 1), step):
                for gx in range(0, max(1, width - step + 1), step):
                    # A swatch is a solid block, so sample its centre and check
                    # its neighbours all carry the same colour.
                    cx, cy = gx + step // 2, gy + step // 2
                    if cx >= width or cy >= height:
                        continue
                    colour = image.pixelColor(cx, cy)
                    if colour.alpha() < 200:
                        continue
                    solid = True
                    for dy in (-3, 0, 3):
                        for dx in (-3, 0, 3):
                            if image.pixelColor(cx + dx, cy + dy) != colour:
                                solid = False
                                break
                        if not solid:
                            break
                    if not solid:
                        continue
                    name = colour.name()
                    if name in seen:
                        continue
                    seen.add(name)
                    result.append(colour)
                    if len(result) >= MAX_PER_ROW:
                        return result
    except Exception:
        return result
    if not result:
        # The Wide Gamut selector is fed by the same "foreground colour used"
        # signal as the popup palette's history; use that when its widget is hidden.
        return popup_history()
    return result


def _palette_files():
    files = []
    try:
        resources = Krita.instance().resources("palette")
        items = list(resources.values()) if hasattr(resources, "values") else list(resources)
        for item in items:
            try:
                path = item.filename() if hasattr(item, "filename") else ""
            except Exception:
                path = ""
            if path and os.path.exists(path):
                files.append(path)
    except Exception:
        pass
    for folder in krita_palette_dirs():
        try:
            for name in os.listdir(folder):
                if name.lower().endswith((".gpl", ".kpl")):
                    files.append(os.path.join(folder, name))
        except Exception:
            pass
    unique = []
    seen = set()
    for path in files:
        real = os.path.realpath(path)
        if real not in seen:
            seen.add(real)
            unique.append(path)
    unique.sort(key=lambda p: -os.path.getmtime(p))
    return unique


def _read_palette(path):
    result = []
    if path.lower().endswith(".kpl"):
        try:
            with zipfile.ZipFile(path) as archive:
                for name in archive.namelist():
                    if name.endswith(".xml") and "color" in name:
                        text = archive.read(name).decode("utf-8", "replace")
                        result.extend(_colors_from_xml(text))
                        break
        except Exception:
            return []
    else:
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    parts = line.split()
                    if len(parts) < 3:
                        continue
                    try:
                        r, g, b = int(parts[0]), int(parts[1]), int(parts[2])
                    except ValueError:
                        continue
                    if 0 <= r <= 255 and 0 <= g <= 255 and 0 <= b <= 255:
                        result.append(QColor(r, g, b))
        except Exception:
            return []
    return result


def palette_colors(limit=MAX_PER_ROW):
    result = []
    seen = set()
    for path in _palette_files():
        for colour in _read_palette(path):
            name = colour.name()
            if name in seen:
                continue
            seen.add(name)
            result.append(colour)
            if len(result) >= limit:
                return result
    return result


# ------------------------------------------------------------------ filling
def _matches(data, offset, seed, tolerance, channels):
    for channel in range(channels):
        if abs(data[offset + channel] - seed[channel]) > tolerance:
            return False
    return True


def _flood_mask_numpy(np, data, width, height, sx, sy, tolerance, channels):
    """Run-based span fill on a numpy view of the layer bytes.

    Every row is cut into runs of pixels that match the seed, then runs that
    touch the previous row are joined. Only runs are visited, so a large
    canvas costs a few hundred small array ops instead of millions of
    Python steps.
    """
    pixels = np.frombuffer(data, dtype=np.uint8,
                           count=width * height * channels)
    pixels = pixels.reshape(height, width, channels)
    seed = [int(pixels[sy, sx, c]) for c in range(channels)]
    match = np.ones((height, width), dtype=bool)
    for channel in range(channels):
        low = max(0, seed[channel] - tolerance)
        high = min(255, seed[channel] + tolerance)
        plane = pixels[:, :, channel]
        match &= (plane >= low) & (plane <= high)
    row_starts = []
    row_ends = []
    for y in range(height):
        row = match[y]
        if not row.any():
            row_starts.append(None)
            row_ends.append(None)
            continue
        padded = np.zeros(width + 2, dtype=np.int8)
        padded[1:-1] = row
        edges = np.diff(padded)
        row_starts.append(np.flatnonzero(edges == 1))
        row_ends.append(np.flatnonzero(edges == -1) - 1)
    starts0 = row_starts[sy]
    if starts0 is None:
        return None
    ends0 = row_ends[sy]
    owned = np.nonzero((starts0 <= sx) & (ends0 >= sx))[0]
    if not len(owned):
        return None
    visited = [set() for _ in range(height)]
    stack = [(sy, int(owned[0]))]
    mask = bytearray(width * height)
    full = b"\xff"
    while stack:
        y, index = stack.pop()
        if index in visited[y]:
            continue
        visited[y].add(index)
        start = int(row_starts[y][index])
        end = int(row_ends[y][index])
        mask[y * width + start:y * width + end + 1] = full * (end - start + 1)
        for ny in (y - 1, y + 1):
            if ny < 0 or ny >= height or row_starts[ny] is None:
                continue
            nstarts = row_starts[ny]
            nends = row_ends[ny]
            lo = int(np.searchsorted(nends, start, side="left"))
            hi = int(np.searchsorted(nstarts, end, side="right"))
            for other in range(lo, hi):
                if other not in visited[ny]:
                    stack.append((ny, other))
    return mask


def _channel_data(raw, width, height, depth):
    """Convert a layer buffer to one byte per channel for comparison.

    Returns ``(data, channel_count)`` or ``(None, 0)`` for unknown formats.
    The byte order of the channels does not matter for a flood fill; only
    equal channels match. This works for every 8-bit and 16-bit Krita color
    model, not only 8-bit RGBA.
    """
    total = width * height
    if total <= 0:
        return None, 0
    try:
        length = len(raw)
    except Exception:
        return None, 0
    if length <= 0 or length % total:
        return None, 0
    pixel_size = length // total
    depth = str(depth or "").upper()
    try:
        view = memoryview(raw)
    except Exception:
        return None, 0
    if depth.startswith("U8"):
        return view.cast("B"), pixel_size
    if depth.startswith("U16"):
        if pixel_size % 2:
            return None, 0
        channels = pixel_size // 2
        high = 1 if sys.byteorder == "little" else 0
        try:
            data = view.cast("B")[high::2]
        except Exception:
            return None, 0
        if len(data) != total * channels:
            return None, 0
        # A strided view is not C-contiguous; copy it for numpy and the fast path.
        return bytes(data), channels
    if depth.startswith(("F16", "F32")):
        try:
            import numpy as np
        except Exception:
            return None, 0
        try:
            dtype = np.float16 if depth.startswith("F16") else np.float32
            step = 2 if dtype is np.float16 else 4
            if pixel_size % step:
                return None, 0
            channels = pixel_size // step
            if channels <= 0:
                return None, 0
            values = np.frombuffer(raw, dtype=dtype, count=total * channels)
            values = np.nan_to_num(values, nan=0.0, posinf=1.0, neginf=0.0)
            values = np.clip(values, 0.0, 1.0)
            return (values * 255.0).astype(np.uint8).tobytes(), channels
        except Exception:
            return None, 0
    return None, 0


def flood_mask(data, width, height, sx, sy, threshold, channels=4):
    """Connected area around (sx, sy) with colours within threshold (0..1)."""
    if sx < 0 or sy < 0 or sx >= width or sy >= height:
        return None
    if channels <= 0 or len(data) < width * height * channels:
        return None
    tolerance = int(round(max(0.0, min(1.0, threshold)) * 255.0))
    try:
        import numpy as np
    except Exception:
        np = None
    if np is not None:
        try:
            return _flood_mask_numpy(np, data, width, height, sx, sy,
                                     tolerance, channels)
        except Exception:
            log("numpy flood fill failed, using Python fill:\n"
                + traceback.format_exc())
    seed_offset = (sy * width + sx) * channels
    seed = tuple(data[seed_offset + c] for c in range(channels))
    mask = bytearray(width * height)
    stack = [(sx, sy)]
    while stack:
        x, y = stack.pop()
        row = y * width
        if mask[row + x]:
            continue
        left = x
        while left > 0 and not mask[row + left - 1] \
                and _matches(data, (row + left - 1) * channels, seed,
                             tolerance, channels):
            left -= 1
        right = x
        while right < width - 1 and not mask[row + right + 1] \
                and _matches(data, (row + right + 1) * channels, seed,
                             tolerance, channels):
            right += 1
        for cx in range(left, right + 1):
            mask[row + cx] = 255
        for ny in (y - 1, y + 1):
            if ny < 0 or ny >= height:
                continue
            nrow = ny * width
            cx = left
            while cx <= right:
                if not mask[nrow + cx] \
                        and _matches(data, (nrow + cx) * channels, seed,
                                     tolerance, channels):
                    stack.append((cx, ny))
                    while cx <= right and _matches(
                            data, (nrow + cx) * channels, seed,
                            tolerance, channels):
                        cx += 1
                else:
                    cx += 1
    return mask


def pour(colour, canvas_point, threshold=THRESHOLD, view=None):
    """Fill the connected area at a canvas-widget point with `colour`."""
    try:
        view = view or bridge.view()
        if view is None:
            return False
        doc = view.document()
        if doc is None:
            return False
        node = doc.activeNode()
        if node is None:
            return False
        try:
            if node.paintAbility() != "PAINT" or node.locked():
                return False
        except Exception:
            pass
        width, height = int(doc.width()), int(doc.height())
        if width <= 0 or height <= 0:
            return False
        image_point = canvas_to_image(view, canvas_point)
        sx, sy = int(round(image_point.x())), int(round(image_point.y()))
        if sx < 0 or sy < 0 or sx >= width or sy >= height:
            return False
        try:
            depth = doc.colorDepth()
        except Exception:
            depth = node.colorDepth() if hasattr(node, "colorDepth") else "U8"
        try:
            QApplication.setOverrideCursor(
                getattr(getattr(Qt, "CursorShape", Qt), "WaitCursor"))
        except Exception:
            pass
        empty = False
        try:
            bounds = node.bounds()
            empty = bounds is not None and (bounds.width() <= 0 or bounds.height() <= 0)
        except Exception:
            empty = False
        try:
            raw = b"" if empty else node.pixelData(0, 0, width, height)
            if raw is None or len(raw) == 0:
                # A layer with no pixel buffer is one transparent region.
                mask = bytearray(b"\xff") * (width * height)
            else:
                data, channels = _channel_data(raw, width, height, depth)
                if data is None:
                    log("color drop: unsupported layer color depth %r" % (depth,))
                    return False
                mask = flood_mask(data, width, height, sx, sy, threshold, channels)
        finally:
            try:
                QApplication.restoreOverrideCursor()
            except Exception:
                pass
        if mask is None:
            return False
        selection = doc.selection()
        had_selection = selection is not None
        existing = None
        if had_selection:
            try:
                existing = selection.duplicate()
            except Exception:
                log("color drop: could not copy the current selection; "
                    "the fill was cancelled.\n" + traceback.format_exc())
                return False
            if existing is None:
                return False
        created = False
        if selection is None:
            selection = Selection()
            doc.setSelection(selection)
            doc.waitForDone()
            created = True
        if selection is None:
            return False
        action = bridge.action("fill_selection_foreground_color")
        was_enabled = None
        if action is not None:
            try:
                was_enabled = action.isEnabled()
            except Exception:
                was_enabled = None
        old = None
        ok = False
        try:
            selection.setPixelData(
                bytes(mask) if not isinstance(mask, bytes) else mask,
                0, 0, width, height)
            doc.waitForDone()
            if existing is not None:
                # The fill stays inside the selection the user already had.
                selection.intersect(existing)
                doc.waitForDone()
            try:
                old = view.foregroundColor()
            except Exception:
                old = None
            managed = ManagedColor.fromQColor(QColor(colour), view.canvas())
            view.setForeGroundColor(managed)
            if action is not None and was_enabled is False:
                action.setEnabled(True)
            ok = bridge.trigger("fill_selection_foreground_color")
            doc.waitForDone()
        except Exception:
            log("color drop fill failed:\n" + traceback.format_exc())
            ok = False
        finally:
            try:
                if existing is not None:
                    doc.setSelection(existing)
                else:
                    # A fresh selection, or the user's one we could not copy:
                    # never leave the fill mask behind.
                    doc.setSelection(None)
            except Exception:
                pass
            doc.waitForDone()
            if old is not None:
                try:
                    view.setForeGroundColor(old)
                except Exception:
                    pass
            if action is not None and was_enabled is False:
                try:
                    action.setEnabled(False)
                except Exception:
                    pass
        return bool(ok)
    except Exception:
        log("color drop fill failed:\n" + traceback.format_exc())
        return False


# ------------------------------------------------------------------ widgets
class _Dot(QWidget):
    """The colour carried under the pointer while a swatch is dragged.

    A small top-level window, like the lasso preview: a child on Krita's
    OpenGL canvas would go through the slow raster compositor. It takes no
    input and never activates, so it follows the pointer smoothly.
    """

    SIZE = 40
    RADIUS = 15.0
    CENTRE = 20.0

    def __init__(self, colour, parent=None):
        super().__init__(parent)
        types = getattr(Qt, "WindowType", Qt)
        flags = getattr(types, "Tool", 0) | getattr(types, "FramelessWindowHint", 0)
        if hasattr(types, "WindowStaysOnTopHint"):
            flags |= getattr(types, "WindowStaysOnTopHint")
        if hasattr(types, "WindowTransparentForInput"):
            flags |= getattr(types, "WindowTransparentForInput")
        self.setWindowFlags(flags)
        attrs = getattr(Qt, "WidgetAttribute", Qt)
        self.setAttribute(getattr(attrs, "WA_TranslucentBackground"), True)
        self.setAttribute(getattr(attrs, "WA_TransparentForMouseEvents"), True)
        self.setAttribute(getattr(attrs, "WA_ShowWithoutActivating"), True)
        self.setAttribute(getattr(attrs, "WA_NoSystemBackground"), True)
        self.setFocusPolicy(getattr(Qt, "FocusPolicy", Qt).NoFocus)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.colour = QColor(colour)
        self.hide()

    def move_global(self, point):
        half = self.SIZE // 2
        self.move(int(round(point.x())) - half, int(round(point.y())) - half)

    def show_over(self):
        self.show()
        self.raise_()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(_ANTIALIAS, True)
        c = self.CENTRE
        r = self.RADIUS
        painter.setPen(_NO_PEN)
        painter.setBrush(QColor(0, 0, 0, 90))
        painter.drawEllipse(QRectF(c - r + 1, c - r + 2.5, 2 * r, 2 * r))
        painter.setBrush(self.colour)
        painter.drawEllipse(QRectF(c - r, c - r, 2 * r, 2 * r))
        painter.setPen(QPen(QColor(255, 255, 255, 210), 1.6))
        painter.setBrush(_NO_BRUSH)
        painter.drawEllipse(QRectF(c - r, c - r, 2 * r, 2 * r))
        painter.end()


def drop_on_canvas(colour, global_point):
    """Drop `colour` on the canvas at a global screen point and fill there."""
    try:
        canvas = FloatingSurface._canvas_widget()
        if canvas is None:
            return False
        local = canvas.mapFromGlobal(global_point)
        if not canvas.rect().contains(local):
            return False
        return pour(colour, QPointF(local))
    except Exception:
        log("color drop failed:\n" + traceback.format_exc())
        return False


# ------------------------------------------------------- existing swatches
def _holder_widget(widget):
    """The colour holder behind `widget`: itself or a close parent.

    A press can land on a child of the holder (a viewport, a label), and the
    drop then never started.
    """
    steps = 0
    while widget is not None and steps < 6:
        try:
            # Window events can hand us a QWindow: it has no parentWidget.
            if not isinstance(widget, QWidget):
                return None
            klass = widget.metaObject().className() or ""
        except Exception:
            return None
        for name in ("WGColorPatches", "KisPopupPalette", "KisPaletteView"):
            if name in klass:
                return widget
        widget = widget.parentWidget()
        steps += 1
    return None


def _popup_raw(key):
    path = krita_config_path()
    prefix = "popuppalette/%s=" % key
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if line.startswith(prefix):
                    return line.split("=", 1)[1].strip()
    except Exception:
        pass
    try:
        return str(Krita.instance().readSetting("popuppalette", key, "") or "")
    except Exception:
        return ""


def _popup_float(key, default):
    try:
        return float(_popup_raw(key))
    except Exception:
        return default


def _popup_bool(key, default):
    raw = _popup_raw(key).lower()
    if raw in ("true", "1", "yes", "on"):
        return True
    if raw in ("false", "0", "no", "off"):
        return False
    return default


def _popup_ring(widget=None):
    if not _popup_bool("showColorHistory", True):
        return None
    cx = cy = inner = None
    if widget is not None:
        # Krita draws the history ring around the central colour selector.
        # Read the live selector geometry so the ring matches the popup even
        # when kritarc is missing or the popup was resized.
        candidates = []
        try:
            for child in widget.findChildren(QWidget):
                try:
                    klass = child.metaObject().className() or ""
                    if "KisColorSelector" not in klass or not child.isVisible():
                        continue
                    cw, ch = child.width(), child.height()
                    if cw < 20 or ch < 20:
                        continue
                    ratio = max(cw, ch) / float(min(cw, ch))
                    if ratio > 1.35:
                        continue
                    candidates.append((min(cw, ch), child.x() + cw / 2.0,
                                       child.y() + ch / 2.0))
                except Exception:
                    continue
        except Exception:
            candidates = []
        if candidates:
            size_px, cx, cy = max(candidates, key=lambda item: item[0])
            inner = size_px / 2.0 + 3.0
    if inner is None:
        size = _popup_float("size", 385.0)
        if widget is not None:
            try:
                if widget.width() >= 80 and widget.height() >= 80:
                    size = float(min(widget.width(), widget.height()))
            except Exception:
                pass
        selector = _popup_float("selectorSize", 140.0)
        cx = cy = size / 2.0
        inner = selector / 2.0 + 3.0
    return cx, cy, inner, inner + 20.0


def _sample_widget(widget, point, radius=2):
    """Most common opaque colour in a small square around `point`."""
    try:
        image = widget.grab().toImage()
    except Exception:
        return None
    x = int(round(point.x()))
    y = int(round(point.y()))
    counts = {}
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            px, py = x + dx, y + dy
            if px < 0 or py < 0 or px >= image.width() or py >= image.height():
                continue
            colour = image.pixelColor(px, py)
            if colour.alpha() < 40:
                continue
            key = (colour.red(), colour.green(), colour.blue())
            entry = counts.get(key)
            if entry is None:
                counts[key] = [1, colour]
            else:
                entry[0] += 1
    if not counts:
        return None
    best = max(counts.values(), key=lambda item: item[0])[1]
    return QColor(best.red(), best.green(), best.blue())


def _palette_colour(widget, point):
    try:
        index = widget.indexAt(QPoint(int(round(point.x())), int(round(point.y()))))
        if index is not None and index.isValid():
            roles = getattr(Qt, "ItemDataRole", Qt)
            check_role = int(getattr(roles, "UserRole", 256)) + 2
            try:
                present = index.data(check_role)
            except Exception:
                present = True
            if present:
                bg_role = getattr(roles, "BackgroundRole", 10)
                brush = index.data(bg_role)
                colour = brush.color() if hasattr(brush, "color") else None
                if isinstance(colour, QColor) and colour.alpha() > 0:
                    return colour
    except Exception:
        pass
    return _sample_widget(widget, point)


def swatch_at(widget, point):
    """Return the colour under `point` when it is in a Krita colour holder."""
    try:
        klass = widget.metaObject().className() or ""
    except Exception:
        return None
    if "WGColorPatches" in klass:
        # The patches sit on a 16 px grid; sample the centre of the cell the
        # press is in, so a press on a swatch border still gets its colour.
        cell = SWATCH
        snapped = QPointF((int(point.x()) // cell) * cell + cell // 2,
                          (int(point.y()) // cell) * cell + cell // 2)
        return (_sample_widget(widget, snapped, 3)
                or _sample_widget(widget, point, 3))
    if "KisPopupPalette" in klass:
        ring = _popup_ring(widget)
        if ring is None:
            return None
        cx, cy, inner, outer = ring
        distance = math.hypot(point.x() - cx, point.y() - cy)
        if distance < inner - 1.0 or distance > outer + 1.0:
            return None
        return _sample_widget(widget, point, 1)
    if "KisPaletteView" in klass:
        return _palette_colour(widget, point)
    return None


class ColourDropFilter(QObject):
    """Drag colours from Krita's own colour holders onto the canvas."""

    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self._app = None
        self._drag = None
        self.last_drop = None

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

    def _cancel(self):
        drag = self._drag
        self._drag = None
        dot = drag.get("dot") if drag is not None else None
        if dot is not None:
            try:
                dot.hide()
                dot.deleteLater()
            except Exception:
                pass

    def _sync_dot(self):
        drag = self._drag
        if drag is None or not drag.get("dragging"):
            return
        dot = drag.get("dot")
        if dot is None:
            try:
                parent = None
                try:
                    canvas = FloatingSurface._canvas_widget()
                    parent = canvas.window() if canvas is not None else None
                except Exception:
                    parent = None
                dot = _Dot(drag["colour"], parent)
                drag["dot"] = dot
            except Exception:
                log("color drop dot create failed:\n" + traceback.format_exc())
                return
        point = drag.get("last")
        if point is not None:
            try:
                dot.move_global(point)
                dot.show_over()
            except Exception:
                pass

    @staticmethod
    def _dispose_dot(dot):
        if dot is None:
            return
        try:
            dot.hide()
            dot.deleteLater()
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
            pos = event.globalPosition()
            return QPointF(pos.x(), pos.y())
        pos = event.globalPos()
        return QPointF(pos.x(), pos.y())

    def eventFilter(self, obj, event):
        try:
            kind = event.type()
        except Exception:
            return False
        kinds = _EVENT_KINDS
        if kind == kinds.press:
            if event.button() != _LEFT:
                return False
            holder = _holder_widget(obj)
            if holder is None:
                return False
            try:
                point = holder.mapFromGlobal(self._global(event))
                point = QPointF(point.x(), point.y())
            except Exception:
                return False
            colour = swatch_at(holder, point)
            if colour is None:
                return False
            self._drag = {
                "colour": QColor(colour),
                "origin": self._global(event),
                "dragging": False,
                "dot": None,
            }
            return False
        drag = self._drag
        if drag is None:
            return False
        if kind == kinds.move:
            point = self._global(event)
            if not drag["dragging"]:
                origin = drag["origin"]
                if math.hypot(point.x() - origin.x(),
                              point.y() - origin.y()) < SLOP:
                    return False
                drag["dragging"] = True
            drag["last"] = point
            dot = drag.get("dot")
            if dot is not None:
                # Move the existing dot at once; only its creation waits
                # for the event loop (never build a window inside an event).
                try:
                    dot.move_global(point)
                    dot.show_over()
                except Exception:
                    pass
            elif not drag.get("dot_pending"):
                drag["dot_pending"] = True
                QTimer.singleShot(0, self._sync_dot)
            # Stop the source widget (palette view, patches) from starting
            # its own drag-and-drop while our colour dot is out.
            return True
        if kind == kinds.release:
            if event.button() != _LEFT:
                return False
            self._drag = None
            dot = drag.get("dot")
            if dot is not None:
                QTimer.singleShot(0, lambda d=dot: self._dispose_dot(d))
            if not drag["dragging"]:
                return False
            point = self._global(event).toPoint()
            colour = QColor(drag["colour"])
            self.last_drop = None

            def finish():
                # Fill after the release event has returned, so the window
                # repaints and the dot disappears first.
                ok = drop_on_canvas(colour, point)
                self.last_drop = (colour.name(), ok, point.x(), point.y())
                if not ok:
                    log("color drop not on canvas at %d,%d"
                        % (point.x(), point.y()))

            QTimer.singleShot(0, finish)
            return False
        return False


class _EventTypes:
    def __init__(self):
        try:
            from PyQt6.QtCore import QEvent
            kinds = QEvent.Type
        except ImportError:
            from PyQt5.QtCore import QEvent
            kinds = QEvent
        self.press = kinds.MouseButtonPress
        self.move = kinds.MouseMove
        self.release = kinds.MouseButtonRelease


_EVENT_KINDS = _EventTypes()
