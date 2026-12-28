"""Per-bar settings: right-click menu, edit mode, icon switch and moves.

The bar has no settings button. A right-click on the bar opens one menu with
the bar colour controls, the icon colour controls, an edit mode toggle and an
icon switch. Edit mode moves buttons inside the bar by dragging them; the
toolbox Undo/Redo pair is one item and moves as one unit. A right-click on a
button in edit mode moves that button to the other bar. The icon switch lists
Krita's own icons, filtered to icons related to the chosen button.
"""

try:
    from PyQt6.QtCore import Qt, QSize, QPoint, QEvent, QTimer, QObject
    from PyQt6.QtGui import QIcon, QCursor
    from PyQt6.QtWidgets import (QDialog, QMenu, QListWidget, QListWidgetItem,
                                 QDialogButtonBox, QHBoxLayout, QVBoxLayout,
                                 QLabel, QToolButton, QBoxLayout)
except ImportError:  # Krita 5
    from PyQt5.QtCore import Qt, QSize, QPoint, QEvent, QTimer, QObject
    from PyQt5.QtGui import QIcon, QCursor
    from PyQt5.QtWidgets import (QDialog, QMenu, QListWidget, QListWidgetItem,
                                 QDialogButtonBox, QHBoxLayout, QVBoxLayout,
                                 QLabel, QToolButton, QBoxLayout)

from . import appearance, bridge, icons

_USER_ROLE = getattr(Qt, "ItemDataRole", Qt).UserRole
_LEFT = getattr(Qt, "MouseButton", Qt).LeftButton
_RIGHT = getattr(Qt, "MouseButton", Qt).RightButton
_ALIGN = getattr(Qt, "AlignmentFlag", Qt)
_VIEW = getattr(QListWidget, "ViewMode", QListWidget)
_MOVE = getattr(QListWidget, "Movement", QListWidget)
_RESIZE = getattr(QListWidget, "ResizeMode", QListWidget)
_DIRECTION = getattr(QBoxLayout, "Direction", QBoxLayout)


# ------------------------------------------------------------ icon overrides
def load_overrides(kind):
    raw = bridge.read_setting("%s.buttonicons" % kind, "")
    mapping = {}
    for part in (raw or "").split(";"):
        if "=" not in part:
            continue
        key, icon_key = part.split("=", 1)
        if key and icon_key:
            mapping[key] = icon_key
    return mapping


def save_overrides(kind, mapping):
    text = ";".join("%s=%s" % (key, mapping[key]) for key in sorted(mapping))
    bridge.write_setting("%s.buttonicons" % kind, text)


def icon_available(bar, key):
    """False for the inactive half of the brush/eraser button."""
    entry = getattr(bar, "_borrowed", {}).get(key)
    if entry is not None:
        return icon_available(entry["origin"], entry["origin_key"])
    check = getattr(bar, "icon_key_available", None)
    if check is None:
        return True
    try:
        return bool(check(key))
    except Exception:
        return True


def _host_for(bar, key, button):
    """Find the bar that currently owns a button, and its local key there."""
    try:
        window = button.window()
    except Exception:
        window = None
    if window is not None and window is not bar:
        lookup = getattr(window, "_local_key_for", None)
        if lookup is not None:
            local = lookup(bar.kind, key)
            if local is not None:
                return window, local
    return bar, key


def render_icon(bar, key, button):
    """Paint one button with its override or default icon and the tint."""
    if button is None:
        return
    host, render_key = _host_for(bar, key, button)
    if not icon_available(host, render_key):
        return
    override = host._icon_overrides.get(render_key)
    base = None
    source = None
    if override:
        base = icons.resolve_key(override)
        if base is not None and not base.isNull():
            source = override
        else:
            base = None
    if base is None:
        base = host._default_icons.get(render_key)
        source = host._default_sources.get(render_key, "none")
    if base is None:
        base = bar._default_icons.get(key)
        source = bar._default_sources.get(key, "none")
    if base is None or base.isNull():
        return
    color = appearance.read_icon_color(host.kind)
    if button.text():
        appearance.apply_button_text_color(button, color)
    button.setIcon(appearance.tint_icon(base, color) if color is not None
                   else base)
    button.setProperty("iconSource", source)


def apply_icon_colors(bar):
    for key, _label, button in bar.icon_targets():
        render_icon(bar, key, button)


def set_override(bar, key, icon_key):
    if icon_key:
        bar._icon_overrides[key] = icon_key
    else:
        bar._icon_overrides.pop(key, None)
    save_overrides(bar.kind, bar._icon_overrides)
    for item_key, _label, button in bar.icon_targets():
        if item_key == key:
            render_icon(bar, key, button)
            break


def default_icon_action(bar, key, owner):
    """Reset one button to its default icon (dialog action)."""
    set_override(bar, key, None)


# ----------------------------------------------------------------- edit mode
class EditMode(QObject):
    """Drag buttons inside a bar to a new order; order survives a restart."""

    def __init__(self, bar, setting_key):
        super().__init__(bar)
        self.bar = bar
        self.setting_key = setting_key
        self.enabled = False
        self.order = []
        self.items = {}
        self.extra = {}      # child widget -> order key (undo/redo in group)
        self._drag = None

    def reset(self):
        self.items = {}
        self.extra = {}
        self.order = []
        self._drag = None

    def register(self, key, widget, children=()):
        self.items[key] = widget
        if key not in self.order:
            self.order.append(key)
        for widget_owner in (widget,) + tuple(children):
            if widget_owner is None:
                continue
            widget_owner.installEventFilter(self)
            if widget_owner is not widget:
                self.extra[widget_owner] = key

    def register_child(self, widget, key):
        if widget is None:
            return
        self.extra[widget] = key
        widget.installEventFilter(self)

    def children_for(self, key):
        return [widget for widget, owner in self.extra.items()
                if owner == key and widget is not None]

    def unregister(self, key):
        """Take one item out of this bar (used when moving it away)."""
        widget = self.items.pop(key, None)
        children = []
        for child, owner in list(self.extra.items()):
            if owner != key:
                continue
            self.extra.pop(child, None)
            children.append(child)
        if widget is not None:
            try:
                widget.removeEventFilter(self)
            except Exception:
                pass
        for child in children:
            try:
                child.removeEventFilter(self)
            except Exception:
                pass
        if key in self.order:
            self.order.remove(key)
        self._drag = None
        return widget, children

    # ------------------------------------------------------------ persistence
    def load_order(self):
        raw = bridge.read_setting("%s.order" % self.setting_key, "")
        saved = [part.strip() for part in (raw or "").split(",")
                 if part.strip()]
        known = [key for key in saved if key in self.items]
        for key in self.order:
            if key in self.items and key not in known:
                known.append(key)
        self.order = known
        self._apply()

    def _save(self):
        bridge.write_setting("%s.order" % self.setting_key,
                             ",".join(self.order))

    def _apply(self):
        layout = self.bar.body_layout
        widgets = [self.items[key] for key in self.order
                   if key in self.items]
        for widget in widgets:
            layout.removeWidget(widget)
        for widget in widgets:
            setter = getattr(widget, "set_horizontal", None)
            if setter is not None:
                try:
                    setter(bool(getattr(self.bar, "horizontal", False)))
                except Exception:
                    pass
            layout.addWidget(widget)
        sync_history_direction(self.bar)
        after = getattr(self.bar, "_after_layout", None)
        if after is not None:
            try:
                after()
            except Exception:
                pass
        layout.invalidate()
        layout.activate()
        self.bar.adjustSize()
        self.bar.updateGeometry()
        try:
            if self.bar.isVisible():
                if getattr(self.bar, "edge", ""):
                    self.bar.apply_edge()
                else:
                    self.bar.keep_clear()
        except Exception:
            pass

    # -------------------------------------------------------------- behaviour
    def set_enabled(self, on):
        self.enabled = bool(on)
        if not self.enabled:
            self._drag = None
            flyout = getattr(self.bar, "flyout", None)
            if flyout is not None and flyout.isVisible():
                flyout.hide()
        for widget in self._widgets():
            try:
                widget.setProperty("csEdit", "true" if self.enabled else "false")
                style = widget.style()
                style.unpolish(widget)
                style.polish(widget)
                if self.enabled:
                    widget.setCursor(_drag_cursor())
                else:
                    from .surface import arrow_cursor
                    widget.setCursor(arrow_cursor())
                widget.update()
            except Exception:
                continue
        try:
            if self.bar.isVisible():
                if getattr(self.bar, "edge", ""):
                    self.bar.apply_edge()
                else:
                    self.bar.keep_clear()
        except Exception:
            pass

    def _widgets(self):
        widgets = list(self.items.values()) + list(self.extra.keys())
        return [widget for widget in widgets if widget is not None]

    def _key_for(self, obj):
        if obj in self.extra:
            return self.extra[obj]
        for key, widget in self.items.items():
            if widget is obj:
                return key
        return None

    def eventFilter(self, obj, event):
        if not self.enabled:
            return False
        key = self._key_for(obj)
        if key is None:
            return False
        kind = event.type()
        if kind == QEvent.Type.MouseButtonPress:
            button = getattr(event, "button", lambda: None)()
            if button == _LEFT:
                self._drag = {"key": key}
                return True
            if button == _RIGHT:
                point = (event.globalPosition().toPoint()
                         if hasattr(event, "globalPosition") else event.globalPos())
                _show_move_menu(self.bar, key, point)
                return True
        elif kind == QEvent.Type.MouseMove:
            if self._drag is not None:
                self._move(self._drag["key"], event)
                return True
        elif kind == QEvent.Type.MouseButtonRelease:
            if self._drag is not None:
                self._drag = None
                self._apply()
                self._save()
                return True
        elif kind in (QEvent.Type.MouseButtonDblClick,):
            return True
        return False

    def _move(self, key, event):
        body = self.bar.body
        point = (event.globalPosition().toPoint()
                 if hasattr(event, "globalPosition") else event.globalPos())
        local = body.mapFromGlobal(point)
        horizontal = self.bar.horizontal
        cursor = local.x() if horizontal else local.y()
        others = [item for item in self.order if item != key]
        target = len(others)
        for index, other in enumerate(others):
            widget = self.items.get(other)
            if widget is None:
                continue
            centre = widget.mapTo(body, widget.rect().center())
            value = centre.x() if horizontal else centre.y()
            if cursor < value:
                target = index
                break
        new_order = others[:target] + [key] + others[target:]
        if new_order != self.order:
            self.order = new_order
            self._apply()


def _drag_cursor():
    shape = getattr(Qt, "CursorShape", Qt)
    return QCursor(getattr(shape, "SizeAllCursor"))


def sync_history_direction(bar):
    """Keep the move-as-one Undo/Redo group in line with its current bar."""
    direction = (getattr(_DIRECTION, "LeftToRight") if bar.horizontal
                 else getattr(_DIRECTION, "TopToBottom"))
    edit = getattr(bar, "edit", None)
    widgets = list(edit.items.values()) if edit is not None else []
    for widget in widgets:
        try:
            if widget.objectName() != "csHistoryGroup":
                continue
            layout = widget.layout()
            if layout is not None:
                layout.setDirection(direction)
                layout.invalidate()
                layout.activate()
        except Exception:
            continue


# ---------------------------------------------------------- moves between bars
def load_moves():
    raw = bridge.read_setting("moves", "")
    moves = {}
    for part in (raw or "").split(";"):
        if ">" not in part or ":" not in part:
            continue
        source, dest = part.split(">", 1)
        kind, key = source.split(":", 1)
        if kind and key and dest:
            moves[(kind, key)] = dest
    return moves


def save_moves(moves):
    text = ";".join("%s:%s>%s" % (kind, key, moves[(kind, key)])
                    for (kind, key) in sorted(moves))
    bridge.write_setting("moves", text)


def save_move(origin_kind, edit_key, dest_kind):
    moves = load_moves()
    moves[(origin_kind, edit_key)] = dest_kind
    save_moves(moves)


def forget_move(origin_kind, edit_key):
    moves = load_moves()
    if moves.pop((origin_kind, edit_key), None) is not None:
        save_moves(moves)


def other_bar(bar):
    peer = getattr(bar, "peer", None)
    if peer is not None:
        return peer
    if getattr(bar, "kind", "") == "toolbox":
        return getattr(bar, "controls", None)
    return getattr(bar, "toolbox", None)


def _finalize(origin, dest):
    for bar in (origin, dest):
        try:
            bar.edit._apply()
        except Exception:
            pass
        sync_history_direction(bar)
        try:
            bar.edit.set_enabled(bar.edit.enabled)
        except Exception:
            pass
        apply_icons = getattr(bar, "_apply_icons", None)
        if apply_icons is not None:
            try:
                apply_icons()
            except Exception:
                pass
        try:
            bar.edit._save()
        except Exception:
            pass
        try:
            if bar.isVisible():
                if bar.edge:
                    bar.apply_edge()
                else:
                    bar.keep_clear()
        except Exception:
            pass


def _move_own_to_borrowed(origin, edit_key, dest, persist=True):
    if edit_key not in origin.edit.items:
        return False
    origin_icons = origin.icon_keys_for_edit(edit_key)
    widget, children = origin.edit.unregister(edit_key)
    if widget is None:
        return False
    origin._moved_out.add(edit_key)
    origin._moved_out_icons.update(origin_icons)
    try:
        origin.body_layout.removeWidget(widget)
    except Exception:
        pass
    local_edit_key = "from:%s:%s" % (origin.kind, edit_key)
    dest.edit.register(local_edit_key, widget, children)
    local_icons = {}
    for origin_key in origin_icons:
        local_icon_key = "fromicon:%s:%s" % (origin.kind, origin_key)
        local_icons[origin_key] = local_icon_key
        dest._borrowed[local_icon_key] = {
            "label": origin.icon_label(origin_key),
            "button": origin._button_for(origin_key),
            "origin": origin,
            "origin_key": origin_key,
            "edit_key": local_edit_key,
        }
        dest._default_icons[local_icon_key] = origin._default_icons.get(
            origin_key, QIcon())
        dest._default_sources[local_icon_key] = origin._default_sources.get(
            origin_key, "none")
        if origin_key in origin._icon_overrides:
            dest._icon_overrides[local_icon_key] = origin._icon_overrides.pop(
                origin_key)
    dest._borrowed_edit[local_edit_key] = {
        "origin": origin,
        "origin_edit_key": edit_key,
        "origin_icon_keys": list(origin_icons),
        "local_icon_keys": local_icons,
    }
    save_overrides(origin.kind, origin._icon_overrides)
    save_overrides(dest.kind, dest._icon_overrides)
    widget.setParent(dest.body)
    widget.setVisible(True)
    if persist:
        save_move(origin.kind, edit_key, dest.kind)
        _finalize(origin, dest)
    return True


def _return_borrowed(bar, local_edit_key, persist=True):
    meta = bar._borrowed_edit.pop(local_edit_key, None)
    if meta is None:
        return False
    origin = meta["origin"]
    origin_edit_key = meta["origin_edit_key"]
    origin_icons = meta["origin_icon_keys"]
    widget = bar.edit.items.get(local_edit_key)
    children = bar.edit.children_for(local_edit_key)
    bar.edit.unregister(local_edit_key)
    if widget is None:
        return False
    for origin_key in origin_icons:
        local_icon_key = meta["local_icon_keys"].get(origin_key)
        if local_icon_key is None:
            continue
        bar._borrowed.pop(local_icon_key, None)
        bar._default_icons.pop(local_icon_key, None)
        bar._default_sources.pop(local_icon_key, None)
        if local_icon_key in bar._icon_overrides:
            origin._icon_overrides[origin_key] = bar._icon_overrides.pop(
                local_icon_key)
    origin._moved_out.discard(origin_edit_key)
    origin._moved_out_icons.difference_update(origin_icons)
    try:
        bar.body_layout.removeWidget(widget)
    except Exception:
        pass
    origin.edit.register(origin_edit_key, widget, children)
    save_overrides(bar.kind, bar._icon_overrides)
    save_overrides(origin.kind, origin._icon_overrides)
    widget.setParent(origin.body)
    widget.setVisible(True)
    if persist:
        forget_move(origin.kind, origin_edit_key)
        _finalize(bar, origin)
    return True


def move_to_peer(bar, key):
    """Send a button from this bar to the other bar (or back to its home)."""
    peer = other_bar(bar)
    if peer is None:
        return
    move_to_bar(bar, key, peer)


def move_to_bar(bar, key, dest):
    """Send a button from this bar to any other bar (or back to its home)."""
    if dest is None or dest is bar:
        return
    if key in getattr(bar, "_borrowed_edit", {}):
        meta = bar._borrowed_edit.get(key)
        if meta is None:
            return
        origin = meta["origin"]
        origin_key = meta["origin_edit_key"]
        if dest is origin:
            _return_borrowed(bar, key)
            return
        _return_borrowed(bar, key, persist=False)
        _move_own_to_borrowed(origin, origin_key, dest)
        _finalize(bar, origin)
        return
    _move_own_to_borrowed(bar, key, dest)


# ------------------------------------------------------------- custom bars
def load_custom_bars():
    raw = bridge.read_setting("bars.custom", "")
    ids = []
    for part in (raw or "").split(","):
        part = part.strip()
        if part and part not in ids:
            ids.append(part)
    return ids


def save_custom_bars(ids):
    bridge.write_setting("bars.custom", ",".join(ids))


def next_custom_bar_id():
    used = set(load_custom_bars())
    number = 1
    while "c%d" % number in used:
        number += 1
    return "c%d" % number


def add_custom_bar(bar):
    """Create a new empty bar and show it clear of every other bar."""
    from .custom_bar import CustomBar
    bar_id = next_custom_bar_id()
    ids = load_custom_bars()
    ids.append(bar_id)
    save_custom_bars(ids)
    parent = bar.parentWidget() or bridge.qwindow()
    new_bar = CustomBar(parent, bar_id)
    bars = getattr(bar, "_bars", None)
    if bars is None:
        bars = [bar]
    bars.append(new_bar)
    for item in bars:
        item._bars = bars
    new_bar.present()
    return new_bar


def _clear_custom_bar_settings(kind):
    for suffix in ("geometry", "horizontal", "order", "buttonicons",
                   "color", "pre", "iconcolor", "glass", "glasscolor"):
        bridge.write_setting("%s.%s" % (kind, suffix), "")
    try:
        appearance.forget_kind(kind)
    except Exception:
        pass


def delete_custom_bar(bar):
    """Delete a custom bar and move its buttons to the bar before it."""
    kind = getattr(bar, "kind", "")
    if not kind.startswith("custom_bar_"):
        return False
    bars = _bars_of(bar)
    if bar not in bars or len(bars) <= 1:
        return False
    index = bars.index(bar)
    dest = bars[index - 1] if index > 0 else bars[index + 1]
    edit = getattr(bar, "edit", None)
    if edit is not None:
        try:
            edit.set_enabled(False)
        except Exception:
            pass
        for key in list(edit.items.keys()):
            move_to_bar(bar, key, dest)
    bars.remove(bar)
    for item in bars:
        item._bars = bars
    save_custom_bars([item.bar_id for item in bars
                      if getattr(item, "kind", "").startswith("custom_bar_")
                      and getattr(item, "bar_id", None)])
    _clear_custom_bar_settings(kind)
    try:
        bar.hide()
        bar.setParent(None)
        bar.deleteLater()
    except Exception:
        pass
    try:
        if dest.isVisible():
            dest.keep_clear()
    except Exception:
        pass
    return True


def _bars_of(bar):
    bars = getattr(bar, "_bars", None)
    if bars:
        return [item for item in bars if item is not None]
    peer = other_bar(bar)
    return [bar, peer] if peer is not None else [bar]


def _bar_menu_label(bar):
    kind = getattr(bar, "kind", "")
    if kind == "controls":
        return "main bar"
    if kind == "toolbox":
        return "toolbox bar"
    if kind == "side_bar":
        return "slider bar"
    label = getattr(bar, "bar_label", None)
    if label is not None:
        try:
            text = label()
        except Exception:
            text = ""
        if text:
            return text.lower() if text.lower().startswith("bar ") else text
    return "other bar"


def _show_move_menu(bar, key, point):
    targets = [item for item in _bars_of(bar) if item is not bar]
    if not targets:
        return
    menu = QMenu(bar)
    actions = {}
    for dest in targets:
        actions[menu.addAction("Move to %s" % _bar_menu_label(dest))] = dest
    chosen = menu.exec(point)
    dest = actions.get(chosen)
    if dest is not None:
        QTimer.singleShot(0, lambda: move_to_bar(bar, key, dest))


def apply_moves(toolbox, controls=None, bars=None):
    """Re-apply saved cross-bar moves once all bars are built."""
    moves = load_moves()
    if not moves:
        return
    all_bars = list(bars) if bars is not None else [
        item for item in (toolbox, controls) if item is not None]
    if not all_bars:
        return
    by_kind = {}
    for item in all_bars:
        by_kind[getattr(item, "kind", "")] = item
    moved = False
    for (origin_kind, edit_key), dest_kind in list(moves.items()):
        origin = by_kind.get(origin_kind)
        dest = by_kind.get(dest_kind)
        if origin is None or dest is None or origin is dest:
            continue
        if edit_key not in origin.edit.items:
            continue
        if _move_own_to_borrowed(origin, edit_key, dest, persist=False):
            moved = True
    if not moved:
        return
    for bar in all_bars:
        bar.edit.load_order()
        bar.edit._apply()
        sync_history_direction(bar)
        bar.edit.set_enabled(bar.edit.enabled)
        apply_icons = getattr(bar, "_apply_icons", None)
        if apply_icons is not None:
            try:
                apply_icons()
            except Exception:
                pass


# ------------------------------------------------------------- settings menu
def build_settings_menu(bar):
    menu = QMenu(bar)
    appearance.add_color_actions(menu, bar, bar.kind, bar.reload_appearance)
    if getattr(bar, "icon_tint", False):
        menu.addSeparator()
        appearance.add_icon_color_actions(menu, bar, bar.kind,
                                          bar.reload_appearance)
    edit = getattr(bar, "edit", None)
    if edit is not None:
        menu.addSeparator()
        action = menu.addAction("Edit mode (drag buttons)")
        action.setCheckable(True)
        action.setChecked(edit.enabled)
        action.toggled.connect(edit.set_enabled)
        switch = menu.addAction("Switch button icons…")
        switch.triggered.connect(
            lambda _checked=False: QTimer.singleShot(
                0, lambda: open_icon_dialog(bar)))
        menu.addSeparator()
        add_bar = menu.addAction("Add bar")
        add_bar.triggered.connect(
            lambda _checked=False: QTimer.singleShot(
                0, lambda: add_custom_bar(bar)))
        if getattr(bar, "kind", "").startswith("custom_bar_"):
            delete_bar = menu.addAction("Delete bar")
            delete_bar.triggered.connect(
                lambda _checked=False: QTimer.singleShot(
                    0, lambda: delete_custom_bar(bar)))
    return menu


def open_icon_dialog(bar):
    dialog = IconSwitchDialog(bar)
    dialog.exec()


class IconSwitchDialog(QDialog):
    """Pick one button of the bar, then a related Krita icon for it."""

    def __init__(self, bar):
        super().__init__(bar)
        self.bar = bar
        self.setWindowTitle("Switch button icons — %s" % bar.bar_label())
        self.resize(620, 440)
        outer = QVBoxLayout(self)
        body = QHBoxLayout()
        outer.addLayout(body)
        left = QVBoxLayout()
        left.addWidget(QLabel("Button"))
        self.buttons = QListWidget()
        self.buttons.setIconSize(QSize(22, 22))
        self.buttons.setFixedWidth(190)
        left.addWidget(self.buttons)
        body.addLayout(left)
        right = QVBoxLayout()
        right.addWidget(QLabel("Krita icons related to the selected button"))
        self.choices = QListWidget()
        self.choices.setViewMode(_VIEW.IconMode)
        self.choices.setMovement(_MOVE.Static)
        self.choices.setResizeMode(_RESIZE.Adjust)
        self.choices.setIconSize(QSize(30, 30))
        self.choices.setGridSize(QSize(78, 70))
        self.choices.setWordWrap(True)
        right.addWidget(self.choices)
        body.addLayout(right)
        box = QDialogButtonBox(
            getattr(QDialogButtonBox, "StandardButton", QDialogButtonBox).Close)
        box.rejected.connect(self.reject)
        box.accepted.connect(self.accept)
        outer.addWidget(box)
        self._targets = []
        for key, label, button in bar.icon_targets():
            item = QListWidgetItem(button.icon() if button is not None
                                   else QIcon(), label)
            item.setData(_USER_ROLE, key)
            self.buttons.addItem(item)
            self._targets.append(key)
        self.buttons.currentItemChanged.connect(self._picked)
        self.choices.itemClicked.connect(self._chosen)
        if self.buttons.count():
            self.buttons.setCurrentRow(0)

    def _current_key(self):
        item = self.buttons.currentItem()
        return item.data(_USER_ROLE) if item is not None else None

    def _picked(self, *_args):
        key = self._current_key()
        self.choices.clear()
        if key is None:
            return
        tokens, seeds = self.bar.icon_tokens(key)
        default_item = QListWidgetItem(
            self.bar.default_button_icon(key), "Default")
        default_item.setToolTip("Restore the default icon for this button")
        default_item.setData(_USER_ROLE, "")
        self.choices.addItem(default_item)
        for icon_key, label, icon in icons.related_icons(tokens, seeds):
            short = label if len(label) <= 15 else label[:14] + "…"
            item = QListWidgetItem(icon, short)
            item.setToolTip("%s\n%s" % (label, icon_key))
            item.setData(_USER_ROLE, icon_key)
            self.choices.addItem(item)

    def _chosen(self, item):
        key = self._current_key()
        if key is None:
            return
        set_override(self.bar, key, item.data(_USER_ROLE))
        for index, target in enumerate(self._targets):
            if target != key:
                continue
            entry = self.buttons.item(index)
            for item_key, _label, button in self.bar.icon_targets():
                if item_key == key and button is not None:
                    entry.setIcon(button.icon())
                    break
            break
