"""Discover the live Toolbox, including its own grouping.

Krita builds the toolbox as one panel widget per tool group: the widget names
are ``main``, ``navigation`` and ``<n> Krita/<Group>`` (Shape, Transform, Fill,
View, Select). Each panel owns its QToolButtons in the native grid order, so
reading those panels is the authoritative inventory *and* grouping of this
build. Nothing here is guessed from keywords.
"""

import re

try:
    from PyQt6.QtCore import QPoint
    from PyQt6.QtWidgets import QToolButton, QWidget
except ImportError:  # Krita 5
    from PyQt5.QtCore import QPoint
    from PyQt5.QtWidgets import QToolButton, QWidget

from ..core import bridge
from ..core.log import log

# The toolbox group panels follow this naming scheme; "dynamic" is an empty
# placeholder Krita keeps for tools registered at runtime.
_PANEL = re.compile(r"^(main|navigation|\d+ Krita/[A-Za-z]+)$")
_EMPTY_PANELS = ("dynamic",)

_LABELS = {
    "main": "Main",
    "navigation": "Navigation",
}


class ToolEntry:
    __slots__ = ("id", "label", "icon", "category", "action", "button")

    def __init__(self, tool_id, label, icon, category, action, button=None):
        self.id = tool_id
        self.label = label
        self.icon = icon
        self.category = category
        self.action = action
        self.button = button

    def checked(self):
        # Tool actions themselves are not checkable in Krita; the toolbox's own
        # button is the thing that knows which tool is active.
        for owner in (self.action, self.button):
            try:
                if owner is not None and owner.isChecked():
                    return True
            except Exception:
                continue
        return False


def _toolbox_docker(win):
    try:
        dockers = win.dockers()
    except Exception:
        return None
    for docker in dockers:
        try:
            if docker.objectName() == "ToolBox":
                return docker
        except Exception:
            continue
    return None


def label_for(category):
    """Human label for a native group panel name."""
    if category in _LABELS:
        return _LABELS[category]
    name = _PANEL.match(category)
    if name:
        tail = category.split("/")[-1].strip()
        if tail:
            return tail
    return category.replace("_", " ").title()


def key_for(panel_name):
    """Stable, settings-safe key: 'main', 'shape', 'select', ..."""
    tail = panel_name.split("/")[-1].strip().lower()
    return tail or panel_name.lower()


def _panel_order(docker, panel):
    try:
        point = panel.mapTo(docker, QPoint(0, 0))
        return (point.y(), point.x())
    except Exception:
        return (0, 0)


def _panel_widgets(docker):
    """Group panels in their native top-to-bottom order."""
    found = []
    seen = set()
    try:
        widgets = docker.findChildren(QWidget)
    except Exception:
        return found
    for widget in widgets:
        try:
            name = widget.objectName()
        except Exception:
            continue
        if not name or name in _EMPTY_PANELS or not _PANEL.match(name):
            continue
        key = key_for(name)
        if key in seen:
            continue
        try:
            buttons = [b for b in widget.findChildren(QToolButton)
                       if b.parent() is widget]
        except Exception:
            buttons = []
        if not buttons:
            continue
        seen.add(key)
        found.append((_panel_order(docker, widget), key, name, widget, buttons))
    found.sort(key=lambda item: item[0])
    return [(key, name, widget, buttons) for _order, key, name, widget, buttons
            in found]


def _ordered(buttons):
    def sort_key(button):
        try:
            geo = button.geometry()
            return (geo.y(), geo.x())
        except Exception:
            return (0, 0)
    return sorted(buttons, key=sort_key)


def discover(win=None):
    """Return {group key: [ToolEntry]} in native toolbox order."""
    if win is None:
        win = bridge.window()
    result = {}
    if win is None:
        return result
    docker = _toolbox_docker(win)
    if docker is None:
        log("toolbox docker not found")
        return result

    seen_ids = set()
    for key, name, widget, buttons in _panel_widgets(docker):
        entries = []
        for button in _ordered(buttons):
            try:
                tool_id = button.objectName()
            except Exception:
                continue
            if not tool_id or tool_id in seen_ids:
                continue
            act = bridge.action(tool_id)
            if act is None:
                continue
            seen_ids.add(tool_id)
            icon = None
            try:
                icon = act.icon()
            except Exception:
                icon = None
            if icon is None or icon.isNull():
                icon = button.icon()
            label = bridge.action_text(tool_id, tool_id)
            entries.append(ToolEntry(tool_id, label, icon, key, act, button))
        if entries:
            result[key] = entries

    if not result:
        # Last resort: every button in the docker, ungrouped but real.
        entries = []
        try:
            for button in docker.findChildren(QToolButton):
                tool_id = button.objectName()
                if not tool_id or tool_id in seen_ids:
                    continue
                act = bridge.action(tool_id)
                if act is None:
                    continue
                seen_ids.add(tool_id)
                entries.append(ToolEntry(tool_id,
                                         bridge.action_text(tool_id, tool_id),
                                         button.icon(), "tools", act, button))
        except Exception:
            entries = []
        if entries:
            result["tools"] = entries
        log("toolbox groups not found; using a single flat group")
    return result


def tool_icon(entries, *tokens):
    """The native icon of the first tool whose id or label matches a token."""
    for tools in entries.values():
        for tool in tools:
            text = ("%s %s" % (tool.id, tool.label)).lower()
            if not any(token in text for token in tokens):
                continue
            if tool.icon is not None and not tool.icon.isNull():
                return tool.icon
    return None


def category_icon(tools):
    """The group's own first tool icon, so no icon is invented."""
    for tool in tools:
        if tool.icon is not None and not tool.icon.isNull():
            return tool.icon
    return None
