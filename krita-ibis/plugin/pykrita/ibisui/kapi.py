"""Bridge between the ibis UI and Krita.

Everything the interface can do goes through this module, so a control either
performs a real Krita operation or is reported as unavailable — no control
pretends.

Action ids are never assumed to exist: they are looked up in the running
build's action collection and disabled in the UI when missing.
"""

try:
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtGui import QColor, QImage, QPixmap
except ImportError:  # Krita 5
    from PyQt5.QtWidgets import QApplication
    from PyQt5.QtGui import QColor, QImage, QPixmap

from krita import Krita

SETTINGS_GROUP = "ibisui"


# ------------------------------------------------------------------ settings
def get_value(key, default=""):
    try:
        value = Krita.instance().readSetting(SETTINGS_GROUP, key, default)
    except Exception:
        return default
    return default if value in (None, "") else value


def set_value(key, value):
    try:
        Krita.instance().writeSetting(SETTINGS_GROUP, key, str(value))
        return True
    except Exception:
        return False


def get_float(key, default):
    try:
        return float(get_value(key, default))
    except Exception:
        return default


def get_int(key, default):
    try:
        return int(float(get_value(key, default)))
    except Exception:
        return default


def get_list(key):
    raw = get_value(key, "")
    return [p for p in (part.strip() for part in raw.split("|")) if p]


def set_list(key, items):
    set_value(key, "|".join(items))


# ------------------------------------------------------------------- objects
def app():
    return Krita.instance()


def windows():
    return [w for w in Krita.instance().windows() if w is not None]


def _view_of(win):
    """libkis wraps a null view in a real View object, so a returned View is
    only usable when it actually holds a document."""
    if win is None:
        return None
    for name in ("activeView", "view"):
        fn = getattr(win, name, None)
        if fn is None:
            continue
        try:
            candidate = fn()
        except Exception:
            continue
        if candidate is None:
            continue
        try:
            if candidate.document() is not None:
                return candidate
        except Exception:
            continue
    return None


def window():
    """The window that owns a document, preferring the active one."""
    candidates = []
    try:
        active = Krita.instance().activeWindow()
    except Exception:
        active = None
    if active is not None:
        candidates.append(active)
    candidates.extend(windows())
    for candidate in candidates:
        if _view_of(candidate) is not None:
            return candidate
    return candidates[0] if candidates else None


def view():
    return _view_of(window())


def document():
    v = view()
    if v is None:
        return None
    try:
        return v.document()
    except Exception:
        return None


def canvas():
    v = view()
    if v is None:
        return None
    try:
        return v.canvas()
    except Exception:
        return None


def active_node():
    doc = document()
    if doc is None:
        return None
    try:
        return doc.activeNode()
    except Exception:
        return None


def root_node():
    doc = document()
    if doc is None:
        return None
    try:
        return doc.rootNode()
    except Exception:
        return None


def refresh():
    doc = document()
    if doc is not None:
        try:
            doc.refreshProjection()
        except Exception:
            pass


# ------------------------------------------------------------------- actions
_MISSING = set()


def action(action_id):
    """Return the QAction for ``action_id`` from the running build, or None."""
    if action_id in _MISSING:
        return None
    try:
        act = Krita.instance().action(action_id)
    except Exception:
        act = None
    if act is None:
        _MISSING.add(action_id)
    return act


def has_action(action_id):
    return action(action_id) is not None


def trigger(action_id):
    """Trigger a real Krita action. Returns True when it actually ran."""
    act = action(action_id)
    if act is None:
        return False
    try:
        if not act.isEnabled():
            return False
        act.trigger()
        return True
    except Exception:
        return False


def trigger_first(candidates):
    for action_id in candidates:
        if trigger(action_id):
            return action_id
    return None


def action_label(action_id, fallback=""):
    act = action(action_id)
    if act is None:
        return fallback
    try:
        return act.text().replace("&", "") or fallback
    except Exception:
        return fallback


# --------------------------------------------------------------- brush state
def brush_size():
    v = view()
    try:
        return float(v.brushSize()) if v is not None else 0.0
    except Exception:
        return 0.0


def set_brush_size(size):
    v = view()
    if v is None:
        return False
    try:
        v.setBrushSize(float(size))
        return True
    except Exception:
        return False


def brush_opacity():
    v = view()
    try:
        return float(v.paintingOpacity()) if v is not None else 0.0
    except Exception:
        return 0.0


def set_brush_opacity(value):
    v = view()
    if v is None:
        return False
    try:
        v.setPaintingOpacity(max(0.0, min(1.0, float(value))))
        return True
    except Exception:
        return False


def brush_flow():
    v = view()
    try:
        return float(v.paintingFlow()) if v is not None else 0.0
    except Exception:
        return 0.0


def set_brush_flow(value):
    v = view()
    if v is None:
        return False
    try:
        v.setPaintingFlow(max(0.0, min(1.0, float(value))))
        return True
    except Exception:
        return False


def brush_rotation():
    v = view()
    try:
        return float(v.brushRotation()) if v is not None else 0.0
    except Exception:
        return 0.0


def set_brush_rotation(value):
    v = view()
    if v is None:
        return False
    try:
        v.setBrushRotation(float(value))
        return True
    except Exception:
        return False


def brush_pattern_size():
    v = view()
    try:
        return float(v.patternSize()) if v is not None else 0.0
    except Exception:
        return 0.0


def set_brush_pattern_size(value):
    v = view()
    if v is None:
        return False
    try:
        v.setPatternSize(max(0.0, min(1.0, float(value))))
        return True
    except Exception:
        return False


def eraser_mode():
    """The view's eraser flag, or None when there is no view to ask.

    None matters: without a document Krita reports False for every tool, and
    a caller that treats that as "the user wants the brush" would snap the
    switch back on every refresh.
    """
    v = view()
    if v is None:
        return None
    try:
        return bool(v.eraserMode())
    except Exception:
        return None


def set_eraser_mode(on):
    """Set the eraser flag and report whether the view kept it."""
    v = view()
    if v is None:
        return False
    on = bool(on)
    try:
        v.setEraserMode(on)
    except Exception:
        return False
    try:
        return bool(v.eraserMode()) == on
    except Exception:
        return True


def select_brush_tool():
    act = action("KritaShape/KisToolBrush")
    if act is None:
        return False
    try:
        if not act.isChecked():
            act.trigger()
        return True
    except Exception:
        return False


def current_preset():
    v = view()
    try:
        return v.currentBrushPreset() if v is not None else None
    except Exception:
        return None


def preset_name():
    res = current_preset()
    try:
        return res.name() if res is not None else ""
    except Exception:
        return ""


def presets():
    """All brush presets of this build, sorted by name."""
    try:
        resources = Krita.instance().resources("preset") or {}
    except Exception:
        return []
    out = []
    for res in resources.values():
        if res is None:
            continue
        try:
            out.append((res.name(), res))
        except Exception:
            continue
    out.sort(key=lambda pair: pair[0].lower())
    return out


def preset_by_name(name):
    for preset_name_value, res in presets():
        if preset_name_value == name:
            return res
    return None


def select_preset(res):
    v = view()
    if v is None or res is None:
        return False
    try:
        v.setCurrentBrushPreset(res)
        return True
    except Exception:
        return False


def preset_preview(res, width=200, height=34):
    """Thumbnail image of a preset, or None."""
    if res is None:
        return None
    try:
        image = res.image()
    except Exception:
        return None
    if image is None or image.isNull():
        return None
    try:
        if image.width() > width * 2:
            image = image.scaled(width * 2, height * 2)
    except Exception:
        pass
    return image


# --------------------------------------------------------------------- colour
def _managed_to_qcolor(managed):
    try:
        return managed.colorForCanvas(canvas())
    except Exception:
        return QColor(0, 0, 0)


def fg_color():
    v = view()
    if v is None:
        return QColor(0, 0, 0)
    try:
        return _managed_to_qcolor(v.foregroundColor())
    except Exception:
        return QColor(0, 0, 0)


def bg_color():
    v = view()
    if v is None:
        return QColor(255, 255, 255)
    try:
        return _managed_to_qcolor(v.backgroundColor())
    except Exception:
        return QColor(255, 255, 255)


def _set_color(target, color):
    v = view()
    if v is None:
        return False
    try:
        from krita import ManagedColor
        managed = ManagedColor.fromQColor(QColor(color), canvas())
        if managed is None:
            return False
        if target == "fg":
            v.setForeGroundColor(managed)
        else:
            v.setBackGroundColor(managed)
        return True
    except Exception:
        return False


def set_fg_color(color):
    return _set_color("fg", color)


def set_bg_color(color):
    return _set_color("bg", color)


def swap_colors():
    if trigger("toggle_fg_bg"):
        return True
    fg, bg = fg_color(), bg_color()
    return set_fg_color(bg) and set_bg_color(fg)


# --------------------------------------------------------------------- layers
def layer_tree():
    """Flattened [(node, depth)] from top layer to bottom."""
    root = root_node()
    if root is None:
        return []

    def walk(node, depth):
        out = []
        try:
            children = node.childNodes()
        except Exception:
            children = []
        for child in reversed(children):
            out.append((child, depth))
            out.extend(walk(child, depth + 1))
        return out

    return walk(root, 0)


def layer_count():
    return len(layer_tree())


def select_node(node):
    doc = document()
    if doc is None or node is None:
        return False
    try:
        doc.setActiveNode(node)
        return True
    except Exception:
        return False


# Krita stores layer opacity as 0..255.
def node_opacity_percent(node):
    try:
        return int(round(node.opacity() * 100.0 / 255.0))
    except Exception:
        return 100


def set_node_opacity_percent(node, percent):
    if node is None:
        return False
    try:
        node.setOpacity(max(0, min(255, int(round(float(percent) * 255.0 / 100.0)))))
        refresh()
        return True
    except Exception:
        return False


BLEND_GROUPS = [
    ("Basic", ["Normal", "Multiply", "Screen", "Overlay", "Darken", "Lighten",
               "Add", "Color Dodge", "Color Burn"]),
    ("Light", ["Soft Light", "Hard Light", "Vivid Light", "Linear Light",
               "Pin Light", "Hard Mix"]),
    ("Difference", ["Invert", "Difference", "Exclusion", "Subtract", "Divide"]),
    ("Color", ["Hue", "Saturation", "Color", "Luminosity"]),
]

# Krita composite-op ids per display name (the first one that the running
# build accepts is used; verification happens in verified_blend_id()).
BLEND_IDS = {
    "Normal": ["normal"],
    "Multiply": ["multiply"],
    "Screen": ["screen"],
    "Overlay": ["overlay"],
    "Darken": ["darken"],
    "Lighten": ["lighten"],
    "Add": ["add", "plus", "linear_dodge"],
    "Color Dodge": ["dodge", "color_dodge"],
    "Color Burn": ["burn", "color_burn"],
    "Soft Light": ["soft_light", "softlight", "soft light"],
    "Hard Light": ["hard_light", "hardlight", "hard light"],
    "Vivid Light": ["vivid_light", "vivid light"],
    "Linear Light": ["linear_light", "linear light"],
    "Pin Light": ["pin_light", "pin light"],
    "Hard Mix": ["hard_mix", "hard mix"],
    "Invert": ["invert"],
    "Difference": ["difference"],
    "Exclusion": ["exclusion"],
    "Subtract": ["subtract"],
    "Divide": ["divide"],
    "Hue": ["hue"],
    "Saturation": ["saturation"],
    "Color": ["color"],
    "Luminosity": ["luminosity"],
}

_ID_FOR_NAME = {}
_NAME_FOR_ID = {}
_BLEND_CHECKED = False


def _check_blend_modes():
    """Fill the display-name / composite-op table.

    No probe is run against a document: creating one from Python blocks Krita
    (addView never returns) and mutating the user's layer would pollute their
    undo history. The table maps each display name to its Krita op id, and
    ``set_node_blend_name`` verifies the result by reading it back.
    """
    global _BLEND_CHECKED
    if _BLEND_CHECKED:
        return
    _BLEND_CHECKED = True
    for display, candidates in BLEND_IDS.items():
        _ID_FOR_NAME[display] = candidates[0]
        _NAME_FOR_ID[candidates[0]] = display


def blend_names():
    _check_blend_modes()
    out = []
    for title, names in BLEND_GROUPS:
        out.append((title, [n for n in names if n in _ID_FOR_NAME]))
    return out


def node_blend_name(node):
    _check_blend_modes()
    try:
        mode = node.blendingMode()
    except Exception:
        return "Normal"
    return _NAME_FOR_ID.get(mode, mode.title())


def set_node_blend_name(node, display):
    """Set a blend mode and confirm the layer actually reports it back."""
    _check_blend_modes()
    if node is None:
        return False
    for action_id in BLEND_IDS.get(display, []):
        try:
            node.setBlendingMode(action_id)
            if node.blendingMode() == action_id:
                refresh()
                return True
        except Exception:
            continue
    return False


def node_thumbnail(node, width=42, height=37):
    try:
        image = node.thumbnail(width * 2, height * 2)
    except Exception:
        return None
    if image is None or image.isNull():
        return None
    return image


# ------------------------------------------------------------------ selection
def has_selection():
    doc = document()
    if doc is None:
        return False
    try:
        return doc.selection() is not None
    except Exception:
        return False


def pixel_size():
    doc = document()
    if doc is None:
        return (0, 0)
    try:
        return (doc.width(), doc.height())
    except Exception:
        return (0, 0)


def document_name():
    doc = document()
    if doc is None:
        return ""
    try:
        return doc.name()
    except Exception:
        return ""
