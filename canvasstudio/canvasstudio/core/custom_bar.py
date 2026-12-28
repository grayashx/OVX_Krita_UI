"""A blank bar that holds buttons moved in from any other bar."""

try:
    from PyQt6.QtCore import Qt, QSize, QPoint
    from PyQt6.QtGui import QIcon
except ImportError:  # Krita 5
    from PyQt5.QtCore import Qt, QSize, QPoint
    from PyQt5.QtGui import QIcon

from . import bar_settings
from .surface import FloatingSurface
from ..style import STYLE


class CustomBar(FloatingSurface):
    """An empty floating bar; edit-mode moves fill it."""

    horizontal = True
    icon_tint = True

    def __init__(self, parent, bar_id):
        super().__init__(parent, horizontal=True)
        self.kind = "custom_bar_%s" % bar_id
        self.bar_id = bar_id
        self.setStyleSheet(STYLE)
        self.peer = None
        self._bars = []
        self._icon_overrides = bar_settings.load_overrides(self.kind)
        self._default_icons = {}
        self._default_sources = {}
        self._borrowed = {}
        self._borrowed_edit = {}
        self._moved_out = set()
        self._moved_out_icons = set()
        self.edit = bar_settings.EditMode(self, self.kind)
        self.adjustSize()

    # Keep an empty bar visible and easy to grab.
    def sizeHint(self):
        if not self.edit.items:
            return QSize(96, 32)
        return super().sizeHint()

    def minimumSizeHint(self):
        if not self.edit.items:
            return QSize(96, 32)
        return super().minimumSizeHint()

    # ------------------------------------------------------------- bar identity
    def bar_label(self):
        digits = "".join(word for word in self.bar_id if word.isdigit())
        return "Bar %s" % (digits or self.bar_id)

    def default_position(self):
        area = self.screen_area()
        digits = "".join(word for word in self.bar_id if word.isdigit())
        index = max(0, int(digits) - 1) if digits else 0
        step = (index % 4) * 28
        return QPoint(area.left() + 120 + step, area.top() + 90 + step)

    # -------------------------------------------------------- bar settings hooks
    def _local_key_for(self, origin_kind, origin_key):
        for local_key, entry in self._borrowed.items():
            if (entry["origin"].kind == origin_kind
                    and entry["origin_key"] == origin_key):
                return local_key
        return None

    def icon_keys_for_edit(self, key):
        return [key]

    def icon_label(self, key):
        if key in self._borrowed:
            return self._borrowed[key]["label"]
        return key

    def _button_for(self, key):
        entry = self._borrowed.get(key)
        return entry["button"] if entry is not None else None

    def icon_targets(self):
        targets = []
        for key, entry in self._borrowed.items():
            if key in self._moved_out_icons:
                continue
            targets.append((key, entry["label"], entry["button"]))
        return targets

    def default_button_icon(self, key):
        icon = self._default_icons.get(key)
        return icon if icon is not None else QIcon()

    def icon_tokens(self, key):
        entry = self._borrowed.get(key)
        if entry is not None:
            return entry["origin"].icon_tokens(entry["origin_key"])
        return [], []

    def _render_icon(self, key):
        bar_settings.render_icon(self, key, self._button_for(key))

    def _apply_icons(self):
        bar_settings.apply_icon_colors(self)

    def reload_appearance(self):
        super().reload_appearance()
        self._apply_icons()
