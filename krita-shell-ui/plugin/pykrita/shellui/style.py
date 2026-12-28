"""One QSS sheet built from the SHELL_SPEC.md design tokens.

Selectors are scoped to Krita's main window class or to the objectName of an
existing docker / toolbar.  No new widgets are created by this module.
"""

DARK_DOCKS = (
    "PresetDocker",            # Brush
    "ColorSelectorNg",         # Color
    "PaletteDocker",           # Color > Palette
    "SpecificColorSelector",   # Color > RGB
)
LIGHT_DOCKS = (
    "KisLayerBox",             # Layers
    "TextProperties",          # Text
    "GridDocker",              # Grid Settings
    "sharedtooldocker",        # Tool Options
    "BrushHudDocker",          # Quick Adjust
    "PatternDocker",           # Materials
    "SvgSymbolCollectionDocker",  # Materials > Symbols
)

# Tokens copied from SHELL_SPEC.md section 8.
T = {
    "canvas": "#7d7d7d",
    "appbar": "#f2f2f2",
    "line": "#cfcfcf",
    "rail": "#dcdcdc",
    "rail_line": "#b8b8b8",
    "dock": "#eeeeee",
    "dock_line": "#c4c4c4",
    "panel": "#f7f7f7",
    "ink": "#1f1f1f",
    "ink_soft": "#3c3c3c",
    "accent": "#2f7cf6",
    "accent_soft": "rgba(47,124,246,0.14)",
    "hover": "rgba(0,0,0,0.06)",
    "button": "#e3e3e3",
    "button_hover": "#d6d6d6",
    "input": "#f4f4f4",
    "menu": "#f4f4f4",
    "ib_bg": "#5b5b5b",
    "ib_head": "#4a4a4a",
    "ib_line": "#6a6a6a",
    "ib_blue": "#3f7fe0",
    "ib_border": "#3a3a3a",
    "ib_text": "#f2f2f2",
    "ib_footer": "#525252",
    "ib_thumb": "#8d8d8d",
}


def _selector(docks):
    return ", ".join("QDockWidget#%s" % dock for dock in docks)


def build_qss():
    q = []
    add = q.append

    # ---------------------------------------------------------------- main window
    add("KisMainWindow { background-color: %s; }" % T["canvas"])
    add("KisMainWindow QMdiArea { background-color: %s; }" % T["canvas"])

    # Menu bar / app bar equivalent.
    add(
        'KisMainWindow QMenuBar { background-color: %s; color: #2b2b2b; '
        'border-bottom: 1px solid %s; font-family: "Noto Sans"; '
        'font-size: 13px; padding: 2px 4px; }' % (T["appbar"], T["line"])
    )
    add(
        "KisMainWindow QMenuBar::item { background-color: transparent; "
        "color: %s; padding: 4px 8px; border-radius: 4px; }" % T["ink_soft"]
    )
    add(
        "KisMainWindow QMenuBar::item:selected { background-color: "
        "rgba(0,0,0,0.07); color: #111111; }"
    )
    add(
        "KisMainWindow QMenuBar::item:pressed { background-color: "
        "rgba(0,0,0,0.12); }"
    )
    add(
        "KisMainWindow QMenu { background-color: %s; color: %s; "
        "border: 1px solid %s; border-radius: 6px; padding: 4px; "
        'font-family: "Noto Sans"; font-size: 13px; }'
        % (T["menu"], T["ink"], T["line"])
    )
    add(
        "KisMainWindow QMenu::item { padding: 6px 8px; border-radius: 4px; }"
    )
    add(
        "KisMainWindow QMenu::item:selected { background-color: %s; }"
        % T["hover"]
    )
    add(
        "KisMainWindow QMenu::separator { height: 1px; background-color: %s; "
        "margin: 4px 2px; }" % T["line"]
    )

    # Dock tab bar (the Color / Materials group is docked; see MAPPING.md).
    add(
        "KisMainWindow QMainWindowTabBar::tab { background-color: %s; "
        "color: %s; border: 1px solid %s; padding: 5px 10px; "
        "border-radius: 3px; margin: 2px; font-size: 12px; }"
        % (T["ib_head"], "#dcdcdc", T["ib_border"])
    )
    add(
        "KisMainWindow QMainWindowTabBar::tab:selected { background-color: %s; "
        "color: #ffffff; }" % T["ib_blue"]
    )
    add(
        "KisMainWindow QMainWindowTabBar::tab:hover:!selected { "
        "background-color: rgba(255,255,255,0.10); }"
    )
    add(
        "KisMainWindow QMainWindowTabBar { background-color: %s; }"
        % T["ib_bg"]
    )

    # Status bar = bottom dock.
    add(
        "KisMainWindow QStatusBar { background-color: %s; color: %s; "
        "border-top: 1px solid %s; min-height: 58px; max-height: 58px; "
        "padding: 0 10px; }" % (T["dock"], T["ink"], T["dock_line"])
    )
    add(
        "KisMainWindow QStatusBar QLabel { color: %s; font-size: 12px; }"
        % T["ink"]
    )
    add(
        "KisMainWindow QStatusBar QToolButton { background-color: #fbfbfb; "
        "color: %s; border: 1px solid rgba(0,0,0,0.10); border-radius: 14px; "
        "min-width: 28px; max-width: 28px; min-height: 28px; "
        "max-height: 28px; padding: 0; }" % T["ink"]
    )
    add(
        "KisMainWindow QStatusBar QToolButton:hover { background-color: #ffffff; }"
    )
    add(
        "KisMainWindow QStatusBar QSlider::groove:horizontal { height: 3px; "
        "background-color: %s; border-radius: 1px; }" % T["line"]
    )
    add(
        "KisMainWindow QStatusBar QSlider::handle:horizontal { width: 12px; "
        "height: 12px; margin: -5px 0; background-color: %s; "
        "border-radius: 6px; }" % T["ink"]
    )
    add(
        "KisMainWindow QStatusBar QComboBox, "
        "KisMainWindow QStatusBar QLineEdit { background-color: %s; "
        "color: %s; border: 1px solid %s; border-radius: 4px; "
        "padding: 1px 5px; }" % (T["input"], T["ink"], T["line"])
    )

    # Floating Undo/Redo toolbar, top-right cluster approximation.
    # No min-width/min-height here: size-changing QSS can leave stale size
    # hints on toolbar buttons after the sheet is removed.
    for prefix in ("", "KisMainWindow "):
        add(
            "%sQToolBar#editToolBar { background-color: %s; spacing: 4px; }"
            % (prefix, T["appbar"])
        )
        add(
            "%sQToolBar#editToolBar QToolButton { background-color: #f9f9f9; "
            "color: %s; border-radius: 12px; }" % (prefix, T["ink"])
        )
        add(
            "%sQToolBar#editToolBar QToolButton:hover { "
            "background-color: #ffffff; }" % prefix
        )
        add(
            "%sQToolBar#editToolBar QToolButton:disabled { "
            "color: rgba(0,0,0,0.40); }" % prefix
        )

    # --------------------------------------------------------------- tool rail
    add(
        "QDockWidget#ToolBox { background-color: %s; "
        "border-right: 1px solid %s; }" % (T["rail"], T["rail_line"])
    )
    add(
        "QDockWidget#ToolBox QWidget { background-color: %s; color: #2b2b2b; }"
        % T["rail"]
    )
    add("QDockWidget#ToolBox QScrollArea { border: none; background-color: %s; }" % T["rail"])
    add(
        "QDockWidget#ToolBox QToolButton { background-color: transparent; "
        "color: #2b2b2b; border: none; border-radius: 6px; padding: 3px; "
        "font-size: 9px; }"
    )
    add(
        "QDockWidget#ToolBox QToolButton:hover { "
        "background-color: rgba(255,255,255,0.60); }"
    )
    add(
        "QDockWidget#ToolBox QToolButton:checked { background-color: #ffffff; "
        "border-left: 3px solid %s; }" % T["accent"]
    )

    # ----------------------------------------------------------- dark ibis docks
    dark = _selector(DARK_DOCKS)
    add(
        "%s { background-color: %s; color: %s; border: 1px solid %s; }"
        % (dark, T["ib_bg"], T["ib_text"], T["ib_border"])
    )
    add(
        "%s QWidget { background-color: %s; color: %s; }"
        % (dark, T["ib_bg"], T["ib_text"])
    )
    add(
        "%s KoDockWidgetTitleBar { background-color: %s; "
        "border-bottom: 1px solid %s; }"
        % (dark, T["ib_head"], T["ib_border"])
    )
    add(
        "%s KoDockWidgetTitleBar QLabel { color: #ffffff; "
        'font-family: "Noto Sans"; font-size: 13px; font-weight: 500; }' % dark
    )
    add("%s QLabel { color: %s; }" % (dark, T["ib_text"]))
    add(
        "%s QLineEdit, %s QSpinBox, %s QDoubleSpinBox, %s QComboBox "
        "{ background-color: %s; color: %s; border: 1px solid %s; "
        "border-radius: 4px; padding: 2px 6px; selection-background-color: %s; }"
        % (dark, dark, dark, dark, T["ib_head"], T["ib_text"], T["ib_line"],
           T["ib_blue"])
    )
    add(
        "%s QPushButton, %s QToolButton { background-color: %s; color: %s; "
        "border: 1px solid %s; border-radius: 4px; padding: 3px 7px; }"
        % (dark, dark, T["ib_footer"], T["ib_text"], T["ib_line"])
    )
    add(
        "%s QPushButton:hover, %s QToolButton:hover { "
        "background-color: rgba(255,255,255,0.08); }" % (dark, dark)
    )
    add(
        "%s QToolButton:checked { background-color: %s; color: #ffffff; }"
        % (dark, T["ib_blue"])
    )
    add(
        "%s QAbstractItemView { background-color: %s; color: %s; "
        "border: 1px solid %s; alternate-background-color: %s; "
        "selection-background-color: rgba(63,127,224,0.38); "
        "selection-color: #ffffff; }"
        % (dark, T["ib_bg"], T["ib_text"], T["ib_border"], T["ib_footer"])
    )
    add(
        "%s QScrollBar:vertical { width: 9px; background: transparent; }" % dark
    )
    add(
        "%s QScrollBar::handle:vertical { background-color: %s; "
        "border-radius: 4px; min-height: 20px; }" % (dark, T["ib_thumb"])
    )
    add(
        "%s QScrollBar::add-line:vertical, %s QScrollBar::sub-line:vertical "
        "{ height: 0; }" % (dark, dark)
    )

    # ------------------------------------------------------------ light docks
    light = _selector(LIGHT_DOCKS)
    add(
        "%s { background-color: %s; color: %s; border: 1px solid %s; }"
        % (light, T["panel"], T["ink"], T["line"])
    )
    add(
        "%s QWidget { background-color: %s; color: %s; }"
        % (light, T["panel"], T["ink"])
    )
    add(
        "%s KoDockWidgetTitleBar { background-color: %s; "
        "border-bottom: 1px solid %s; }" % (light, T["panel"], T["line"])
    )
    add(
        "%s KoDockWidgetTitleBar QLabel { color: %s; "
        'font-family: "Noto Sans"; font-size: 12px; font-weight: 500; }'
        % (light, T["ink_soft"])
    )
    add(
        "%s QLineEdit, %s QSpinBox, %s QDoubleSpinBox, %s QComboBox "
        "{ background-color: %s; color: %s; border: 1px solid %s; "
        "border-radius: 4px; padding: 2px 6px; selection-background-color: %s; "
        "selection-color: #ffffff; }"
        % (light, light, light, light, T["input"], T["ink"], T["line"],
           T["accent"])
    )
    add(
        "%s QPushButton { background-color: %s; color: %s; "
        "border: 1px solid %s; border-radius: 4px; padding: 4px 10px; }"
        % (light, T["button"], T["ink"], T["line"])
    )
    add(
        "%s QPushButton:hover { background-color: %s; }"
        % (light, T["button_hover"])
    )
    add(
        "%s QToolButton { background-color: transparent; color: %s; "
        "border: 1px solid transparent; border-radius: 4px; padding: 2px; }"
        % (light, T["ink"])
    )
    add(
        "%s QToolButton:hover { background-color: %s; }" % (light, T["hover"])
    )
    add(
        "%s QToolButton:checked { background-color: %s; border: 1px solid %s; }"
        % (light, T["accent_soft"], T["accent"])
    )
    add(
        "%s QAbstractItemView { background-color: #ffffff; color: %s; "
        "border: 1px solid %s; selection-background-color: %s; "
        "selection-color: #ffffff; }"
        % (light, T["ink"], T["line"], T["accent"])
    )
    add(
        "%s QScrollBar:vertical { width: 9px; background: transparent; }" % light
    )
    add(
        "%s QScrollBar::handle:vertical { background-color: %s; "
        "border-radius: 4px; min-height: 20px; }" % (light, T["line"])
    )
    add(
        "%s QScrollBar::add-line:vertical, %s QScrollBar::sub-line:vertical "
        "{ height: 0; }" % (light, light)
    )

    return "\n".join(q) + "\n"
