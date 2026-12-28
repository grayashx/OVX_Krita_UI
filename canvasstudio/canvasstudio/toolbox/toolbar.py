"""Seven native groups as an icon strip; each opened group lists its tools.

The bar shows the seven groups the live Krita toolbox has, one icon per group
and no text, so it stays a slim toolbar. Opening a group lists that group's
tools in its own panel, one row per tool: native icon, tool name beside it.
The group name lives in its tooltip.
"""

import traceback

try:
    from PyQt6.QtCore import Qt, QSize, QPoint, QRect, QTimer, QEvent
    from PyQt6.QtGui import QPainter, QColor, QIcon, QCursor
    from PyQt6.QtWidgets import (QWidget, QToolButton, QVBoxLayout, QBoxLayout,
                                 QLayout, QApplication)
except ImportError:  # Krita 5
    from PyQt5.QtCore import Qt, QSize, QPoint, QRect, QTimer, QEvent
    from PyQt5.QtGui import QPainter, QColor, QIcon, QCursor
    from PyQt5.QtWidgets import (QWidget, QToolButton, QVBoxLayout, QBoxLayout,
                                 QLayout, QApplication)

from ..core import bridge, icons, appearance, bar_settings
from ..core.log import log
from ..core.surface import FloatingSurface, arrow_cursor, push_cursor
from ..style import STYLE, PANEL, BORDER, RADIUS
from . import inventory

ROW = 30
ICON = 20
GAP = 10
PAD = 20
ROW_WIDTH = 32        # icon-only group row
MIN_WIDTH = 108
# These native groups moved to the main controls bar.
MOVED_TO_CONTROLS = ("fill", "transform")

_DIRECTION = getattr(QBoxLayout, "Direction", QBoxLayout)
_CATEGORY_TOKENS = {
    "main": ("brush", "freehand", "paint", "draw", "pencil", "line",
             "airbrush", "pen"),
    "shape": ("shape", "polygon", "rectangle", "ellipse", "circle",
              "curve", "path", "vector"),
    "view": ("view", "zoom", "pan", "rotate", "canvas", "mirror", "flip"),
    "select": ("select", "selection", "outline", "lasso", "wand"),
    "navigation": ("navigation", "pan", "zoom", "move", "rotate", "canvas"),
    "mirror": ("mirror", "flip", "horizontal", "vertical"),
    "history": ("undo", "redo", "history", "revert"),
    "undo": ("undo", "revert", "history", "edit_undo"),
    "redo": ("redo", "forward", "repeat", "history", "edit_redo"),
    "settings": ("configure", "settings", "preferences", "gear", "wrench"),
}


def _beside_icon(button):
    style = getattr(Qt, "ToolButtonStyle", Qt)
    button.setToolButtonStyle(getattr(style, "ToolButtonTextBesideIcon"))


def _width_for(metrics, labels):
    widest = max([metrics.horizontalAdvance(label) for label in labels] or [0])
    return max(MIN_WIDTH, ICON + GAP + widest + PAD)


class ToolFlyout(QWidget):
    """One group's tools: a row per tool, icon with its name beside it."""

    icon_tint = True

    def __init__(self, toolbar):
        super().__init__(toolbar.window())
        self.toolbar_ref = toolbar
        self.setObjectName("csFlyout")
        types = getattr(Qt, "WindowType", Qt)
        self.setWindowFlags(getattr(types, "Tool") | getattr(types, "FramelessWindowHint"))
        self.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_TranslucentBackground, True)
        self.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_StyledBackground, True)
        self.setStyleSheet(STYLE)
        # Its own window, so it needs its own cursor: Krita defines none here
        # and the pointer vanished over the list.
        self.setCursor(arrow_cursor())
        self.rows = QVBoxLayout(self)
        # Without this the layout keeps the previous group's minimum size and
        # a shorter group cannot shrink when the next one has fewer tools.
        self.rows.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.rows.setContentsMargins(6, 6, 6, 6)
        self.rows.setSpacing(2)
        self._buttons = []
        self._tools = {}
        self._base_icons = {}
        self._bar_color = None
        # The list takes the look of the bar that opened it: its colour,
        # transparency, glass mode, glass colour and icon colour.
        self._appearance_kind = "toolbox"
        self._host_bar = None
        self._pinned = False
        self.hide()

    def showEvent(self, event):
        super().showEvent(event)
        push_cursor(self)
        QTimer.singleShot(0, lambda: push_cursor(self))

    def set_appearance_kind(self, kind, host=None):
        """Follow the bar that opened this list."""
        self._appearance_kind = kind or "toolbox"
        self._host_bar = host
        self._bar_color = None
        self._apply_icon_colors()
        self.update()

    def _bar(self):
        if self._bar_color is None:
            self._bar_color = appearance.read_color(self._appearance_kind)
        return self._bar_color

    def bar_color(self):
        return self._bar()

    def set_bar_color(self, color):
        self._bar_color = QColor(color)
        appearance.write_color(self._appearance_kind, self._bar_color)
        self.update()

    def set_bar_transparent(self, on=True):
        if on:
            appearance.make_transparent(self._appearance_kind)
        else:
            appearance.restore_from_transparent(self._appearance_kind)
        self.reload_appearance()

    def reload_appearance(self):
        self._bar_color = None
        self._apply_icon_colors()
        self.update()

    def _appearance_changed(self):
        self.reload_appearance()
        host = self._host_bar
        if host is not None:
            try:
                host.reload_appearance()
            except Exception:
                pass

    def _apply_icon_colors(self):
        color = appearance.read_icon_color(self._appearance_kind)
        for button in self._buttons:
            appearance.apply_button_text_color(button, color)
            base = self._base_icons.get(button.property("toolId"))
            if base is None or base.isNull():
                continue
            button.setIcon(appearance.tint_icon(base, color)
                           if color is not None else base)

    def contextMenuEvent(self, event):
        menu = appearance.build_menu(self, self._appearance_kind,
                                     self._appearance_changed,
                                     with_icons=True)
        point = (event.globalPos() if hasattr(event, "globalPos")
                 else QCursor.pos())
        menu.exec(point)
        event.accept()

    def paintEvent(self, event):
        # Painted, not styled: a translucent tool window does not reliably
        # draw its stylesheet background, which left the list borderless.
        painter = QPainter(self)
        appearance.paint_bar(painter, self.rect().adjusted(1, 1, -2, -2),
                             self._appearance_kind, RADIUS)

    def set_tools(self, tools):
        self._clear_rows()
        width = _width_for(self.fontMetrics(), [tool.label for tool in tools])
        for tool in tools:
            self._add_row(tool, width, lambda _checked=False, entry=tool:
                          self.toolbar_ref.activate(entry))
        self._apply_icon_colors()
        self.rows.activate()
        self.refresh()

    def set_custom_rows(self, rows, picked):
        """Rows that are not native tools; `picked(entry.id)` runs on click."""
        self._clear_rows()
        self._custom_pick = picked
        width = _width_for(self.fontMetrics(), [row.label for row in rows])
        for row in rows:
            self._add_row(row, width, lambda _checked=False, entry=row:
                          self._pick_custom(entry))
        self._apply_icon_colors()
        self.rows.activate()

    def _pick_custom(self, entry):
        picked = getattr(self, "_custom_pick", None)
        self.hide()
        if picked is not None:
            try:
                picked(entry.id)
            except Exception:
                log("flyout row %s pick failed:\n%s"
                    % (entry.id, traceback.format_exc()))

    def _clear_rows(self):
        # Detach the old rows first: a widget scheduled with deleteLater still
        # contributes its size hint until the event loop runs.
        while self.rows.count():
            item = self.rows.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()
        self._buttons = []
        self._tools = {}
        self._base_icons = {}

    def _add_row(self, tool, width, callback):
        button = QToolButton()
        button.setFixedSize(QSize(width, ROW))
        button.setIconSize(QSize(ICON, ICON))
        _beside_icon(button)
        button.setCheckable(True)
        button.setAutoRaise(True)
        button.setIcon(tool.icon)
        self._base_icons[tool.id] = tool.icon
        button.setText(tool.label)
        button.setProperty("toolId", tool.id)
        try:
            button.setChecked(bool(tool.checked()))
        except Exception:
            button.setChecked(False)
        button.clicked.connect(callback)
        self.rows.addWidget(button)
        self._buttons.append(button)
        self._tools[tool.id] = tool

    def _fit(self):
        """Size from the row count: the layout only lays out on show."""
        count = len(self._buttons)
        margins = self.rows.contentsMargins()
        spacing = self.rows.spacing()
        width = 0
        for button in self._buttons:
            width = max(width, button.width())
        width = width or MIN_WIDTH
        width += margins.left() + margins.right()
        height = (margins.top() + margins.bottom()
                  + max(1, count) * ROW + max(0, count - 1) * spacing)
        # Fixed, not resize(): the window system otherwise keeps the previous
        # group's size when the new list is taller.
        self.setFixedSize(width, height)

    def refresh(self):
        for button in self._buttons:
            tool_id = button.property("toolId")
            action = bridge.action(tool_id)
            if action is None:
                continue
            enabled = action.isEnabled()
            button.setEnabled(enabled)
            text = button.text() or bridge.action_text(tool_id, tool_id)
            button.setToolTip(text if enabled
                              else "%s is not available for the current layer" % text)
            entry = self._tools.get(tool_id)
            button.setChecked(enabled and entry is not None and entry.checked())

    def popup(self, point, pinned=None):
        if pinned is not None:
            self._pinned = bool(pinned)
        self._fit()
        screen = self.screen()
        area = screen.availableGeometry() if screen else QRect(0, 0, 1280, 800)
        x = max(area.left() + 4, min(point.x(), area.right() - self.width() - 4))
        y = max(area.top() + 4, min(point.y(), area.bottom() - self.height() - 4))
        self.move(QPoint(x, y))
        self.show()
        self.raise_()

    def enterEvent(self, event):
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.dismiss_if_away()
        super().leaveEvent(event)

    def pin(self, on=True):
        self._pinned = bool(on)

    def _owner_rect(self):
        owner = getattr(self.toolbar_ref, "_flyout_owner", None)
        if owner is None:
            return None
        try:
            return QRect(owner.mapToGlobal(QPoint(0, 0)), owner.size())
        except Exception:
            return None

    @staticmethod
    def _gap_rect(near, far):
        """The strip between two facing rects, so the pointer can cross it."""
        if near.right() < far.left():
            return QRect(near.right() + 1, min(near.top(), far.top()),
                         far.left() - near.right() - 1,
                         max(near.bottom(), far.bottom())
                         - min(near.top(), far.top()) + 1)
        if far.right() < near.left():
            return QRect(far.right() + 1, min(near.top(), far.top()),
                         near.left() - far.right() - 1,
                         max(near.bottom(), far.bottom())
                         - min(near.top(), far.top()) + 1)
        if near.bottom() < far.top():
            return QRect(min(near.left(), far.left()), near.bottom() + 1,
                         max(near.right(), far.right())
                         - min(near.left(), far.left()) + 1,
                         far.top() - near.bottom() - 1)
        if far.bottom() < near.top():
            return QRect(min(near.left(), far.left()), far.bottom() + 1,
                         max(near.right(), far.right())
                         - min(near.left(), far.left()) + 1,
                         near.top() - far.bottom() - 1)
        return QRect()

    def dismiss_if_away(self):
        """Close a hover-opened list at once when the pointer leaves it."""
        if self._pinned or not self.isVisible():
            return
        try:
            pos = QCursor.pos()
        except Exception:
            self.hide()
            return
        if self.frameGeometry().contains(pos):
            return
        owner = self._owner_rect()
        if owner is not None:
            if owner.contains(pos):
                return
            if self._gap_rect(self.frameGeometry(), owner).contains(pos):
                # In the gap on the way to the list: keep it open while the
                # pointer crosses; the next move away closes it at once.
                return
        self.hide()


class _FlyoutRow:
    """A flyout row that is not a native tool: id, label, icon, checked."""

    def __init__(self, entry_id, label, icon, checked):
        self.id = entry_id
        self.label = label
        self.icon = icon
        self.action = None
        self._checked = bool(checked)

    def checked(self):
        return self._checked


class ToolboxBar(FloatingSurface):
    kind = "toolbox"
    icon_tint = True

    def __init__(self, parent):
        super().__init__(parent, horizontal=False)
        self.setStyleSheet(STYLE)
        self._qwindow = parent
        self._krita_window = bridge.window_for_qwindow(parent)
        self._entries = {}
        self._category_buttons = {}
        self._history_buttons = {}
        self._open_category = None
        self._flyout_owner = None
        self._labels = {}
        self._default_icons = {}
        self._default_sources = {}
        self._icon_overrides = bar_settings.load_overrides(self.kind)
        self._borrowed = {}
        self._borrowed_edit = {}
        self._moved_out = set()
        self._moved_out_icons = set()
        self.peer = None
        self.edit = bar_settings.EditMode(self, "toolbox")
        self._history_group = None
        self._history_layout = None
        # The tool this bar put on the canvas, and the one it replaced. Krita's
        # own checked state does not follow every tool (Perspective leaves its
        # group button checked), so the bar remembers what it triggered.
        self._active_id = None
        self._prior_tool = None
        self.flyout = ToolFlyout(self)
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(350)
        self._refresh_timer.timeout.connect(self._refresh)
        self._reload()

    # ------------------------------------------------------------- structure
    def _reload(self):
        self._entries = inventory.discover(self._krita_window)
        mirror = self._mirror_entries()
        if mirror:
            self._entries["mirror"] = mirror
        self.edit.reset()
        self._default_icons = {}
        self._default_sources = {}
        for button in list(self._category_buttons.values()):
            button.deleteLater()
        for button in list(self._history_buttons.values()):
            button.deleteLater()
        self._category_buttons = {}
        self._history_buttons = {}
        while self.body_layout.count():
            item = self.body_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._labels = {name: inventory.label_for(name) for name in self._entries}
        for name, tools in self._entries.items():
            if name in MOVED_TO_CONTROLS:
                continue
            label = self._labels[name]
            icon = inventory.category_icon(tools)
            button = QToolButton()
            button.setObjectName("csCategory")
            button.setFixedSize(QSize(ROW_WIDTH, ROW))
            button.setIconSize(QSize(ICON, ICON))
            # Icon only: the group name is the tooltip and the tool names are
            # in the opened list, not on the bar.
            button.setToolTip("%s tools (%d)" % (label, len(tools)))
            if icon is not None:
                button.setIcon(icon)
                self._default_icons[name] = icon
            else:
                self._default_icons[name] = QIcon()
            self._default_sources[name] = "toolbox:" + name
            button.setCheckable(True)
            button.setEnabled(bool(tools))
            button.installEventFilter(self)
            button.clicked.connect(lambda _c=False, key=name: self._open(key))
            self.body_layout.addWidget(button)
            self._category_buttons[name] = button
        # Undo and Redo are one item: they sit in one group widget and move
        # as one unit in edit mode.
        group = QWidget(self.body)
        group.setObjectName("csHistoryGroup")
        self._history_group = group
        self._history_layout = QBoxLayout(self._direction(), group)
        self._history_layout.setContentsMargins(0, 0, 0, 0)
        self._history_layout.setSpacing(2)
        for key, tip, action_id, names in (
                ("undo", "Undo", "edit_undo", ("edit-undo",)),
                ("redo", "Redo", "edit_redo", ("edit-redo",))):
            button = QToolButton()
            button.setObjectName("csHistory")
            button.setFixedSize(QSize(ROW_WIDTH, ROW))
            button.setIconSize(QSize(ICON, ICON))
            button.setAutoRaise(True)
            button.setToolTip(tip)
            button.setProperty("role", key)
            icon, source = icons.resolve(action_id=action_id, names=names)
            if icon is not None and not icon.isNull():
                button.setIcon(icon)
                self._default_icons[key] = icon
            else:
                button.setText(tip)
                self._default_icons[key] = QIcon()
            self._default_sources[key] = source
            button.setProperty("iconSource", source)
            button.clicked.connect(
                lambda _checked=False, action=action_id: bridge.trigger(action))
            self._history_layout.addWidget(button)
            self._history_buttons[key] = button
        self.body_layout.addWidget(group)
        for name, button in self._category_buttons.items():
            self.edit.register(name, button)
        self.edit.register("history", group)
        for button in self._history_buttons.values():
            self.edit.register_child(button, "history")
        self.edit.load_order()
        self._apply_icons()
        self._refresh_timer.start()
        self.adjustSize()

    def _direction(self):
        return (getattr(_DIRECTION, "LeftToRight") if self.horizontal
                else getattr(_DIRECTION, "TopToBottom"))

    def _button_for(self, key):
        entry = self._borrowed.get(key)
        if entry is not None:
            return entry["button"]
        if key in self._category_buttons:
            return self._category_buttons.get(key)
        if key in self._history_buttons:
            return self._history_buttons.get(key)
        return None

    def _local_key_for(self, origin_kind, origin_key):
        for local_key, entry in self._borrowed.items():
            if (entry["origin"].kind == origin_kind
                    and entry["origin_key"] == origin_key):
                return local_key
        return None

    def icon_keys_for_edit(self, key):
        if key == "history":
            return ["undo", "redo"]
        return [key]

    def icon_label(self, key):
        if key in self._borrowed:
            return self._borrowed[key]["label"]
        if key in self._labels:
            return self._labels.get(key, key)
        if key == "undo":
            return "Undo"
        if key == "redo":
            return "Redo"
        return key

    def _render_icon(self, key):
        bar_settings.render_icon(self, key, self._button_for(key))

    def _apply_icons(self):
        bar_settings.apply_icon_colors(self)

    def reload_appearance(self):
        super().reload_appearance()
        self._apply_icons()
        if self.flyout.isVisible():
            self.flyout.reload_appearance()

    def icon_targets(self):
        targets = []
        for name, button in self._category_buttons.items():
            if name in self._moved_out_icons:
                continue
            targets.append((name, self._labels.get(name, name), button))
        for key, label in (("undo", "Undo"), ("redo", "Redo")):
            if key in self._moved_out_icons:
                continue
            button = self._history_buttons.get(key)
            if button is not None:
                targets.append((key, label, button))
        for key, entry in self._borrowed.items():
            targets.append((key, entry["label"], entry["button"]))
        return targets

    def default_button_icon(self, key):
        icon = self._default_icons.get(key)
        return icon if icon is not None else QIcon()

    def bar_label(self):
        return "Toolbox"

    def icon_tokens(self, key):
        entry = self._borrowed.get(key)
        if entry is not None:
            return entry["origin"].icon_tokens(entry["origin_key"])
        tokens = list(_CATEGORY_TOKENS.get(key, ()))
        seeds = []
        if key in self._category_buttons:
            tokens.extend(icons.tokens_for(self._labels.get(key, key)))
            for tool in self._entries.get(key, []):
                if tool.id not in seeds:
                    seeds.append(tool.id)
        elif key in ("undo", "redo"):
            action_id = "edit_undo" if key == "undo" else "edit_redo"
            seeds.append(action_id)
            tokens.extend(icons.tokens_for(action_id))
            tokens.extend(icons.tokens_for(bridge.action_text(action_id, "")))
        return tokens, seeds

    def _mirror_entries(self):
        """Krita's own Horizontal and Vertical Mirror Tool actions."""
        entries = []
        main = self._qwindow or bridge.qwindow()
        for action_id in ("hmirror_action", "vmirror_action"):
            act = bridge.action(action_id)
            if act is None:
                continue
            icon = bridge.action_icon(action_id)
            if icon is None or icon.isNull():
                icon, _source = icons.resolve(
                    names=("krita_tool_hmirror" if action_id.startswith("h")
                           else "krita_tool_vmirror",
                           "mirror-horizontal" if action_id.startswith("h")
                           else "mirror-vertical", "transform-mirror"))
            button = None
            if main is not None:
                for widget in main.findChildren(QToolButton):
                    try:
                        owner = widget.defaultAction()
                    except Exception:
                        continue
                    if owner is not None and owner.objectName() == action_id:
                        button = widget
                        break
            entries.append(inventory.ToolEntry(
                action_id, bridge.action_text(action_id, action_id),
                icon, "mirror", act, button))
        return entries

    def _refresh(self):
        # Adopt whichever tool Krita reports: the user may switch from the
        # native toolbox, and the bar must not cancel a group it no longer owns.
        live = self._current_tool()
        if live is not None:
            self._active_id = live.id
        for name, button in self._category_buttons.items():
            tools = self._entries.get(name, [])
            checked = any(tool.checked() for tool in tools)
            button.setChecked(checked)
            label = self._labels.get(name, "")
            if checked and self._prior_tool:
                button.setToolTip("%s tools (%d) \u2014 click again to go back"
                                  % (label, len(tools)))
            else:
                button.setToolTip("%s tools (%d)" % (label, len(tools)))
        self.flyout.refresh()
        for key, action_id in (("undo", "edit_undo"), ("redo", "edit_redo")):
            button = self._history_buttons.get(key)
            if button is None:
                continue
            act = bridge.action(action_id)
            button.setEnabled(act is not None and act.isEnabled())

    # ------------------------------------------------------------- behaviour
    def _open(self, name):
        """Click: cancel the group's tool, or toggle the tool list.

        Krita has no "no tool" state to return to, so the group's own icon is
        the cancel: clicking it while one of its tools is live puts the tool
        that was active before back, and closes the list.
        """
        button = self._category_buttons.get(name)
        surface = button.window() if button is not None else self
        if not isinstance(surface, FloatingSurface):
            surface = self
        self.click_tool_group(
            name, button, edge=getattr(surface, "edge", self.edge),
            surface=surface, kind=self._surface_kind(surface))

    def _entry(self, tool_id):
        for tools in self._entries.values():
            for tool in tools:
                if tool.id == tool_id:
                    return tool
        return None

    def _current_tool(self):
        for tools in self._entries.values():
            for tool in tools:
                if tool.checked():
                    return tool
        return None

    def _fallback(self):
        """The brush, so a cancel always lands somewhere the user can paint."""
        for tools in self._entries.values():
            for tool in tools:
                if "freehand" in (tool.id + " " + tool.label).lower():
                    return tool
        return None

    def _cancel(self):
        """Go back to the previous tool, or to the brush when none was seen."""
        target = self._entry(self._prior_tool) if self._prior_tool else None
        self._prior_tool = None
        self._active_id = None
        self.flyout.hide()
        target = target or self._fallback()
        if target is not None and target.action is not None:
            try:
                target.action.trigger()
                self._active_id = target.id
            except Exception:
                pass
        self._refresh()

    def _surface_kind(self, surface):
        return getattr(surface, "kind", "toolbox") or "toolbox"

    def _present_tool_list(self, name, button, edge=None, surface=None,
                           kind=None, pinned=True):
        surface = surface or self
        kind = kind or self._surface_kind(surface)
        self._open_category = name
        self._flyout_owner = button
        self.flyout.set_appearance_kind(kind, host=surface)
        self.flyout.set_tools(self._entries.get(name, []))
        self.flyout.pin(pinned)
        self._place_flyout(button=button, edge=edge, surface=surface,
                           pinned=pinned)

    def _show_category(self, name):
        """Hover/click: show this category, replacing another one."""
        button = self._category_buttons.get(name)
        surface = button.window() if button is not None else self
        if not isinstance(surface, FloatingSurface):
            surface = self
        self._present_tool_list(
            name, button, edge=getattr(surface, "edge", self.edge),
            surface=surface, kind=self._surface_kind(surface))

    def hover_tool_list(self, name, button, edge=None, surface=None,
                        kind=None):
        """Hover on a tool button: open its list without toggling it away."""
        if not self._entries.get(name):
            return
        if self.flyout.isVisible() and self.flyout._pinned:
            return
        if (self.flyout.isVisible() and self._open_category == name
                and self._flyout_owner is button):
            return
        self._present_tool_list(name, button, edge=edge, surface=surface,
                                kind=kind, pinned=False)

    def show_tool_list(self, name, button, edge=None, surface=None,
                       kind=None):
        """Click a tool group: toggle its list beside the button."""
        if not self._entries.get(name):
            return
        if (self.flyout.isVisible() and self._open_category == name
                and self._flyout_owner is button):
            if not self.flyout._pinned:
                self.flyout.pin(True)
                return
            self.flyout.hide()
            return
        self._present_tool_list(name, button, edge=edge, surface=surface,
                                kind=kind, pinned=True)

    def click_tool_group(self, name, button, edge=None, surface=None,
                         kind=None):
        """Click a tool button: cancel the group's live tool, else list it.

        Same rule as the toolbox's own category click: a group whose tool is
        active is turned off and the prior tool returns; otherwise the list
        opens.
        """
        tools = self._entries.get(name, [])
        if not tools:
            return
        active = self._entry(self._active_id) if self._active_id else None
        if (active is not None and active in tools) or self._current_tool() in tools:
            self._cancel()
            return
        self.show_tool_list(name, button, edge=edge, surface=surface, kind=kind)

    # ------------------------------------------------------------------ lasso
    def show_lasso_list(self, button, edge=None, surface=None, kind=None,
                        pinned=True):
        """The Lasso button's list: Lasso Fill and Lasso Erase.

        Both rows switch on the plugin lasso tool: Lasso Fill fills with the
        foreground colour, Lasso Erase clears solidly. No brush preset is used.
        """
        controls = self.peer
        icon = (controls.default_button_icon("lasso")
                if controls is not None else QIcon())
        if icon is None:
            icon = QIcon()
        surface = surface or self
        kind = kind or self._surface_kind(surface)
        self._open_category = "lasso"
        self._flyout_owner = button
        self.flyout.set_appearance_kind(kind, host=surface)
        current = None
        if controls is not None:
            try:
                current = controls._lasso_state()
            except Exception:
                current = None
        rows = []
        for mode, label in (("fill", "Lasso Fill"), ("erase", "Lasso Erase")):
            rows.append(_FlyoutRow("lasso:" + mode, label, icon,
                                   current == mode))
        self.flyout.set_custom_rows(rows, self._lasso_picked)
        self.flyout.pin(pinned)
        self._place_flyout(button=button, edge=edge, surface=surface,
                           pinned=pinned)

    def _lasso_picked(self, mode_id):
        mode = mode_id.split(":", 1)[1] if ":" in mode_id else mode_id
        controls = self.peer
        if controls is None:
            log("lasso pick %s ignored: no controls bar" % mode)
            return
        controls._pick_lasso(mode)

    def click_lasso(self, button, edge=None, surface=None, kind=None):
        """Click the Lasso button: turn the live lasso off, else list it.

        Like the other tool buttons, the group's own icon is the cancel:
        when Lasso Fill or Lasso Erase is on, clicking the Lasso icon turns
        that mode off whatever it was. With no mode on the click toggles the
        Fill / Erase list.
        """
        controls = self.peer
        state = None
        if controls is not None:
            try:
                state = controls._lasso_state()
            except Exception:
                state = None
        if state is not None:
            try:
                controls._pick_lasso(state)
            except Exception:
                pass
            self.flyout.hide()
            return
        if (self.flyout.isVisible() and self._open_category == "lasso"
                and self._flyout_owner is button):
            if not self.flyout._pinned:
                self.flyout.pin(True)
                return
            self.flyout.hide()
            return
        self.show_lasso_list(button, edge=edge, surface=surface, kind=kind,
                             pinned=True)

    def _place_flyout(self, button=None, edge=None, surface=None, pinned=None):
        self.flyout._fit()
        surface = surface or self
        edge = edge or self.edge
        geo = surface.frameGeometry()
        if button is None:
            button = self._category_buttons.get(self._open_category)
        if button is not None:
            point = button.mapToGlobal(QPoint(0, 0))
        else:
            point = QPoint(geo.left(), geo.top())
        # The list opens on the side of the bar that faces the canvas and
        # lines up with the group it belongs to.
        if edge == "right":
            corner = QPoint(geo.left() - self.flyout.width() - 6, point.y())
        elif edge == "top":
            corner = QPoint(point.x(), geo.bottom() + 6)
        elif edge == "bottom":
            corner = QPoint(point.x(), geo.top() - self.flyout.height() - 6)
        else:
            corner = QPoint(geo.right() + 6, point.y())
        self.flyout.popup(corner, pinned=pinned)

    @staticmethod
    def _button_held():
        try:
            app = QApplication.instance()
            return bool(app is not None and (app.mouseButtons()
                                             & getattr(Qt, "MouseButton", Qt).LeftButton))
        except Exception:
            return False

    def eventFilter(self, obj, event):
        if self.edit.enabled:
            return super().eventFilter(obj, event)
        if event.type() == QEvent.Type.Enter:
            if self._button_held():
                # A drag can make Qt send Enter to a button under the
                # pointer. Keep hover lists closed while a button is down.
                return super().eventFilter(obj, event)
            name = None
            button = None
            for key, candidate in self._category_buttons.items():
                if candidate is obj:
                    name = key
                    button = candidate
                    break
            if name and self._entries.get(name):
                surface = button.window() if button is not None else self
                if not isinstance(surface, FloatingSurface):
                    surface = self
                self.hover_tool_list(
                    name, button,
                    edge=getattr(surface, "edge", self.edge),
                    surface=surface, kind=self._surface_kind(surface))
        elif event.type() == QEvent.Type.Leave:
            self.flyout.dismiss_if_away()
        return super().eventFilter(obj, event)

    def activate(self, entry):
        if entry.action is None or not entry.action.isEnabled():
            return
        current = self._current_tool()
        previous = current.id if current is not None else self._active_id
        if previous and previous != entry.id:
            self._prior_tool = previous
        try:
            entry.action.trigger()
        except Exception:
            return
        self._active_id = entry.id
        self._refresh()

    def default_position(self):
        area = self.screen_area()
        return QPoint(area.left() + 10, area.center().y() - 120)

    def set_orientation(self, horizontal):
        super().set_orientation(horizontal)
        bar_settings.sync_history_direction(self)

    def present(self):
        super().present()
        self.edge = self.edge or "left"
        self.set_orientation(self.edge in ("top", "bottom"))
        self.apply_edge()
