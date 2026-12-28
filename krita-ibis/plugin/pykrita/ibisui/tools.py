"""Tool Switcher: ibisPaint's 15 tools mapped to real Krita tools."""

try:
    from PyQt6.QtWidgets import QToolButton, QGridLayout, QLabel, QVBoxLayout
    from PyQt6.QtCore import Qt, QSize
except ImportError:  # Krita 5
    from PyQt5.QtWidgets import QToolButton, QGridLayout, QLabel, QVBoxLayout
    from PyQt5.QtCore import Qt, QSize

from . import icons, kapi
from .floating import FloatingPanel

# (label, icon, action id or None, note)
TOOLS = [
    ("Transform", "move", "KisToolTransform", ""),
    ("Magic Wand", "wand", "KisToolSelectContiguous", ""),
    ("Lasso", "lasso", "KisToolSelectOutline", ""),
    ("Filter", "filter", "KritaFilter/KisToolFilter", ""),
    ("Brush", "brush", "KritaShape/KisToolBrush", ""),
    ("Eraser", "eraser", None, "Brush tool with eraser mode"),
    ("Smudge", "smudge", "KritaSmudgeBrush/KisToolSmudge", ""),
    ("Blur", "blur", None,
     "Krita has no blur tool; use a Filter brush preset"),
    ("Special Pen", "special", None, "Opens the Special Pen group in Brush"),
    ("Bucket", "bucket", "KritaFill/KisToolFill", ""),
    ("Vector", "vector", "KritaShape/KisToolPath", ""),
    ("Text", "text", "KritaShape/KisToolText", ""),
    ("Frame Divider", "frame", None,
     "Krita has no panel-splitting tool"),
    ("Eyedropper", "dropper", "KritaSelected/KisToolColorSampler", ""),
    ("Canvas", "canvas", None,
     "Use Image ▸ Resize Canvas; no single canvas tool"),
]


class ToolPanel(FloatingPanel):
    panel_id = "tools"
    # Tall enough for five rows of tiles: a shorter panel squeezed the grid.
    default_size = (350, 410)
    panel_icon = "tools"
    anchor_spec = ("center", "middle")
    anchor_offset = (0, 10)

    def __init__(self, host):
        super().__init__("Tool Switcher")
        self._host = host
        grid = QGridLayout()
        grid.setSpacing(5)
        for index, (label, glyph, action_id, note) in enumerate(TOOLS):
            btn = QToolButton()
            btn.setObjectName("ibisTile")
            btn.setIcon(icons.icon(glyph, 18))
            btn.setText(label)
            btn.setToolButtonStyle(
                getattr(getattr(Qt, "ToolButtonStyle", Qt),
                        "ToolButtonTextUnderIcon"))
            btn.setFixedSize(QSize(96, 62))
            btn.setStyleSheet(btn.styleSheet() + "QToolButton{font-size:10px;}")
            if label == "Eraser":
                btn.setToolTip(note)
                btn.clicked.connect(self._eraser)
            elif label == "Special Pen":
                btn.setToolTip(note)
                btn.clicked.connect(self._special_pen)
            elif action_id is None:
                btn.setEnabled(False)
                btn.setToolTip("%s — not available in this build: %s"
                               % (label, note))
            else:
                if not kapi.has_action(action_id):
                    btn.setEnabled(False)
                    btn.setToolTip("%s — this build has no %s action"
                                   % (label, action_id))
                else:
                    btn.setToolTip(label)
                    btn.clicked.connect(
                        lambda _=False, a=action_id: kapi.trigger(a))
            grid.addWidget(btn, index // 3, index % 3)
        grid.setRowStretch(len(TOOLS) // 3 + 1, 1)

        self.body_layout.addLayout(grid)

        self.note = QLabel("")
        self.note.setObjectName("ibisMuted")
        self.note.setWordWrap(True)
        self.body_layout.addWidget(self.note)
        self.body_layout.addStretch(1)

    def _eraser(self):
        kapi.select_brush_tool()
        kapi.set_eraser_mode(True)
        self.close()

    def _special_pen(self):
        panel = self._host.get("brush")
        if panel is None:
            return
        panel.show_panel()
        panel._category = "Special Pen"
        panel._tab = "Basic"
        panel.rail.setCurrentRow(len(panel.rail) - 1)
        panel._dirty = True
        panel._sync_tabs()
        panel.refresh()
        self.close()
