"""Plus button inside the Colour panel (Wide Gamut + Palette tabs).

The Colour button on the main controls bar opens one pinned panel with two
tabs: Wide Gamut Color Selector and Palette. This module adds a small "+"
button to that panel's tab bar, at the right corner. Clicking it opens the
ChromaCraft engine as its own top-level window, the same way the "+" on the
Brush Presets tab opens Krita's Brush Editor window.
"""

from .log import log

try:
    from PyQt6.QtCore import Qt, QSize, QTimer
    from PyQt6.QtWidgets import QToolButton
except ImportError:  # Krita 5
    from PyQt5.QtCore import Qt, QSize, QTimer
    from PyQt5.QtWidgets import QToolButton


BUTTON_NAME = "chromacraftOpenButton"
BUTTON_TOOLTIP = "Open ChromaCraft"

# Tabs that must never sit in the hover sidebar. ChromaCraft opens only from
# the "+" button as its own window.
_EXTRA_TAB_TOKENS = ("chromacraft", "harmony", "omnicolor", "color engine",
                     "material palette engine", "palette engine")


def _is_chromacraft_tab(tab):
    text = ""
    for getter in ("windowTitle", "toolTip", "objectName"):
        try:
            value = getattr(tab, getter)()
        except Exception:
            value = ""
        text += " " + (value or "")
    for child in tab.findChildren(QToolButton):
        try:
            text += " " + (child.toolTip() or "")
        except Exception:
            pass
    text = text.lower()
    if "wide gamut" in text:
        return False
    return any(token in text for token in _EXTRA_TAB_TOKENS)


def _remove_chromacraft_tabs(panel):
    """Remove any stray ChromaCraft/colour-engine tab from the panel."""
    tabs = getattr(panel, "tabs", None)
    if tabs is None:
        return
    try:
        for index in range(tabs.count() - 1, -1, -1):
            page = tabs.widget(index)
            if page is None:
                continue
            title = tabs.tabText(index) or ""
            if not _is_chromacraft_tab(page) and not any(
                    token in title.lower() for token in _EXTRA_TAB_TOKENS):
                continue
            tabs.removeTab(index)
            try:
                page.hide()
            except Exception:
                pass
            log("removed stray ChromaCraft tab from hover panel")
    except Exception:
        log("could not clean ChromaCraft tabs")


def _open_chromacraft():
    """Open (or raise) the ChromaCraft window without blocking Krita."""
    try:
        from chromacraft.chromacraft_window import open_chromacraft
        open_chromacraft()
    except Exception:
        log("could not open ChromaCraft")


def _existing_plus(panel):
    for child in panel.findChildren(QToolButton):
        try:
            if child.objectName() == BUTTON_NAME:
                return child
        except Exception:
            continue
    return None


def attach_chromacraft_plus(panel):
    """Put the "+" button in the tab bar corner of the Colour panel."""
    if panel is None:
        return None
    tabs = getattr(panel, "tabs", None)
    if tabs is None:
        return None
    _remove_chromacraft_tabs(panel)
    QTimer.singleShot(0, lambda: _remove_chromacraft_tabs(panel))
    existing = _existing_plus(panel)
    if existing is not None:
        return existing

    button = QToolButton(tabs)
    button.setObjectName(BUTTON_NAME)
    button.setAccessibleName(BUTTON_TOOLTIP)
    button.setText("+")
    button.setToolTip(BUTTON_TOOLTIP)
    button.setFixedSize(QSize(24, 22))
    button.setAutoRaise(True)
    button.clicked.connect(lambda _checked=False: _open_chromacraft())
    corner = getattr(getattr(Qt, "Corner", Qt), "TopRightCorner")
    tabs.setCornerWidget(button, corner)
    try:
        extra = getattr(panel, "extra", None)
        if isinstance(extra, list):
            extra.append(button)
    except Exception:
        pass
    return button
