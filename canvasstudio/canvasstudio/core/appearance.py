"""Bar colour and icon colour: default, a custom RGBA colour, or transparent.

Every Canvas Studio surface stores its own bar colour in Krita's settings file
under ``<kind>.color`` as ``r,g,b,a`` and its icon colour under
``<kind>.iconcolor``. With no setting the surface keeps the default dark card
and the surface keeps its own icon colours, so existing behaviour is unchanged.
"""

try:
    from PyQt6.QtCore import QSize
    from PyQt6.QtGui import (QColor, QIcon, QPainter, QPixmap, QPen,
                             QLinearGradient)
    from PyQt6.QtWidgets import QMenu, QColorDialog
except ImportError:  # Krita 5
    from PyQt5.QtCore import QSize
    from PyQt5.QtGui import (QColor, QIcon, QPainter, QPixmap, QPen,
                             QLinearGradient)
    from PyQt5.QtWidgets import QMenu, QColorDialog

from . import bridge
from ..style import PANEL, BORDER

# Composition mode name differs between PyQt5 and PyQt6.
_COMPOSITE = getattr(getattr(QPainter, "CompositionMode", QPainter),
                     "CompositionMode_SourceIn")
_TINT_CACHE = {}
_RAW_CACHE = {}


def _read_raw(key):
    """Read one setting once and remember it, so painting stays fast."""
    if key in _RAW_CACHE:
        return _RAW_CACHE[key]
    value = bridge.read_setting(key, "")
    _RAW_CACHE[key] = value
    return value


def _write_raw(key, value):
    text = "" if value is None else str(value)
    _RAW_CACHE[key] = text
    bridge.write_setting(key, text)


def _clear_raw(key):
    _RAW_CACHE[key] = ""
    bridge.write_setting(key, "")


def forget_kind(kind):
    """Drop cached values for one surface, e.g. when a custom bar is deleted."""
    prefix = "%s." % kind
    for key in list(_RAW_CACHE):
        if key.startswith(prefix):
            _RAW_CACHE.pop(key, None)


def default_color():
    return QColor(PANEL)


def default_icon_color():
    return QColor("#dfe3e8")


def _parse(raw):
    parts = (raw or "").split(",")
    if len(parts) != 4:
        return None
    try:
        r, g, b, a = [int(part) for part in parts]
    except ValueError:
        return None
    if not all(0 <= value <= 255 for value in (r, g, b, a)):
        return None
    return QColor(r, g, b, a)


def read_color(kind):
    color = _parse(_read_raw("%s.color" % kind))
    return color if color is not None else default_color()


def write_color(kind, color):
    _write_raw("%s.color" % kind, "%d,%d,%d,%d" % (
        color.red(), color.green(), color.blue(), color.alpha()))


def clear_color(kind):
    _clear_raw("%s.color" % kind)


def read_icon_color(kind):
    """The bar's icon tint, or None when icons keep their own colours."""
    return _parse(_read_raw("%s.iconcolor" % kind))


def write_icon_color(kind, color):
    _write_raw("%s.iconcolor" % kind, "%d,%d,%d,%d" % (
        color.red(), color.green(), color.blue(), color.alpha()))


def clear_icon_color(kind):
    _clear_raw("%s.iconcolor" % kind)


def css_color(color):
    """CSS rgba text for one colour, so icon and label stay in step."""
    return "rgba(%d,%d,%d,%d)" % (color.red(), color.green(), color.blue(),
                                  color.alpha())


def apply_button_text_color(button, color):
    """Tint a tool button's text with the icon colour, or restore default."""
    if button is None:
        return
    try:
        if color is None:
            button.setStyleSheet("")
        else:
            button.setStyleSheet("QToolButton { color: %s; }" % css_color(color))
    except Exception:
        pass


def tint_icon(icon, color):
    """Return the same icon painted in one colour, keeping its alpha."""
    if icon is None or icon.isNull() or color is None:
        return icon
    key = (icon.cacheKey(), color.rgba())
    cached = _TINT_CACHE.get(key)
    if cached is not None:
        return cached
    result = QIcon()
    for size in (16, 20, 24, 28, 32, 40, 48, 64):
        pixmap = icon.pixmap(QSize(size, size))
        if pixmap.isNull():
            continue
        tinted = QPixmap(pixmap.size())
        tinted.fill(QColor(0, 0, 0, 0))
        painter = QPainter(tinted)
        painter.drawPixmap(0, 0, pixmap)
        painter.setCompositionMode(_COMPOSITE)
        painter.fillRect(tinted.rect(), color)
        painter.end()
        result.addPixmap(tinted)
    if result.isNull():
        return icon
    _TINT_CACHE[key] = result
    return result


def default_glass_color():
    return QColor(38, 52, 72, 170)


def is_glass(kind):
    return _read_raw("%s.glass" % kind) == "1"


def set_glass(kind, on):
    _write_raw("%s.glass" % kind, "1" if on else "0")


def read_glass_color(kind):
    color = _parse(_read_raw("%s.glasscolor" % kind))
    return color if color is not None else default_glass_color()


def write_glass_color(kind, color):
    _write_raw("%s.glasscolor" % kind, "%d,%d,%d,%d" % (
        color.red(), color.green(), color.blue(), color.alpha()))


def clear_glass_color(kind):
    _clear_raw("%s.glasscolor" % kind)


def paint_glass(painter, rect, kind, radius):
    """Paint the bar as tinted glass: translucent body, sheen and light rim."""
    color = read_glass_color(kind)
    r, g, b = color.red(), color.green(), color.blue()
    alpha = max(1, color.alpha())
    hint = getattr(getattr(QPainter, "RenderHint", QPainter), "Antialiasing")
    painter.setRenderHint(hint, True)
    top_y, bottom_y = float(rect.top()), float(rect.bottom())
    left_x = float(rect.left())
    body = QLinearGradient(left_x, top_y, left_x, bottom_y)
    body.setColorAt(0.0, QColor(r, g, b, alpha))
    body.setColorAt(0.5, QColor(r, g, b, max(1, int(alpha * 0.88))))
    body.setColorAt(1.0, QColor(r, g, b, max(1, int(alpha * 0.78))))
    painter.setPen(QPen(QColor(0, 0, 0, 0), 0))
    painter.setBrush(body)
    painter.drawRoundedRect(rect, radius, radius)
    # Sheen: bright at the top edge, fading down, with a soft lower shade.
    sheen = QLinearGradient(left_x, top_y, left_x, bottom_y)
    sheen.setColorAt(0.0, QColor(255, 255, 255, 72))
    sheen.setColorAt(0.40, QColor(255, 255, 255, 14))
    sheen.setColorAt(0.52, QColor(255, 255, 255, 0))
    sheen.setColorAt(1.0, QColor(0, 0, 0, 42))
    painter.setPen(QPen(QColor(0, 0, 0, 0), 0))
    painter.setBrush(sheen)
    painter.drawRoundedRect(rect, radius, radius)
    # Light rim and an inner highlight line along the top.
    painter.setBrush(QColor(0, 0, 0, 0))
    painter.setPen(QPen(QColor(255, 255, 255, 120), 1.0))
    painter.drawRoundedRect(rect, radius, radius)
    painter.setPen(QPen(QColor(255, 255, 255, 60), 1.0))
    painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), max(1, radius - 1),
                            max(1, radius - 1))


def paint_bar(painter, rect, kind, radius):
    """Paint a bar card: glass when glass mode is on, else its bar colour."""
    if is_glass(kind):
        paint_glass(painter, rect, kind, radius)
        return True
    color = read_color(kind)
    border = border_color(kind, color)
    if color.alpha() <= 0 and border.alpha() <= 0:
        return False
    hint = getattr(getattr(QPainter, "RenderHint", QPainter), "Antialiasing")
    painter.setRenderHint(hint, True)
    painter.setPen(QPen(border, 1.0))
    painter.setBrush(color)
    painter.drawRoundedRect(rect, radius, radius)
    return True


def border_color(kind, color=None):
    color = color if color is not None else read_color(kind)
    if color.alpha() <= 0:
        return QColor(0, 0, 0, 0)
    base = QColor(BORDER)
    return QColor(base.red(), base.green(), base.blue(),
                  int(base.alpha() * color.alpha() / 255.0))


def make_transparent(kind):
    """Keep the current RGB and drop the alpha to zero."""
    color = read_color(kind)
    if color.alpha() > 0:
        bridge.write_setting("%s.pre" % kind, "%d,%d,%d,%d" % (
            color.red(), color.green(), color.blue(), color.alpha()))
    color.setAlpha(0)
    write_color(kind, color)


def restore_from_transparent(kind):
    color = _parse(bridge.read_setting("%s.pre" % kind, ""))
    if color is None:
        color = default_color()
    if color.alpha() <= 0:
        color = default_color()
    write_color(kind, color)


def is_transparent(kind):
    return read_color(kind).alpha() <= 0


def _show_alpha():
    options = getattr(QColorDialog, "ColorDialogOption", QColorDialog)
    return options.ShowAlphaChannel


def add_color_actions(menu, parent, kind, changed):
    """Add the bar colour entries to ``menu``."""
    current = read_color(kind)

    def pick():
        picked = QColorDialog.getColor(current, parent, "Bar colour",
                                       _show_alpha())
        if picked.isValid():
            write_color(kind, picked)
            changed()

    colour = menu.addAction("Bar colour…")
    colour.triggered.connect(lambda _checked=False: pick())
    transparent = menu.addAction("Transparent")
    transparent.setCheckable(True)
    transparent.setChecked(current.alpha() <= 0)

    def toggle(checked):
        if checked:
            make_transparent(kind)
        else:
            restore_from_transparent(kind)
        changed()

    transparent.toggled.connect(toggle)
    reset = menu.addAction("Default bar colour")
    reset.triggered.connect(lambda _checked=False: _reset(kind, changed))
    menu.addSeparator()
    add_glass_actions(menu, parent, kind, changed)
    return menu


def add_glass_actions(menu, parent, kind, changed):
    """Add the glass mode toggle and its colour entries to ``menu``."""
    glass = menu.addAction("Glass mode")
    glass.setCheckable(True)
    glass.setChecked(is_glass(kind))

    def toggle(checked):
        set_glass(kind, checked)
        changed()

    glass.toggled.connect(toggle)

    def pick():
        picked = QColorDialog.getColor(read_glass_color(kind), parent,
                                       "Glass colour", _show_alpha())
        if picked.isValid():
            write_glass_color(kind, picked)
            set_glass(kind, True)
            changed()
            if parent is not None:
                try:
                    parent.update()
                    parent.repaint()
                except Exception:
                    pass

    colour = menu.addAction("Glass colour…")
    colour.triggered.connect(lambda _checked=False: pick())
    reset = menu.addAction("Default glass colour")
    reset.triggered.connect(lambda _checked=False: _reset_glass(kind, changed))
    return menu


def _reset_glass(kind, changed):
    clear_glass_color(kind)
    changed()


def add_icon_color_actions(menu, parent, kind, changed):
    """Add the icon colour entries to ``menu``."""
    current = read_icon_color(kind)

    def pick():
        picked = QColorDialog.getColor(current or default_icon_color(), parent,
                                       "Icon colour", _show_alpha())
        if picked.isValid():
            write_icon_color(kind, picked)
            changed()

    colour = menu.addAction("Icon colour…")
    colour.triggered.connect(lambda _checked=False: pick())
    reset = menu.addAction("Default icon colour")
    reset.triggered.connect(lambda _checked=False: _reset_icons(kind, changed))
    return menu


def build_menu(parent, kind, changed, with_icons=False):
    """Right-click menu shared by every bar, panel and flyout."""
    menu = QMenu(parent)
    menu.setTitle("Bar appearance")
    add_color_actions(menu, parent, kind, changed)
    if with_icons:
        menu.addSeparator()
        add_icon_color_actions(menu, parent, kind, changed)
    return menu


def _reset(kind, changed):
    clear_color(kind)
    bridge.write_setting("%s.pre" % kind, "")
    changed()


def _reset_icons(kind, changed):
    clear_icon_color(kind)
    changed()
