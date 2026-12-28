"""Colours and stylesheet for the ibisPaint-style compact workspace.

Values are taken from the reference prototype: translucent grey floating
panels, one blue accent, no gradients, hairline separators.
"""

# --- palette --------------------------------------------------------------
TEXT = "#f5f6f7"
MUTED = "#c8cbcf"
DIM = "#9aa3ad"
ACCENT = "#7faef0"
ACCENT_SOFT = "#3c5474"
PANEL = "#444648"
PANEL_DEEP = "#3a3c3e"
WELL = "#333537"
LINE = "#5a5d60"
CANVAS = "#bdbdbd"
STRIP_TOP = "#aeb0b2"
STRIP_BOTTOM = "#606366"
STRIP_LINE = "#85898c"
DANGER = "#ef8585"
GOOD = "#82d3ad"


STYLE = """
QWidget {
    color: %(text)s;
    font-size: 11px;
}
QWidget#ibisTopStrip   { background: %(strip_top)s; }
QWidget#ibisBottomStrip{ background: %(strip_bottom)s; }
QWidget#ibisFloat {
    background: transparent;
    border: none;
}
QWidget#ibisFloatBody { background: transparent; }

QLabel { background: transparent; }
QLabel#ibisTitle      { font-size: 14px; font-weight: 600; color: #ffffff; }
QLabel#ibisEyebrow    { font-size: 9px; color: #c8cbcf; letter-spacing: 0.08em; }
QLabel#ibisMuted      { color: %(muted)s; }
QLabel#ibisValue      { font-family: "monospace"; color: #eef2f7; }
QLabel#ibisBadge      { background: #f2f2f2; color: #333333; border-radius: 4px;
                        font-size: 9px; padding: 0 3px; }

QToolButton#ibisIcon {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 2px;
}
QToolButton#ibisIcon:hover   { background: rgba(255,255,255,0.16); }
QToolButton#ibisIcon:pressed,
QToolButton#ibisIcon:checked { background: rgba(20,25,32,0.45);
                               border-color: rgba(255,255,255,0.45); }

QToolButton#ibisRound {
    background: #7d8082;
    border: 1px solid rgba(255,255,255,0.22);
    border-radius: 17px;
}
QToolButton#ibisRound:hover  { background: #5e6265; border-color: #e4e5e6; }
QToolButton#ibisRound:checked{ background: #4a4d50; border-color: #f2f2f2; }

QToolButton#ibisFlat {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 2px;
}
QToolButton#ibisFlat:hover  { background: rgba(255,255,255,0.12); }
QToolButton#ibisFlat:checked{ background: rgba(127,174,240,0.30);
                              border-color: %(accent)s; }

QToolButton#ibisTile {
    background: rgba(255,255,255,0.06);
    border: 1px solid rgba(255,255,255,0.18);
    border-radius: 7px;
    padding: 4px;
}
QToolButton#ibisTile:hover  { background: rgba(255,255,255,0.16); }
QToolButton#ibisTile:checked{ background: rgba(127,174,240,0.30);
                              border-color: %(accent)s; }

QPushButton#ibisPrimary {
    background: #395779;
    border: 1px solid #5e82ad;
    border-radius: 6px;
    padding: 6px 12px;
}
QPushButton#ibisPrimary:hover { background: #496d94; }
QPushButton#ibisSecondary {
    background: #303945;
    border: 1px solid #424e5d;
    border-radius: 6px;
    padding: 6px 11px;
}
QPushButton#ibisSecondary:hover { background: #43536a; }

QLineEdit#ibisField {
    background: #171c22;
    border: 1px solid #5d636a;
    border-radius: 5px;
    padding: 4px 6px;
    selection-background-color: %(accent)s;
}
QComboBox#ibisCombo {
    background: #333537;
    border: 1px solid #5d636a;
    border-radius: 5px;
    padding: 4px 6px;
}
QComboBox#ibisCombo QAbstractItemView {
    background: #333537;
    selection-background-color: %(accent_soft)s;
}

QSlider::groove:horizontal {
    height: 4px;
    background: #2a2c2e;
    border-radius: 2px;
}
QSlider::sub-page:horizontal { background: %(accent)s; border-radius: 2px; }
QSlider::add-page:horizontal { background: #2a2c2e; border-radius: 2px; }
QSlider::handle:horizontal {
    background: #f2f2f2;
    border: none;
    width: 12px;
    height: 12px;
    margin: -4px 0;
    border-radius: 6px;
}

QScrollBar:vertical { background: #444648; width: 9px; margin: 2px; }
QScrollBar::handle:vertical { background: #6f7883; border-radius: 3px;
                             min-height: 26px; }
QScrollBar::handle:vertical:hover { background: #8f99a5; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: #444648; }
QScrollBar:horizontal { background: #444648; height: 9px; margin: 2px; }
QScrollBar::handle:horizontal { background: #6f7883; border-radius: 3px;
                               min-width: 26px; }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QAbstractScrollArea::viewport { background: transparent; }
QListView#ibisRailViewport { background: transparent; }
QScrollBar:vertical {
    width: 7px; background: transparent; border: none; margin: 0;
}
QScrollBar::handle:vertical {
    background: rgba(255,255,255,0.30); border-radius: 3px; min-height: 24px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal {
    height: 7px; background: transparent; border: none; margin: 0;
}
QScrollBar::handle:horizontal {
    background: rgba(255,255,255,0.28); border-radius: 3px; min-width: 24px;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

QListWidget#ibisRail {
    background: transparent;
    border: none;
    outline: none;
}
QListWidget#ibisRail::item {
    color: #dfe3e8;
    border-radius: 5px;
    padding: 6px 5px;
}
QListWidget#ibisRail::item:hover    { background: rgba(255,255,255,0.10); }
QListWidget#ibisRail::item:selected { background: %(accent_soft)s; color: #ffffff; }

QFrame#ibisSep { background: %(line)s; max-height: 1px; min-height: 1px; }
QToolTip {
    background: #11161d;
    color: #e7effb;
    border: 1px solid #5b718d;
    padding: 4px 6px;
}
""" % {
    "text": TEXT,
    "muted": MUTED,
    "panel": PANEL,
    "well": WELL,
    "line": LINE,
    "accent": ACCENT,
    "accent_soft": ACCENT_SOFT,
    "strip_top": STRIP_TOP,
    "strip_bottom": STRIP_BOTTOM,
}
