"""Canvas Studio visual tokens: one dark neutral family, one accent."""

INK = "#15171a"          # surface base
PANEL = "rgba(24, 26, 30, 244)"
BORDER = "rgba(255, 255, 255, 34)"
HAIRLINE = "rgba(255, 255, 255, 18)"
TEXT = "#dfe3e8"
MUTED = "#8d949d"
ACCENT = "#4f8fd8"       # selection
ACCENT_SOFT = "rgba(79, 143, 216, 0.22)"
HOVER = "rgba(255, 255, 255, 0.09)"
RADIUS = 10
CHIP = "rgba(20, 22, 26, 236)"   # floating value bubble

STYLE = """
QWidget#csBody { background: transparent; }
QToolButton {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 2px;
    color: #dfe3e8;
    font-size: 11px;
}
QToolButton:hover { background: rgba(255,255,255,0.09); }
QToolButton:checked {
    background: rgba(79,143,216,0.24);
    border-color: rgba(122,176,235,0.65);
}
QToolButton:disabled { opacity: 0.35; }
QToolButton[csEdit="true"] {
    border: 1px dashed rgba(122, 176, 235, 0.72);
    background: rgba(79, 143, 216, 0.10);
}
QToolButton[csEdit="true"]:hover {
    background: rgba(79, 143, 216, 0.22);
    border-color: rgba(122, 176, 235, 0.95);
}
QToolTip {
    background: #23262b;
    color: #e7eaee;
    border: 1px solid rgba(255,255,255,0.18);
    padding: 4px 7px;
}
QLabel { color: #dfe3e8; }
QLabel#csLabel { color: #8d949d; font-size: 10px; }
QLabel#csValue { color: #dfe3e8; font-size: 11px; }
QSlider::groove:horizontal {
    height: 3px; background: rgba(255,255,255,0.16); border-radius: 2px;
}
QSlider::handle:horizontal {
    width: 11px; margin: -5px 0; border-radius: 5px; background: #cfd6de;
}
QSlider::sub-page:horizontal { background: #4f8fd8; border-radius: 2px; }
QSlider::groove:vertical {
    width: 3px; background: rgba(255,255,255,0.16); border-radius: 2px;
}
QSlider::handle:vertical {
    height: 11px; margin: 0 -5px; border-radius: 5px; background: #cfd6de;
}
QSlider::sub-page:vertical { background: #4f8fd8; border-radius: 2px; }
/* Brush editor sliders paint their own rounded pill, fill and handle. */
QSlider#csBrushSlider {
    background: transparent;
    border: 0;
}
QSpinBox {
    background: rgba(255,255,255,0.06);
    border: 1px solid rgba(255,255,255,0.14);
    border-radius: 5px; color: #dfe3e8; padding: 1px 3px;
}
QLineEdit#csChipEdit {
    background: transparent; border: 0; padding: 0;
    color: #eef1f4; font-size: 11px; selection-background-color: #4f8fd8;
}
/* A bar floating on the canvas: brighter track so it reads on any artwork. */
QSlider[csOnCanvas="true"]::groove:vertical {
    width: 3px; background: rgba(126,134,143,0.95); border-radius: 2px;
}
QSlider[csOnCanvas="true"]::handle:vertical {
    height: 11px; margin: 0 -5px; border-radius: 5px;
    background: #f7fafc; border: 1px solid rgba(20,22,26,0.85);
}
QSlider[csOnCanvas="true"]::sub-page:vertical {
    background: #4f8fd8; border-radius: 2px;
}
/* The focus toggle floats over the reference image, so it needs its own
   plate to stay readable on any picture. */
QToolButton#csFocusToggle {
    background: rgba(18, 19, 22, 0.82);
    border: 1px solid rgba(255, 255, 255, 0.30);
    border-radius: 6px;
    padding: 2px 8px;
    color: #eef1f4;
}
QToolButton#csFocusToggle:hover {
    background: rgba(40, 45, 52, 0.94);
    border-color: rgba(122, 176, 235, 0.75);
}
QTabWidget::pane { border: 0; }
QTabBar::tab {
    background: transparent; color: #8d949d;
    padding: 4px 10px; border-bottom: 2px solid transparent;
}
QTabBar::tab:selected { color: #dfe3e8; border-bottom-color: #4f8fd8; }
"""
