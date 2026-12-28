"""Add generated colour groups as a transparent layer on the canvas.

Both engines (ChromaCraft and OmniColor) feed this module with groups of
colours.  The groups are drawn as a compact block in the bottom-right corner
of the active document, covering about 6% of the canvas area.  Every click
adds a new transparent paint layer at the top of the layer stack and makes it
active.  Only the colour swatches and their group labels are painted; the
rest of the layer stays transparent.
"""

from __future__ import annotations

import math
import sys
import typing

try:
    from PyQt6.QtCore import QRectF, Qt
    from PyQt6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter
except ImportError:  # Krita 5
    from PyQt5.QtCore import QRectF, Qt
    from PyQt5.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter

AREA_RATIO = 0.06          # share of the canvas covered by the colour block
ASPECT = 1.35              # block width / block height
MARGIN_RATIO = 0.025       # gap from the canvas right and bottom edges
TAB_HEIGHT = 2             # gap between a label pill and its swatches
_FORMAT_ARGB32 = getattr(getattr(QImage, "Format", QImage), "Format_ARGB32")


def _clean_hex(value: typing.Any) -> str:
    text = str(value or "").strip().upper()
    if not text.startswith("#"):
        text = "#" + text
    if len(text) not in (7, 9):
        return ""
    try:
        int(text[1:7], 16)
    except ValueError:
        return ""
    return text


def _collect(pairs: typing.Iterable[typing.Tuple[str, typing.Any]]) -> typing.List[typing.Tuple[str, typing.List[str]]]:
    groups: typing.List[typing.Tuple[str, typing.List[str]]] = []
    index: typing.Dict[str, int] = {}
    for label, hex_value in pairs:
        clean = _clean_hex(hex_value)
        if not clean:
            continue
        key = str(label or "").strip() or "Colours"
        pos = index.get(key)
        if pos is None:
            index[key] = len(groups)
            groups.append((key, [clean]))
        else:
            groups[pos][1].append(clean)
    return groups


def chromacraft_groups(palette: typing.Sequence[typing.Mapping[str, typing.Any]]) -> typing.List[typing.Tuple[str, typing.List[str]]]:
    """Group ChromaCraft palette items by their harmony role label."""
    pairs = []
    for item in palette:
        role = item.get("role")
        label = role.get("label") if isinstance(role, typing.Mapping) else ""
        pairs.append((label or "Colours", item.get("hex")))
    return _collect(pairs)


def omnicolor_groups(palette: typing.Sequence[typing.Mapping[str, typing.Any]]) -> typing.List[typing.Tuple[str, typing.List[str]]]:
    """Group OmniColor palette items by their relation label."""
    pairs = []
    for item in palette:
        label = item.get("relation") or item.get("name") or "Colours"
        pairs.append((label, item.get("hex")))
    return _collect(pairs)


def target_geometry(canvas_width: int, canvas_height: int) -> typing.Tuple[int, int, int, int]:
    """Return ``(x, y, width, height)`` of the colour block on the canvas."""
    width = max(1, int(canvas_width))
    height = max(1, int(canvas_height))
    area = float(width * height) * AREA_RATIO
    block_height = math.sqrt(area / ASPECT)
    block_width = ASPECT * block_height
    block_width = max(1, min(width, int(round(block_width))))
    block_height = max(1, min(height, int(round(block_height))))
    margin = max(1, int(round(min(width, height) * MARGIN_RATIO)))
    x = max(0, width - block_width - margin)
    y = max(0, height - block_height - margin)
    return x, y, block_width, block_height


def _elide(metrics, text: str, width: int) -> str:
    try:
        mode = getattr(getattr(Qt, "TextElideMode", Qt), "ElideRight")
        return metrics.elidedText(text, mode, width)
    except Exception:
        return text


def _best_columns(count: int, width: int, height: int) -> int:
    ratio = float(width) / float(max(1, height))
    best_cols = 1
    best_score = None
    for cols in range(1, count + 1):
        rows = (count + cols - 1) // cols
        score = abs((float(cols) / float(rows)) - ratio)
        if best_score is None or score < best_score:
            best_score = score
            best_cols = cols
    return best_cols


def render_groups(groups: typing.Sequence[typing.Tuple[str, typing.Sequence[str]]],
                  width: int, height: int) -> typing.Optional[QImage]:
    """Draw the labels and swatches on a transparent image."""
    groups = [(label, list(colors)) for label, colors in groups if colors]
    if not groups or width <= 0 or height <= 0:
        return None
    image = QImage(width, height, _FORMAT_ARGB32)
    image.fill(QColor(0, 0, 0, 0))
    painter = QPainter(image)
    try:
        render_hint = getattr(QPainter, "RenderHint", QPainter)
        painter.setRenderHint(getattr(render_hint, "Antialiasing"), False)
        painter.setRenderHint(getattr(render_hint, "TextAntialiasing"), True)
        count = len(groups)
        cols = _best_columns(count, width, height)
        rows = (count + cols - 1) // cols
        small = min(width, height)
        pad = max(2, int(round(small * 0.03)))
        gap = max(2, int(round(small * 0.03)))
        cell_w = max(4.0, (width - 2 * pad - (cols - 1) * gap) / float(cols))
        cell_h = max(4.0, (height - 2 * pad - (rows - 1) * gap) / float(rows))

        size = max(7, min(18, int(round(cell_h * 0.18))))
        font = QFont()
        font.setBold(True)
        while size > 6:
            font.setPixelSize(size)
            metrics = QFontMetrics(font)
            widest = max(metrics.horizontalAdvance(label) for label, _colors in groups)
            if widest + 10 <= cell_w or size <= 7:
                break
            size -= 1
        font.setPixelSize(size)
        metrics = QFontMetrics(font)
        label_h = max(1, metrics.height() + max(2, size // 2))
        hpad = max(2, size // 3)

        swatch_gap = max(1, int(round(small * 0.015)))
        text_color = QColor(243, 244, 246, 255)
        pill_color = QColor(20, 22, 28, 255)

        for index, (label, colors) in enumerate(groups):
            col = index % cols
            row = index // cols
            x0 = pad + col * (cell_w + gap)
            y0 = pad + row * (cell_h + gap)

            text = _elide(metrics, label, max(1, int(cell_w) - 2 * hpad))
            text_w = min(int(cell_w), metrics.horizontalAdvance(text) + 2 * hpad)
            px, py = int(round(x0)), int(round(y0))
            pill_w = max(1, int(round(text_w)))
            pill_h = max(1, int(round(label_h)))
            # The label pill is opaque and the text is clipped to it, so the
            # layer has only fully transparent and fully opaque pixels.
            painter.fillRect(px, py, pill_w, pill_h, pill_color)
            painter.save()
            painter.setClipRect(px, py, pill_w, pill_h)
            painter.setPen(text_color)
            painter.setFont(font)
            align = (getattr(Qt, "AlignmentFlag", Qt).AlignLeft
                     | getattr(Qt, "AlignmentFlag", Qt).AlignVCenter)
            painter.drawText(QRectF(px + hpad, py, float(max(1, pill_w - 2 * hpad)),
                                    float(pill_h)), align, text)
            painter.restore()

            top = y0 + label_h + TAB_HEIGHT
            available = cell_h - label_h - TAB_HEIGHT
            if available <= 0:
                continue
            total = len(colors)
            sw_cols = min(total, 4) if total > 1 else 1
            sw_rows = (total + sw_cols - 1) // sw_cols
            sw_w = max(1, int((cell_w - (sw_cols - 1) * swatch_gap) // sw_cols))
            sw_h = max(1, int((available - (sw_rows - 1) * swatch_gap) // sw_rows))
            for pos, hex_value in enumerate(colors):
                c = pos % sw_cols
                r = pos // sw_cols
                sx = int(round(x0)) + c * (sw_w + swatch_gap)
                sy = int(round(top)) + r * (sw_h + swatch_gap)
                color = QColor(hex_value)
                if not color.isValid():
                    continue
                painter.fillRect(sx, sy, sw_w, sw_h, color)
    finally:
        painter.end()
    return image


def _bgra_bytes(image: QImage) -> bytes:
    converted = image.convertToFormat(_FORMAT_ARGB32)
    size = converted.sizeInBytes() if hasattr(converted, "sizeInBytes") else converted.byteCount()
    bits = converted.constBits()
    try:
        bits.setsize(size)
    except Exception:
        pass
    raw = bytes(bits)
    expected = converted.width() * converted.height() * 4
    if len(raw) < expected:
        return b""
    return raw[:expected]


def _pack_bytes(raw_bgra: bytes, model: str, depth: str) -> typing.Optional[bytes]:
    """Convert BGRA8 pixels to the native bytes of a Krita colour space."""
    model = (model or "").upper().replace(" ", "")
    depth = (depth or "U8").upper()
    try:
        import numpy as np
    except Exception:
        np = None

    if model in ("RGBA", "RGB"):
        if depth == "U8":
            return raw_bgra
        n = len(raw_bgra) // 4
        if np is not None:
            arr = np.frombuffer(raw_bgra, dtype=np.uint8).reshape(n, 4)
            if depth == "U16":
                return (arr.astype(np.uint16) * 257).tobytes()
            if depth in ("F16", "F32"):
                floats = arr.astype(np.float32) / 255.0
                return floats.astype(np.float16 if depth == "F16" else np.float32).tobytes()
            return None
        import struct
        out = bytearray()
        for i in range(0, len(raw_bgra), 4):
            b, g, r, a = raw_bgra[i:i + 4]
            if depth == "U16":
                out += struct.pack("<HHHH", b * 257, g * 257, r * 257, a * 257)
            elif depth == "F16":
                out += struct.pack("<eeee", b / 255.0, g / 255.0, r / 255.0, a / 255.0)
            elif depth == "F32":
                out += struct.pack("<ffff", b / 255.0, g / 255.0, r / 255.0, a / 255.0)
            else:
                return None
        return bytes(out)

    if model == "GRAYA":
        n = len(raw_bgra) // 4
        if np is not None:
            arr = np.frombuffer(raw_bgra, dtype=np.uint8).reshape(n, 4)
            wide = arr.astype(np.uint32)
            gray = ((114 * wide[:, 2] + 587 * wide[:, 1] + 299 * wide[:, 0]) // 1000).astype(np.uint8)
            pair = np.stack((gray, arr[:, 3]), axis=1)
            if depth == "U8":
                return pair.tobytes()
            if depth == "U16":
                return (pair.astype(np.uint16) * 257).tobytes()
            if depth in ("F16", "F32"):
                floats = pair.astype(np.float32) / 255.0
                return floats.astype(np.float16 if depth == "F16" else np.float32).tobytes()
            return None
        import struct
        out = bytearray()
        for i in range(0, len(raw_bgra), 4):
            b, g, r, a = raw_bgra[i:i + 4]
            gray = (114 * r + 587 * g + 299 * b) // 1000
            if depth == "U8":
                out += bytes((gray, a))
            elif depth == "U16":
                out += struct.pack("<HH", gray * 257, a * 257)
            elif depth == "F16":
                out += struct.pack("<ee", gray / 255.0, a / 255.0)
            elif depth == "F32":
                out += struct.pack("<ff", gray / 255.0, a / 255.0)
            else:
                return None
        return bytes(out)

    if model == "CMYKA":
        if np is not None:
            arr = np.frombuffer(raw_bgra, dtype=np.uint8).reshape(-1, 4).astype(np.float32) / 255.0
            blue, green, red, alpha = arr[:, 0], arr[:, 1], arr[:, 2], arr[:, 3]
            cmax = np.maximum(np.maximum(red, green), blue)
            k = 1.0 - cmax
            safe = np.where(cmax > 0.0, cmax, 1.0)
            c = (cmax - red) / safe
            m = (cmax - green) / safe
            y = (cmax - blue) / safe
            cyan = np.where(cmax > 0.0, c, 0.0)
            magenta = np.where(cmax > 0.0, m, 0.0)
            yellow = np.where(cmax > 0.0, y, 0.0)
            if depth == "U8":
                out = np.stack((cyan, magenta, yellow, k, alpha), axis=1) * 255.0
                return np.floor(out + 0.5).astype(np.uint8).tobytes()
            if depth == "U16":
                out = np.stack((cyan, magenta, yellow, k, alpha), axis=1) * 257.0 * 255.0
                return np.floor(out + 0.5).astype(np.uint16).tobytes()
            if depth in ("F16", "F32"):
                out = np.stack((cyan, magenta, yellow, k, alpha), axis=1)
                return out.astype(np.float16 if depth == "F16" else np.float32).tobytes()
            return None
        return None

    return None


def _unique_name(root, base: str) -> str:
    used = set()
    try:
        for child in root.childNodes():
            used.add(str(child.name()))
    except Exception:
        pass
    if base not in used:
        return base
    number = 2
    while f"{base} {number}" in used:
        number += 1
    return f"{base} {number}"


def add_palette_layer(engine_name: str,
                      groups: typing.Sequence[typing.Tuple[str, typing.Sequence[str]]]
                      ) -> typing.Tuple[bool, typing.Any]:
    """Add a transparent paint layer with the colour groups.

    Returns ``(True, layer_name)`` when the layer was added, else
    ``(False, message)``.
    """
    try:
        from krita import Krita
    except Exception:
        return False, "Krita is not available."
    try:
        app = Krita.instance()
        window = app.activeWindow()
        view = window.activeView() if window is not None else None
        doc = view.document() if view is not None else None
    except Exception:
        doc = None
    if doc is None:
        return False, "Open a document first."

    clean_groups = []
    for label, colors in groups:
        valid = [value for value in (_clean_hex(hex_value) for hex_value in colors) if value]
        if valid:
            clean_groups.append((str(label or "Colours"), valid))
    if not clean_groups:
        return False, "There are no generated colours to add."

    try:
        canvas_w, canvas_h = int(doc.width()), int(doc.height())
    except Exception:
        return False, "Could not read the document size."
    if canvas_w <= 0 or canvas_h <= 0:
        return False, "The document has no canvas."

    try:
        x, y, width, height = target_geometry(canvas_w, canvas_h)
        image = render_groups(clean_groups, width, height)
        if image is None:
            return False, "Could not draw the colour groups."
        raw = _bgra_bytes(image)
        if not raw:
            return False, "Could not read the drawn colour groups."
        model = str(doc.colorModel() or "RGBA")
        depth = str(doc.colorDepth() or "U8")
        data = _pack_bytes(raw, model, depth)
        if data is None:
            return False, (
                f"The document colour model {model} {depth} is not supported "
                "for Add as Layer."
            )
    except Exception as exc:
        return False, f"Could not build the colour layer: {exc}"

    try:
        root = doc.rootNode()
        layer_name = _unique_name(root, f"{engine_name} colours")
        node = doc.createNode(layer_name, "paintlayer")
        if node is None:
            return False, "Krita could not create a paint layer."
        root.addChildNode(node, None)
        doc.waitForDone()
        if not node.setPixelData(bytes(data), x, y, width, height):
            try:
                node.remove()
            except Exception:
                pass
            doc.waitForDone()
            return False, "Krita could not write the colour layer pixels."
        doc.setActiveNode(node)
        doc.waitForDone()
        try:
            doc.refreshProjection()
        except Exception:
            pass
        try:
            doc.setModified(True)
        except Exception:
            pass
        doc.waitForDone()
        return True, layer_name
    except Exception as exc:
        return False, f"Could not add the colour layer: {exc}"
