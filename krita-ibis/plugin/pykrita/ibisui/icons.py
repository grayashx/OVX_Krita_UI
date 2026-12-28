"""A small, consistent icon set drawn with QPainter.

Krita's own docker icons are its application logo, so the ibis toolbar uses
line icons drawn here at two sizes and cached. No font glyphs, no emoji: every
icon is a set of strokes, so it stays crisp at any scale and on HiDPI screens.
"""

try:
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtCore import Qt, QRectF, QPointF
    from PyQt6.QtGui import QIcon, QPixmap, QPainter, QPen, QColor, QPainterPath
except ImportError:  # Krita 5
    from PyQt5.QtWidgets import QApplication
    from PyQt5.QtCore import Qt, QRectF, QPointF
    from PyQt5.QtGui import QIcon, QPixmap, QPainter, QPen, QColor, QPainterPath

_CACHE = {}
_PIXMAPS = {}


def _pen(painter, width, color):
    pen = QPen(QColor(color))
    pen.setWidthF(width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)


def _draw(kind, painter, s, color):
    """Draw one icon inside a s x s box."""
    w = max(1.7, s / 10.5)
    _pen(painter, w, color)
    m = s * 0.18

    if kind == "undo":
        path = QPainterPath(QPointF(m, s * 0.62))
        path.arcTo(QRectF(m, s * 0.34, s * 0.64, s * 0.56), 160, -260)
        painter.drawPath(path)
        painter.drawLine(QPointF(m + s * 0.10, s * 0.50),
                         QPointF(m, s * 0.62))
        painter.drawLine(QPointF(m + s * 0.12, s * 0.78),
                         QPointF(m, s * 0.62))
    elif kind == "redo":
        painter.save()
        painter.translate(s, 0)
        painter.scale(-1, 1)
        _draw("undo", painter, s, color)
        painter.restore()
    elif kind == "brush":
        # handle from bottom-left to the ferrule
        painter.drawLine(QPointF(s * 0.24, s * 0.80),
                         QPointF(s * 0.58, s * 0.44))
        # tip: filled wedge pointing up-right
        painter.save()
        painter.setBrush(QColor(color))
        painter.setPen(Qt.PenStyle.NoPen)
        path = QPainterPath(QPointF(s * 0.78, s * 0.16))
        path.lineTo(s * 0.86, s * 0.30)
        path.lineTo(s * 0.58, s * 0.52)
        path.lineTo(s * 0.48, s * 0.38)
        path.closeSubpath()
        painter.drawPath(path)
        painter.restore()
        painter.drawLine(QPointF(s * 0.30, s * 0.74),
                         QPointF(s * 0.22, s * 0.84))
    elif kind == "eraser":
        # a slanted block eraser with its rubber and a stroke line
        painter.save()
        painter.translate(s * 0.5, s * 0.5)
        painter.rotate(-35)
        painter.drawRoundedRect(QRectF(-s * 0.22, -s * 0.14,
                                       s * 0.44, s * 0.28), 3, 3)
        painter.drawLine(QPointF(-s * 0.22, s * 0.0),
                         QPointF(s * 0.22, s * 0.0))
        painter.restore()
        painter.drawLine(QPointF(s * 0.22, s * 0.84),
                         QPointF(s * 0.80, s * 0.84))
    elif kind == "tools":
        for cx, cy in ((0.32, 0.32), (0.68, 0.32), (0.32, 0.68), (0.68, 0.68)):
            painter.drawRect(QRectF(s * cx - s * 0.11, s * cy - s * 0.11,
                                    s * 0.22, s * 0.22))
    elif kind == "color":
        painter.drawEllipse(QRectF(m, m, s - 2 * m, s - 2 * m))
        painter.drawEllipse(QRectF(s * 0.36, s * 0.36, s * 0.28, s * 0.28))
    elif kind == "layers":
        for dy in (0.0, 0.16):
            path = QPainterPath(QPointF(s * 0.50, s * 0.24 + s * dy))
            path.lineTo(s * 0.82, s * 0.40 + s * dy)
            path.lineTo(s * 0.50, s * 0.56 + s * dy)
            path.lineTo(s * 0.18, s * 0.40 + s * dy)
            path.closeSubpath()
            painter.drawPath(path)
    elif kind == "grid":
        painter.drawRect(QRectF(m, m, s - 2 * m, s - 2 * m))
        for f in (0.38, 0.62):
            painter.drawLine(QPointF(s * f, m), QPointF(s * f, s - m))
            painter.drawLine(QPointF(m, s * f), QPointF(s - m, s * f))
    elif kind == "selection":
        pen = QPen(QColor(color))
        pen.setWidthF(w)
        pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.drawRect(QRectF(m + s * 0.04, m + s * 0.04,
                                s - 2 * m - s * 0.08, s - 2 * m - s * 0.08))
    elif kind == "stabilizer":
        path = QPainterPath(QPointF(m, s * 0.60))
        path.cubicTo(s * 0.34, s * 0.18, s * 0.46, s * 0.86, s * 0.82, s * 0.42)
        painter.drawPath(path)
    elif kind == "shape":
        path = QPainterPath(QPointF(s * 0.50, s * 0.18))
        path.lineTo(s * 0.84, s * 0.50)
        path.lineTo(s * 0.50, s * 0.82)
        path.lineTo(s * 0.16, s * 0.50)
        path.closeSubpath()
        painter.drawPath(path)
    elif kind == "ruler":
        painter.drawLine(QPointF(m, s * 0.76), QPointF(s * 0.84, s * 0.20))
        for i in range(4):
            f = 0.22 + i * 0.16
            painter.drawLine(QPointF(s * f, s * (0.72 - f * 0.62)),
                             QPointF(s * (f + 0.06), s * (0.82 - f * 0.62) + s * 0.05))
    elif kind == "reference":
        painter.drawRect(QRectF(m, s * 0.24, s - 2 * m, s * 0.52))
        painter.drawLine(QPointF(m + s * 0.06, s * 0.68),
                         QPointF(s * 0.44, s * 0.40))
        painter.drawLine(QPointF(s * 0.44, s * 0.40),
                         QPointF(s * 0.72, s * 0.68))
        painter.drawEllipse(QRectF(s * 0.60, s * 0.30, s * 0.10, s * 0.10))
    elif kind == "plus":
        painter.drawLine(QPointF(s * 0.50, s * 0.24), QPointF(s * 0.50, s * 0.76))
        painter.drawLine(QPointF(s * 0.24, s * 0.50), QPointF(s * 0.76, s * 0.50))
    elif kind == "minus":
        painter.drawLine(QPointF(s * 0.24, s * 0.50), QPointF(s * 0.76, s * 0.50))
    elif kind == "chevron":
        painter.drawLine(QPointF(s * 0.42, s * 0.30), QPointF(s * 0.62, s * 0.50))
        painter.drawLine(QPointF(s * 0.62, s * 0.50), QPointF(s * 0.42, s * 0.70))
    elif kind == "back":
        painter.drawLine(QPointF(s * 0.28, s * 0.50), QPointF(s * 0.78, s * 0.50))
        painter.drawLine(QPointF(s * 0.44, s * 0.32), QPointF(s * 0.28, s * 0.50))
        painter.drawLine(QPointF(s * 0.44, s * 0.68), QPointF(s * 0.28, s * 0.50))
    elif kind == "down":
        painter.drawLine(QPointF(s * 0.50, s * 0.24), QPointF(s * 0.50, s * 0.72))
        painter.drawLine(QPointF(s * 0.32, s * 0.54), QPointF(s * 0.50, s * 0.72))
        painter.drawLine(QPointF(s * 0.68, s * 0.54), QPointF(s * 0.50, s * 0.72))
    elif kind == "close":
        painter.drawLine(QPointF(s * 0.32, s * 0.32), QPointF(s * 0.68, s * 0.68))
        painter.drawLine(QPointF(s * 0.68, s * 0.32), QPointF(s * 0.32, s * 0.68))
    elif kind == "search":
        painter.drawEllipse(QRectF(s * 0.24, s * 0.24, s * 0.40, s * 0.40))
        painter.drawLine(QPointF(s * 0.62, s * 0.62), QPointF(s * 0.80, s * 0.80))
    elif kind == "eye":
        path = QPainterPath(QPointF(m, s * 0.50))
        path.quadTo(QPointF(s * 0.50, s * 0.18), QPointF(s - m, s * 0.50))
        path.quadTo(QPointF(s * 0.50, s * 0.82), QPointF(m, s * 0.50))
        painter.drawPath(path)
        painter.drawEllipse(QRectF(s * 0.42, s * 0.42, s * 0.16, s * 0.16))
    elif kind == "trash":
        painter.drawLine(QPointF(m, s * 0.32), QPointF(s - m, s * 0.32))
        painter.drawLine(QPointF(s * 0.40, s * 0.32), QPointF(s * 0.40, s * 0.22))
        painter.drawLine(QPointF(s * 0.40, s * 0.22), QPointF(s * 0.60, s * 0.22))
        painter.drawLine(QPointF(s * 0.60, s * 0.22), QPointF(s * 0.60, s * 0.32))
        painter.drawRect(QRectF(s * 0.30, s * 0.32, s * 0.40, s * 0.46))
    elif kind == "merge":
        painter.drawLine(QPointF(s * 0.50, s * 0.20), QPointF(s * 0.50, s * 0.64))
        painter.drawLine(QPointF(s * 0.34, s * 0.48), QPointF(s * 0.50, s * 0.64))
        painter.drawLine(QPointF(s * 0.66, s * 0.48), QPointF(s * 0.50, s * 0.64))
        painter.drawLine(QPointF(s * 0.24, s * 0.80), QPointF(s * 0.76, s * 0.80))
    elif kind == "duplicate":
        painter.drawRect(QRectF(s * 0.22, s * 0.22, s * 0.38, s * 0.38))
        painter.drawRect(QRectF(s * 0.40, s * 0.40, s * 0.38, s * 0.38))
    elif kind == "flip-h":
        painter.drawLine(QPointF(s * 0.50, s * 0.16), QPointF(s * 0.50, s * 0.84))
        painter.save()
        painter.setBrush(QColor(color))
        painter.setPen(Qt.PenStyle.NoPen)
        path = QPainterPath(QPointF(s * 0.16, s * 0.50))
        path.lineTo(s * 0.38, s * 0.30)
        path.lineTo(s * 0.38, s * 0.70)
        path.closeSubpath()
        painter.drawPath(path)
        path = QPainterPath(QPointF(s * 0.84, s * 0.50))
        path.lineTo(s * 0.62, s * 0.30)
        path.lineTo(s * 0.62, s * 0.70)
        path.closeSubpath()
        painter.drawPath(path)
        painter.restore()
    elif kind == "flip-v":
        painter.drawLine(QPointF(s * 0.16, s * 0.50), QPointF(s * 0.84, s * 0.50))
        painter.save()
        painter.setBrush(QColor(color))
        painter.setPen(Qt.PenStyle.NoPen)
        path = QPainterPath(QPointF(s * 0.50, s * 0.16))
        path.lineTo(s * 0.30, s * 0.38)
        path.lineTo(s * 0.70, s * 0.38)
        path.closeSubpath()
        painter.drawPath(path)
        path = QPainterPath(QPointF(s * 0.50, s * 0.84))
        path.lineTo(s * 0.30, s * 0.62)
        path.lineTo(s * 0.70, s * 0.62)
        path.closeSubpath()
        painter.drawPath(path)
        painter.restore()
    elif kind == "camera":
        painter.drawRect(QRectF(m, s * 0.34, s - 2 * m, s * 0.40))
        painter.drawEllipse(QRectF(s * 0.40, s * 0.42, s * 0.20, s * 0.20))
        painter.drawLine(QPointF(s * 0.36, s * 0.34), QPointF(s * 0.42, s * 0.26))
        painter.drawLine(QPointF(s * 0.42, s * 0.26), QPointF(s * 0.58, s * 0.26))
    elif kind == "alpha":
        painter.drawRect(QRectF(m, m, s - 2 * m, s - 2 * m))
        painter.drawLine(QPointF(m, s * 0.52), QPointF(s - m, s * 0.52))
        painter.drawLine(QPointF(s * 0.52, m), QPointF(s * 0.52, s - m))
    elif kind == "clip":
        painter.drawRect(QRectF(m, s * 0.30, s * 0.44, s * 0.44))
        painter.drawRect(QRectF(s * 0.34, s * 0.20, s * 0.44, s * 0.44))
    elif kind == "more":
        for y in (0.32, 0.50, 0.68):
            painter.drawEllipse(QRectF(s * 0.44, s * y - s * 0.05,
                                       s * 0.12, s * 0.12))
    elif kind == "tone":
        for i in range(3):
            for j in range(3):
                painter.drawEllipse(QRectF(s * (0.22 + i * 0.20),
                                           s * (0.22 + j * 0.20),
                                           s * 0.10, s * 0.10))
    elif kind == "move":
        painter.drawLine(QPointF(s * 0.50, s * 0.16), QPointF(s * 0.50, s * 0.84))
        painter.drawLine(QPointF(s * 0.16, s * 0.50), QPointF(s * 0.84, s * 0.50))
        for a, b, c, d in ((0.50, 0.16, 0.40, 0.28), (0.50, 0.16, 0.60, 0.28),
                           (0.50, 0.84, 0.40, 0.72), (0.50, 0.84, 0.60, 0.72),
                           (0.16, 0.50, 0.28, 0.40), (0.16, 0.50, 0.28, 0.60),
                           (0.84, 0.50, 0.72, 0.40), (0.84, 0.50, 0.72, 0.60)):
            painter.drawLine(QPointF(s * a, s * b), QPointF(s * c, s * d))
    elif kind == "settings":
        for y, knob in ((0.30, 0.66), (0.50, 0.34), (0.70, 0.60)):
            painter.drawLine(QPointF(m, s * y), QPointF(s - m, s * y))
            painter.save()
            painter.setBrush(QColor(color))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QRectF(s * knob - s * 0.07, s * y - s * 0.07,
                                       s * 0.14, s * 0.14))
            painter.restore()
    elif kind == "book":
        painter.drawLine(QPointF(s * 0.50, s * 0.24), QPointF(s * 0.50, s * 0.80))
        left = QPainterPath(QPointF(s * 0.50, s * 0.24))
        left.lineTo(s * 0.20, s * 0.18)
        left.lineTo(s * 0.20, s * 0.72)
        left.lineTo(s * 0.50, s * 0.80)
        painter.drawPath(left)
        right = QPainterPath(QPointF(s * 0.50, s * 0.24))
        right.lineTo(s * 0.80, s * 0.18)
        right.lineTo(s * 0.80, s * 0.72)
        right.lineTo(s * 0.50, s * 0.80)
        painter.drawPath(right)
    elif kind == "wand":
        painter.drawLine(QPointF(s * 0.24, s * 0.82), QPointF(s * 0.60, s * 0.44))
        painter.drawLine(QPointF(s * 0.72, s * 0.16), QPointF(s * 0.72, s * 0.36))
        painter.drawLine(QPointF(s * 0.62, s * 0.26), QPointF(s * 0.82, s * 0.26))
        painter.drawLine(QPointF(s * 0.64, s * 0.18), QPointF(s * 0.80, s * 0.34))
        painter.drawLine(QPointF(s * 0.80, s * 0.18), QPointF(s * 0.64, s * 0.34))
    elif kind == "lasso":
        path = QPainterPath(QPointF(s * 0.50, s * 0.26))
        path.cubicTo(s * 0.14, s * 0.26, s * 0.16, s * 0.70, s * 0.52, s * 0.66)
        path.cubicTo(s * 0.80, s * 0.63, s * 0.78, s * 0.40, s * 0.56, s * 0.46)
        painter.drawPath(path)
        painter.drawLine(QPointF(s * 0.52, s * 0.66), QPointF(s * 0.44, s * 0.84))
    elif kind == "filter":
        path = QPainterPath(QPointF(s * 0.18, s * 0.22))
        path.lineTo(s * 0.82, s * 0.22)
        path.lineTo(s * 0.58, s * 0.52)
        path.lineTo(s * 0.58, s * 0.80)
        path.lineTo(s * 0.42, s * 0.72)
        path.lineTo(s * 0.42, s * 0.52)
        path.closeSubpath()
        painter.drawPath(path)
    elif kind == "text":
        painter.drawLine(QPointF(s * 0.50, s * 0.22), QPointF(s * 0.25, s * 0.78))
        painter.drawLine(QPointF(s * 0.50, s * 0.22), QPointF(s * 0.75, s * 0.78))
        painter.drawLine(QPointF(s * 0.35, s * 0.58), QPointF(s * 0.65, s * 0.58))
    elif kind == "bucket":
        path = QPainterPath(QPointF(s * 0.20, s * 0.42))
        path.lineTo(s * 0.52, s * 0.16)
        path.lineTo(s * 0.78, s * 0.44)
        path.lineTo(s * 0.46, s * 0.70)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawLine(QPointF(s * 0.46, s * 0.70), QPointF(s * 0.62, s * 0.86))
        painter.drawLine(QPointF(s * 0.62, s * 0.86), QPointF(s * 0.80, s * 0.68))
    elif kind == "dropper":
        painter.drawLine(QPointF(s * 0.24, s * 0.82), QPointF(s * 0.44, s * 0.62))
        painter.save()
        painter.translate(s * 0.60, s * 0.42)
        painter.rotate(45)
        painter.drawRoundedRect(QRectF(-s * 0.09, -s * 0.18, s * 0.18, s * 0.30),
                                2, 2)
        painter.drawLine(QPointF(0, s * 0.12), QPointF(0, s * 0.26))
        painter.restore()
    elif kind == "smudge":
        for y, length in ((0.30, 0.46), (0.50, 0.64), (0.70, 0.34)):
            painter.drawLine(QPointF(s * 0.18, s * y),
                             QPointF(s * (0.18 + length), s * y))
    elif kind == "blur":
        for factor in (0.14, 0.09, 0.04):
            painter.drawEllipse(QRectF(s * (0.50 - factor), s * (0.50 - factor),
                                       s * factor * 2, s * factor * 2))
        painter.drawLine(QPointF(s * 0.50, s * 0.18), QPointF(s * 0.50, s * 0.28))
        painter.drawLine(QPointF(s * 0.50, s * 0.72), QPointF(s * 0.50, s * 0.82))
        painter.drawLine(QPointF(s * 0.18, s * 0.50), QPointF(s * 0.28, s * 0.50))
        painter.drawLine(QPointF(s * 0.72, s * 0.50), QPointF(s * 0.82, s * 0.50))
    elif kind == "frame":
        painter.drawRect(QRectF(m, m, s - 2 * m, s - 2 * m))
        painter.drawLine(QPointF(s * 0.50, m), QPointF(s * 0.50, s - m))
        painter.drawLine(QPointF(s * 0.22, s * 0.50), QPointF(s * 0.78, s * 0.50))
    elif kind == "canvas":
        painter.drawLine(QPointF(m, m), QPointF(s * 0.64, m))
        painter.drawLine(QPointF(s * 0.64, m), QPointF(s - m, s * 0.36))
        painter.drawLine(QPointF(s - m, s * 0.36), QPointF(s - m, s - m))
        painter.drawLine(QPointF(m, m), QPointF(m, s - m))
        painter.drawLine(QPointF(m, s - m), QPointF(s - m, s - m))
        painter.drawLine(QPointF(s * 0.64, m), QPointF(s * 0.64, s * 0.36))
        painter.drawLine(QPointF(s * 0.64, s * 0.36), QPointF(s - m, s * 0.36))
    elif kind == "vector":
        path = QPainterPath(QPointF(s * 0.22, s * 0.82))
        path.lineTo(s * 0.44, s * 0.30)
        path.lineTo(s * 0.78, s * 0.14)
        path.lineTo(s * 0.62, s * 0.56)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawLine(QPointF(s * 0.44, s * 0.30), QPointF(s * 0.62, s * 0.56))
    elif kind == "special":
        painter.drawLine(QPointF(s * 0.30, s * 0.86), QPointF(s * 0.58, s * 0.56))
        painter.save()
        painter.setBrush(QColor(color))
        painter.setPen(Qt.PenStyle.NoPen)
        tip = QPainterPath(QPointF(s * 0.74, s * 0.20))
        tip.lineTo(s * 0.82, s * 0.34)
        tip.lineTo(s * 0.60, s * 0.54)
        tip.lineTo(s * 0.52, s * 0.44)
        tip.closeSubpath()
        painter.drawPath(tip)
        painter.restore()
        painter.drawLine(QPointF(s * 0.24, s * 0.26), QPointF(s * 0.24, s * 0.42))
        painter.drawLine(QPointF(s * 0.16, s * 0.34), QPointF(s * 0.32, s * 0.34))
        painter.drawLine(QPointF(s * 0.34, s * 0.14), QPointF(s * 0.40, s * 0.20))
    elif kind == "size":
        painter.drawLine(QPointF(s * 0.22, s * 0.50), QPointF(s * 0.78, s * 0.50))
        painter.drawLine(QPointF(s * 0.22, s * 0.50), QPointF(s * 0.36, s * 0.36))
        painter.drawLine(QPointF(s * 0.22, s * 0.50), QPointF(s * 0.36, s * 0.64))
        painter.drawLine(QPointF(s * 0.78, s * 0.50), QPointF(s * 0.64, s * 0.36))
        painter.drawLine(QPointF(s * 0.78, s * 0.50), QPointF(s * 0.64, s * 0.64))
    elif kind == "opacity":
        painter.drawEllipse(QRectF(m, m, s - 2 * m, s - 2 * m))
        painter.save()
        painter.setClipRect(QRectF(0, s * 0.50, s, s * 0.50))
        painter.setBrush(QColor(color))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QRectF(m, m, s - 2 * m, s - 2 * m))
        painter.restore()
    elif kind == "fx":
        painter.drawText(QRectF(0, 0, s, s), int(Qt.AlignmentFlag.AlignCenter),
                         "FX")


def _paint(kind, size, color, ratio):
    px = int(round(size * ratio))
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.scale(px / float(size), px / float(size))
    _draw(kind, painter, size, color)
    painter.end()
    return pm


def icon(kind, size=22, color="#f5f6f7", ratio=2.0):
    """Return a cached QIcon for ``kind``."""
    key = (kind, size, color)
    cached = _CACHE.get(key)
    if cached is not None:
        return cached
    ico = QIcon(_paint(kind, size, color, ratio))
    _CACHE[key] = ico
    return ico


def pixmap(kind, size=17, color="#f5f6f7", ratio=2.0):
    """Return a cached paint-time pixmap for one icon.

    The device pixel ratio is set so the pixmap draws at ``size`` logical
    pixels in a QLabel without being upscaled.
    """
    key = ("pm", kind, size, color)
    cached = _PIXMAPS.get(key)
    if cached is not None:
        return cached
    pm = _paint(kind, size, color, ratio)
    pm.setDevicePixelRatio(ratio)
    _PIXMAPS[key] = pm
    return pm


def color_icon(color, size=22):
    """A colour swatch icon for the colour chip and palette."""
    key = ("__swatch__", color, size)
    cached = _CACHE.get(key)
    if cached is not None:
        return cached
    px = int(size * 2)
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(QPen(QColor(255, 255, 255, 190), 1.5))
    painter.setBrush(QColor(color))
    painter.drawRoundedRect(QRectF(1.5, 1.5, px - 3, px - 3), 3, 3)
    painter.end()
    ico = QIcon(pm)
    _CACHE[key] = ico
    return ico
