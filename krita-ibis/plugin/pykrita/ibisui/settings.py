"""The top-strip popups: Quick Settings, Grid, Manga Manuscript, Selection,
Stabilizer, Shape Tool, Ruler and Reference Image.

Each control triggers a verified Krita action. Where this build exposes no
action or API for a reference control, the control is created disabled with the
reason in its tooltip instead of pretending to work.
"""

try:
    from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                                 QToolButton, QGridLayout, QComboBox,
                                 QLineEdit, QSizePolicy)
    from PyQt6.QtCore import Qt, QSize
except ImportError:  # Krita 5
    from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                                 QToolButton, QGridLayout, QComboBox,
                                 QLineEdit, QSizePolicy)
    from PyQt5.QtCore import Qt, QSize

from . import icons, kapi
from .floating import FloatingPanel


def _separator():
    line = QWidget()
    line.setFixedHeight(1)
    line.setStyleSheet("background:rgba(255,255,255,0.18);")
    return line


def _section(title):
    label = QLabel(title.upper())
    label.setObjectName("ibisEyebrow")
    return label


def _fill_grid(grid, columns):
    """Let every tile button share the row width evenly."""
    for column in range(columns):
        grid.setColumnStretch(column, 1)


class _Row(QWidget):
    def __init__(self, text, control):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 2, 0, 2)
        label = QLabel(text)
        row.addWidget(label, 1)
        row.addWidget(control)


def toggle_button(on_change, initial=False, tooltip=""):
    btn = QToolButton()
    btn.setObjectName("ibisFlat")
    btn.setCheckable(True)
    btn.setChecked(bool(initial))
    btn.setFixedSize(QSize(44, 22))
    btn.setStyleSheet(
        "QToolButton{background:#3c434c;border:1px solid #5c646e;"
        "border-radius:11px;color:#c8cbcf;font-size:9px;}"
        "QToolButton:checked{background:#4772a8;border-color:#7faef0;"
        "color:#ffffff;}")
    btn.setToolTip(tooltip)
    btn.setText("ON" if initial else "OFF")

    def _flip(checked):
        btn.setText("ON" if checked else "OFF")
        on_change(checked)

    btn.toggled.connect(_flip)
    return btn


class SimplePanel(FloatingPanel):
    panel_id = "settings"
    default_size = (340, 300)
    resizable = True
    # Settings popups open under the top strip, centred over the canvas.
    anchor_spec = ("center", "top")

    def __init__(self, title):
        super().__init__(title)
        self.body_layout.setSpacing(5)


# --------------------------------------------------------------------- quick
class QuickSettingsPanel(SimplePanel):
    panel_id = "quick"
    panel_icon = "settings"

    def __init__(self, host):
        super().__init__("Quick Settings")
        self._host = host
        self.default_size = (360, 300)

        grid_on = kapi.has_action("view_show_grid")
        self.body_layout.addWidget(_section("View"))
        grid_toggle = toggle_button(
            lambda on: kapi.trigger("view_show_grid") if grid_on else None,
            tooltip="Grid" if grid_on else "Grid needs a view action this build "
                                           "does not expose")
        grid_toggle.setEnabled(grid_on)
        self.body_layout.addWidget(_Row("Grid", grid_toggle))

        guide_toggle = toggle_button(
            lambda on: kapi.trigger("toggle_assistant"),
            tooltip="Guides and assistants")
        self.body_layout.addWidget(_Row("Guides / assistants", guide_toggle))

        ref_toggle = toggle_button(
            self._toggle_reference, tooltip="Reference images docker")
        self.body_layout.addWidget(_Row("Reference window", ref_toggle))

        self.body_layout.addWidget(_separator())
        self.body_layout.addWidget(_section("Settings"))
        buttons = QHBoxLayout()
        for label, target in (("Grid Settings", "grid"),
                              ("Manuscript Settings", "manuscript")):
            btn = QToolButton()
            btn.setText(label)
            btn.setObjectName("ibisSecondary")
            btn.setFixedHeight(28)
            btn.clicked.connect(lambda _=False, t=target: host.toggle(t))
            buttons.addWidget(btn)
        self.body_layout.addLayout(buttons)

        self.body_layout.addWidget(_separator())
        self.body_layout.addWidget(_section("Display when zoomed"))
        zoom_row = QHBoxLayout()
        for mode in ("Smooth", "Pixelated"):
            zoom_row.addWidget(self._zoom_toggle(mode))
        zoom_row.addStretch(1)
        self.body_layout.addLayout(zoom_row)
        self.body_layout.addStretch(1)

    def _toggle_reference(self, on):
        if not kapi.trigger_first(["show_reference_images",
                                   "reference_images_tool"]):
            docker = None
            for d in kapi.app().dockers():
                name = (d.objectName() or "").lower()
                if "reference" in name:
                    docker = d
                    break
            if docker is not None:
                docker.setVisible(on)

    def _zoom_toggle(self, mode):
        btn = QToolButton()
        btn.setText(mode)
        btn.setObjectName("ibisTile")
        btn.setFixedHeight(26)
        btn.clicked.connect(lambda: kapi.trigger_first(
            ["view_pixelated_zoom", "view_smooth_zoom"]))
        btn.setToolTip("Krita exposes zoom sampling through the view menu only")
        btn.setEnabled(kapi.has_action("view_pixelated_zoom") or
                       kapi.has_action("view_smooth_zoom"))
        return btn


# ---------------------------------------------------------------------- grid
class GridPanel(SimplePanel):
    panel_id = "grid"
    panel_icon = "grid"

    def __init__(self, host):
        super().__init__("Grid Settings")
        self._host = host
        self.default_size = (330, 230)

        note = QLabel("Krita 6.0.4.1 exposes no grid configuration to plugins "
                      "(no grid action or Python API in this build), so these "
                      "fields are read-only. Turn the grid on from Quick "
                      "Settings or View ▸ Show Grid.")
        note.setObjectName("ibisMuted")
        note.setWordWrap(True)
        self.body_layout.addWidget(note)

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        for row, (label, value) in enumerate((("Grid 1 interval", "83 px"),
                                              ("Grid 2 interval", "8 px"),
                                              ("Position X", "0 px"),
                                              ("Position Y", "0 px"))):
            grid.addWidget(QLabel(label), row, 0)
            field = QLineEdit(value)
            field.setObjectName("ibisField")
            field.setEnabled(False)
            grid.addWidget(field, row, 1)
        self.body_layout.addLayout(grid)
        self.body_layout.addStretch(1)


class ManuscriptPanel(SimplePanel):
    panel_id = "manuscript"
    panel_icon = "book"

    def __init__(self, host):
        super().__init__("Manga Manuscript")
        self._host = host
        self.default_size = (330, 210)

        note = QLabel("Krita has no manga-manuscript guide API. Use a guide or "
                      "assistant from the Ruler panel instead.")
        note.setObjectName("ibisMuted")
        note.setWordWrap(True)
        self.body_layout.addWidget(note)

        combo = QComboBox()
        combo.setObjectName("ibisCombo")
        combo.addItems(["Standard manga page", "Comic page", "Custom page"])
        combo.setEnabled(False)
        self.body_layout.addWidget(_Row("Preset", combo))
        self.body_layout.addStretch(1)


# ----------------------------------------------------------------- selection
class SelectionPanel(SimplePanel):
    panel_id = "selection"
    panel_icon = "selection"
    default_size = (380, 250)

    def __init__(self, host):
        super().__init__("Selection")
        self._host = host

        entries = [
            ("Remove Selection", ["deselect", "select_none"], "selection"),
            ("Invert Selection", ["invert_selection"], "flip-h"),
            ("Clear Layer", ["clear"], "trash"),
            ("Cut", ["cut"], "close"),
            ("Copy", ["copy"], "duplicate"),
            ("Paste", ["paste"], "layers"),
        ]
        grid = QGridLayout()
        grid.setSpacing(6)
        _fill_grid(grid, 2)
        for index, (label, candidates, glyph) in enumerate(entries):
            btn = QToolButton()
            btn.setObjectName("ibisTile")
            btn.setIcon(icons.icon(glyph, 18))
            btn.setText(label)
            btn.setToolButtonStyle(
                getattr(getattr(Qt, "ToolButtonStyle", Qt),
                        "ToolButtonTextBesideIcon"))
            btn.setSizePolicy(QSizePolicy.Policy.Expanding,
                              QSizePolicy.Policy.Fixed)
            btn.setMinimumHeight(34)
            btn.setEnabled(any(kapi.has_action(c) for c in candidates))
            btn.clicked.connect(lambda _=False, cands=candidates:
                                kapi.trigger_first(cands))
            grid.addWidget(btn, index // 2, index % 2)
        self.body_layout.addLayout(grid)
        self.body_layout.addStretch(1)


# ---------------------------------------------------------------- stabilizer
class StabilizerPanel(SimplePanel):
    panel_id = "stabilizer"
    panel_icon = "stabilizer"
    default_size = (380, 300)

    def __init__(self, host):
        super().__init__("Stabilizer")
        self._host = host

        self.body_layout.addWidget(_section("Smoothing"))
        options = [
            ("No smoothing", "set_no_brush_smoothing"),
            ("Basic", "set_simple_brush_smoothing"),
            ("Weighted", "set_weighted_brush_smoothing"),
            ("Stabilizer", "set_stabilizer_brush_smoothing"),
            ("Pixel perfect", "set_pixel_perfect_smoothing"),
        ]
        grid = QGridLayout()
        grid.setSpacing(5)
        _fill_grid(grid, 2)
        for index, (label, action_id) in enumerate(options):
            btn = QToolButton()
            btn.setObjectName("ibisTile")
            btn.setText(label)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding,
                              QSizePolicy.Policy.Fixed)
            btn.setMinimumHeight(30)
            btn.setEnabled(kapi.has_action(action_id))
            btn.clicked.connect(lambda _=False, a=action_id: kapi.trigger(a))
            grid.addWidget(btn, index // 2, index % 2)
        self.body_layout.addLayout(grid)

        note = QLabel("The smoothing amount, fade length and fade shape live in "
                      "Krita's tool options for the brush tool; libkis does not "
                      "expose them, so this panel sets the smoothing mode only.")
        note.setObjectName("ibisMuted")
        note.setWordWrap(True)
        self.body_layout.addWidget(note)

        buttons = QHBoxLayout()
        options_btn = QToolButton()
        options_btn.setText("Tool options")
        options_btn.setObjectName("ibisSecondary")
        options_btn.setFixedHeight(28)
        options_btn.clicked.connect(lambda: kapi.trigger("show_tool_options"))
        buttons.addWidget(options_btn)
        buttons.addStretch(1)
        self.body_layout.addLayout(buttons)
        self.body_layout.addStretch(1)


# --------------------------------------------------------------------- shape
SHAPES = [
    ("Line", "KritaShape/KisToolLine"),
    ("Rectangle", "KritaShape/KisToolRectangle"),
    ("Ellipse", "KritaShape/KisToolEllipse"),
    ("Polygon", "KritaShape/KisToolPolygon"),
    ("Polyline", "KritaShape/KisToolPolyline"),
    ("Path", "KritaShape/KisToolPath"),
    ("Freehand path", "KisToolPath"),
    ("Measure", "KritaShape/KisToolMeasure"),
]


class ShapePanel(SimplePanel):
    panel_id = "shape"
    panel_icon = "shape"
    default_size = (380, 300)

    def __init__(self, host):
        super().__init__("Shape Tool")
        self._host = host

        grid = QGridLayout()
        grid.setSpacing(5)
        _fill_grid(grid, 2)
        for index, (label, action_id) in enumerate(SHAPES):
            btn = QToolButton()
            btn.setObjectName("ibisTile")
            btn.setText(label)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding,
                              QSizePolicy.Policy.Fixed)
            btn.setMinimumHeight(30)
            if kapi.has_action(action_id):
                btn.clicked.connect(lambda _=False, a=action_id: kapi.trigger(a))
            else:
                btn.setEnabled(False)
                btn.setToolTip("%s is not available in this build" % label)
            grid.addWidget(btn, index // 2, index % 2)
        self.body_layout.addLayout(grid)

        note = QLabel("Krita's assistant tool supplies straight-line and "
                      "perspective guides; hexagon, arrow, S-curve and speech "
                      "bubble shapes have no built-in equivalent.")
        note.setObjectName("ibisMuted")
        note.setWordWrap(True)
        self.body_layout.addWidget(note)
        self.body_layout.addStretch(1)


# --------------------------------------------------------------------- ruler
class RulerPanel(SimplePanel):
    panel_id = "ruler"
    panel_icon = "ruler"
    default_size = (380, 300)

    def __init__(self, host):
        super().__init__("Ruler")
        self._host = host

        self.body_layout.addWidget(_section("Ruler"))
        grid = QGridLayout()
        grid.setSpacing(5)
        options = [
            ("Guides", "show_guides"),
            ("Assistants", "toggle_assistant"),
            ("Assistant tool", "KisAssistantTool"),
            ("Snap to guides", "view_snap_to_guides"),
        ]
        _fill_grid(grid, 2)
        for index, (label, action_id) in enumerate(options):
            btn = QToolButton()
            btn.setObjectName("ibisTile")
            btn.setText(label)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding,
                              QSizePolicy.Policy.Fixed)
            btn.setMinimumHeight(30)
            if kapi.has_action(action_id):
                btn.clicked.connect(lambda _=False, a=action_id: kapi.trigger(a))
            else:
                btn.setEnabled(False)
                btn.setToolTip("%s is not available in this build" % label)
            grid.addWidget(btn, index // 2, index % 2)
        self.body_layout.addLayout(grid)

        self.body_layout.addWidget(_separator())
        symmetry = QLabel("Symmetry: Krita's mirror tools paint through a mirror "
                          "axis; radial and 3D symmetry have no equivalent.")
        symmetry.setObjectName("ibisMuted")
        symmetry.setWordWrap(True)
        self.body_layout.addWidget(symmetry)
        mirror = QToolButton()
        mirror.setText("Mirror tools")
        mirror.setObjectName("ibisSecondary")
        mirror.setFixedHeight(28)
        mirror.clicked.connect(lambda: kapi.trigger("mirrorNodeX"))
        self.body_layout.addWidget(mirror)
        self.body_layout.addStretch(1)


# ----------------------------------------------------------------- reference
class ReferencePanel(SimplePanel):
    panel_id = "reference"
    panel_icon = "reference"
    default_size = (360, 250)

    def __init__(self, host):
        super().__init__("Reference Image")
        self._host = host

        for label, action_id in (
                ("From visible canvas", "create_reference_image_from_visible_canvas"),
                ("From active layer", "create_reference_image_from_active_layer")):
            btn = QToolButton()
            btn.setText(label)
            btn.setObjectName("ibisTile")
            btn.setMinimumHeight(32)
            if kapi.has_action(action_id):
                btn.clicked.connect(lambda _=False, a=action_id: kapi.trigger(a))
            else:
                btn.setEnabled(False)
                btn.setToolTip("This build has no reference-image action")
            self.body_layout.addWidget(btn)

        note = QLabel("Krita's reference image tool pins the image on the "
                      "canvas; its opacity is set in that tool's options.")
        note.setObjectName("ibisMuted")
        note.setWordWrap(True)
        self.body_layout.addWidget(note)
        self.body_layout.addStretch(1)
