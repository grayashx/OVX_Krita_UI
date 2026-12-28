"""Brush window and Brush Customization panel.

Brush rows come from Krita's real preset library; picking a row changes the
active preset, "+" stores it in the persistent Custom list, ">" opens the
customization panel for that preset. Thickness and Opacity are fixed footer
sliders outside the scrolling list.
"""

try:
    from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                                 QToolButton, QLineEdit, QListWidget,
                                 QListWidgetItem, QScrollArea, QSlider,
                                 QSizePolicy, QGridLayout)
    from PyQt6.QtCore import Qt, QSize, QRect
    from PyQt6.QtGui import QPainter, QColor, QPixmap, QImage
except ImportError:  # Krita 5
    from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                                 QToolButton, QLineEdit, QListWidget,
                                 QListWidgetItem, QScrollArea, QSlider,
                                 QSizePolicy, QGridLayout)
    from PyQt5.QtCore import Qt, QSize, QRect
    from PyQt5.QtGui import QPainter, QColor, QPixmap, QImage

from . import icons, kapi
from .floating import FloatingPanel

CATEGORIES = ["All", "Simple", "Sketch", "Comic", "Ink", "Vector", "Airbrush",
              "Watercolor Flat", "Watercolor Texture", "Paint", "Special Pen"]

# ibisPaint's Special Pen group has no one-to-one Krita tool. Each entry names
# the real Krita counterpart it drives, and says "approximation" when it is
# not the same operation.
SPECIAL_PENS = [
    ("Lasso Fill", "KisToolEncloseAndFill",
     "Krita's Enclose and Fill tool (closest equivalent)"),
    ("Liquify Pen", None,
     "No public liquify-pen tool; use Krita's Transform tool in Liquify mode"),
    ("Lasso Eraser", None,
     "Approximation: select with the Lasso tool, then clear the selection"),
    ("Copy Pen (Relative)", None, "Krita has no copy pen"),
    ("Copy Pen (Fixed)", None, "Krita has no copy pen"),
    ("Copy Pen (Move)", None, "Krita has no copy pen"),
    ("Parallel Gradation Pen", "KritaFill/KisToolGradient",
     "Krita's Gradient tool (approximation)"),
    ("Concentric Gradation Pen", "KritaFill/KisToolGradient",
     "Krita's Gradient tool (approximation)"),
]

NONE_PRESET_NAME = "__none__"


def categorize(name, tags=""):
    """Map a Krita preset to an ibis category using its name and tags."""
    text = ("%s %s" % (name, tags)).lower()
    table = (
        ("Airbrush", ("airbrush", "spray", "soft air")),
        ("Watercolor Texture", ("watercolor texture", "watercolor_texture",
                                "wet texture", "grunge watercolor")),
        ("Watercolor Flat", ("watercolor", "water colour", "wash", "wet")),
        ("Ink", ("ink", "inkpen", "calligraphy", "bristle ink")),
        ("Comic", ("comic", "felt tip", "marker", "manga", "screentone")),
        ("Vector", ("vector", "magnet", "smooth line")),
        ("Sketch", ("pencil", "sketch", "charcoal", "chalk", "crayon")),
        ("Paint", ("paint", "oil", "impasto", "bristle", "brush")),
        ("Simple", ("pen", "basic", "round", "pixel")),
    )
    for category, needles in table:
        for needle in needles:
            if needle in text:
                return category
    return "Simple"


class _Preview(QWidget):
    """Selected brush preview on a light checkered plate."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(70)
        self._image = None
        self._name = ""

    def set_preset(self, image, name):
        self._image = image
        self._name = name
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = self.rect().adjusted(0, 0, -1, -1)
        painter.setBrush(QColor("#f4f4f4"))
        painter.setPen(QColor("#d7dadd"))
        painter.drawRoundedRect(rect, 7, 7)
        painter.fillRect(rect.adjusted(1, 1, -1, -1), QColor("#f4f4f4"))
        if self._image is not None:
            target = rect.adjusted(8, 6, -8, -18)
            image = self._image
            scaled = image.scaled(target.size(),
                                  getattr(Qt, "AspectRatioMode", Qt).KeepAspectRatio,
                                  getattr(Qt, "TransformationMode", Qt).SmoothTransformation)
            painter.drawImage(target.x() + (target.width() - scaled.width()) // 2,
                              target.y() + (target.height() - scaled.height()) // 2,
                              scaled)
        painter.setPen(QColor("#17191b"))
        painter.drawText(rect.adjusted(9, 0, -9, -4),
                         int(getattr(Qt, "AlignmentFlag", Qt).AlignBottom |
                             getattr(Qt, "AlignmentFlag", Qt).AlignLeft),
                         self._name)


class _RangeRow(QWidget):
    def __init__(self, label, minimum, maximum, suffix="", fixed_width=46,
                 label_width=58):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(7)
        key = QLabel(label)
        key.setObjectName("ibisMuted")
        key.setFixedWidth(label_width)
        self.slider = QSlider(getattr(Qt, "Orientation", Qt).Horizontal)
        self.slider.setRange(minimum, maximum)
        self.slider.setFixedHeight(18)
        self.value = QLabel("")
        self.value.setObjectName("ibisValue")
        self.value.setStyleSheet("color:#eef2f7;font-family:monospace;")
        self.value.setFixedWidth(fixed_width)
        self.value.setAlignment(getattr(Qt, "AlignmentFlag", Qt).AlignRight)
        self._suffix = suffix
        row.addWidget(key)
        row.addWidget(self.slider, 1)
        row.addWidget(self.value)

    def set_value(self, value, blocked=True):
        if blocked:
            self.slider.blockSignals(True)
        self.slider.setValue(int(round(value)))
        if blocked:
            self.slider.blockSignals(False)
        self.show_value(value)

    def show_value(self, value):
        if self._suffix == "%":
            self.value.setText("%d%%" % int(round(value)))
        elif self._suffix == "px":
            self.value.setText("%.1f px" % float(value))
        elif self._suffix == "deg":
            self.value.setText("%d\u00b0" % int(round(value)))
        else:
            self.value.setText("%d" % int(round(value)))


class BrushPanel(FloatingPanel):
    panel_id = "brush"
    default_size = (505, 560)
    panel_icon = "brush"
    anchor_spec = ("left", "top")
    anchor_offset = (0, 8)

    def __init__(self, host, customization_factory):
        super().__init__("Brush")
        self._host = host
        self._customization_factory = customization_factory
        self._tab = "Basic"
        self._category = "All"
        self._search = ""
        self._rows = []
        self._dirty = True

        count = QLabel("0")
        count.setObjectName("ibisBadge")
        self.count_label = count
        self.header_extra.addWidget(count)

        self.preview = _Preview()
        self.body_layout.addWidget(self.preview)

        tabs_row = QHBoxLayout()
        tabs_row.setSpacing(6)
        self.basic_btn = self._tab_button("Basic")
        self.custom_btn = self._tab_button("Custom")
        tabs_row.addWidget(self.basic_btn)
        tabs_row.addWidget(self.custom_btn)
        tabs_row.addStretch(1)
        self.search_btn = QToolButton()
        self.search_btn.setObjectName("ibisRound")
        self.search_btn.setIcon(icons.icon("search", 18))
        self.search_btn.setFixedSize(QSize(32, 32))
        self.search_btn.setCheckable(True)
        self.search_btn.setToolTip("Search brushes")
        self.search_btn.toggled.connect(self._toggle_search)
        tabs_row.addWidget(self.search_btn)
        self.body_layout.addLayout(tabs_row)

        self.search_field = QLineEdit()
        self.search_field.setObjectName("ibisField")
        self.search_field.setPlaceholderText("Search brush name")
        self.search_field.setVisible(False)
        self.search_field.textChanged.connect(self._on_search)
        self.body_layout.addWidget(self.search_field)

        content = QHBoxLayout()
        content.setSpacing(6)
        self.rail = QListWidget()
        self.rail.setObjectName("ibisRail")
        self.rail.setFixedWidth(100)
        # Long category names must elide instead of raising a horizontal
        # scrollbar, whose handle was painting over the footer.
        self.rail.setHorizontalScrollBarPolicy(
            getattr(Qt, "ScrollBarPolicy", Qt).ScrollBarAlwaysOff)
        self.rail.setVerticalScrollBarPolicy(
            getattr(Qt, "ScrollBarPolicy", Qt).ScrollBarAsNeeded)
        self.rail.setTextElideMode(getattr(Qt, "TextElideMode", Qt).ElideRight)
        self.rail.setWordWrap(False)
        self.rail.setFocusPolicy(getattr(Qt, "FocusPolicy", Qt).NoFocus)
        for category in CATEGORIES:
            item = QListWidgetItem(category)
            self.rail.addItem(item)
        self.rail.setCurrentRow(0)
        self.rail.currentRowChanged.connect(self._on_category)
        self.rail.setSizePolicy(QSizePolicy.Policy.Fixed,
                                QSizePolicy.Policy.Expanding)
        content.addWidget(self.rail)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.viewport().setAutoFillBackground(False)
        self.scroll.viewport().setStyleSheet("background: transparent;")
        self.scroll.setHorizontalScrollBarPolicy(
            getattr(Qt, "ScrollBarPolicy", Qt).ScrollBarAlwaysOff)
        holder = QWidget()
        self.list_layout = QVBoxLayout(holder)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(2)
        self.list_layout.addStretch(1)
        self.scroll.setWidget(holder)
        content.addWidget(self.scroll, 1)
        self.body_layout.addLayout(content, 1)

        self.size_row = _RangeRow("Thickness", 1, 300, "px")
        self.opacity_row = _RangeRow("Opacity", 0, 100, "%")
        self.size_row.slider.valueChanged.connect(self._on_size)
        self.opacity_row.slider.valueChanged.connect(self._on_opacity)
        self.body_layout.addWidget(self.size_row)
        self.body_layout.addWidget(self.opacity_row)

        self._sync_tabs()

    # -- UI helpers
    def _tab_button(self, name):
        btn = QToolButton()
        btn.setText(name)
        btn.setObjectName("ibisFlat")
        btn.setCheckable(True)
        btn.setFixedHeight(28)
        btn.setMinimumWidth(70)
        btn.clicked.connect(lambda _=False, n=name: self._set_tab(n))
        return btn

    def _tab_button_state(self):
        self.basic_btn.setChecked(self._tab == "Basic")
        self.custom_btn.setChecked(self._tab == "Custom")

    def _sync_tabs(self):
        self._tab_button_state()
        self.rail.setVisible(self._tab == "Basic")

    def _set_tab(self, name):
        self._tab = name
        self._sync_tabs()
        self._dirty = True
        self._rebuild()

    def _toggle_search(self, on):
        self.search_field.setVisible(bool(on))
        if on:
            self.search_field.setFocus()

    def _on_search(self, text):
        self._search = (text or "").strip().lower()
        self._dirty = True
        self._rebuild()

    def _on_category(self, row):
        if 0 <= row < len(CATEGORIES):
            self._category = CATEGORIES[row]
            self._dirty = True
            self._rebuild()

    # -- list building
    def _entries(self):
        items = []
        favorites = kapi.get_list("customPresets")
        if self._tab == "Custom":
            names = []
            if "History" in (self._category, "All"):
                names.extend(kapi.get_list("presetHistory")[:12])
            names.extend(favorites)
            seen = set()
            for name in names:
                if name in seen:
                    continue
                seen.add(name)
                res = kapi.preset_by_name(name)
                if res is not None:
                    items.append((name, res))
            return items
        if self._category == "Special Pen":
            return []
        for name, res in kapi.presets():
            if self._search and self._search not in name.lower():
                continue
            if self._category != "All" and categorize(name) != self._category:
                continue
            items.append((name, res))
        return items

    def _clear_list(self):
        while self.list_layout.count() > 1:
            item = self.list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._rows = []

    def _rebuild(self):
        if not self._dirty:
            return
        self._dirty = False
        self._clear_list()
        if self._category == "Special Pen" and self._tab == "Basic":
            for label, action_id, note in SPECIAL_PENS:
                self._add_special_row(label, action_id, note)
        else:
            for name, res in self._entries():
                self._add_preset_row(name, res)
        self.count_label.setText(str(len(self._rows)))
        self.refresh()

    def _row_shell(self, title, preview_image, meta):
        row = QWidget()
        row.setFixedHeight(46)
        grid = QGridLayout(row)
        grid.setContentsMargins(4, 2, 4, 2)
        grid.setHorizontalSpacing(7)
        grid.setVerticalSpacing(0)

        stroke = QLabel()
        stroke.setFixedSize(QSize(96, 26))
        stroke.setStyleSheet("background:rgba(255,255,255,0.06);"
                             "border-radius:3px;")
        if preview_image is not None:
            pixmap = QPixmap.fromImage(preview_image)
            stroke.setPixmap(pixmap.scaled(
                QSize(92, 24),
                getattr(Qt, "AspectRatioMode", Qt).KeepAspectRatio,
                getattr(Qt, "TransformationMode", Qt).SmoothTransformation))
            stroke.setAlignment(getattr(Qt, "AlignmentFlag", Qt).AlignCenter)
        else:
            stroke.setText("")

        name = QLabel(title)
        name.setToolTip(title)
        name.setStyleSheet("font-size:11px;")
        meta_label = QLabel(meta)
        meta_label.setObjectName("ibisMuted")
        meta_label.setVisible(bool(meta))

        text_holder = QWidget()
        text_col = QVBoxLayout(text_holder)
        text_col.setSpacing(1)
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.addWidget(name)
        text_col.addWidget(meta_label)

        grid.addWidget(stroke, 0, 0)
        grid.addWidget(text_holder, 0, 1)
        grid.setColumnStretch(1, 1)
        return row, grid, text_holder

    def _add_preset_row(self, name, res):
        row, grid, text_holder = self._row_shell(name,
                                                 kapi.preset_preview(res), "")
        add = QToolButton()
        add.setObjectName("ibisFlat")
        add.setIcon(icons.icon("plus", 15))
        add.setFixedSize(QSize(26, 26))
        add.setToolTip("Add to Custom")
        favorites = kapi.get_list("customPresets")
        if name in favorites:
            add.setEnabled(False)
        add.clicked.connect(lambda _=False, n=name: self._add_favorite(n, add))

        open_btn = QToolButton()
        open_btn.setObjectName("ibisFlat")
        open_btn.setIcon(icons.icon("chevron", 15))
        open_btn.setFixedSize(QSize(26, 26))
        open_btn.setToolTip("Brush settings")
        open_btn.clicked.connect(lambda _=False, r=res, n=name:
                                 self._open_customization(r, n))

        grid.addWidget(add, 0, 2)
        grid.addWidget(open_btn, 0, 3)
        self.list_layout.insertWidget(self.list_layout.count() - 1, row)
        self._rows.append((name, res, row))

        select = self._select_handler(name, res)
        row.mousePressEvent = select
        text_holder.mousePressEvent = select
        self._subscribe_select(row, select)

    def _subscribe_select(self, row, handler):
        for child in row.findChildren(QLabel):
            child.mousePressEvent = handler

    def _add_special_row(self, label, action_id, note):
        row, grid, text_holder = self._row_shell(label, None, note)
        go = QToolButton()
        go.setObjectName("ibisFlat")
        go.setIcon(icons.icon("chevron", 15))
        go.setFixedSize(QSize(26, 26))
        if action_id is None or not kapi.has_action(action_id):
            go.setEnabled(False)
            go.setToolTip("%s — not available in this build" % note)
        else:
            go.setToolTip(note)
        go.clicked.connect(lambda _=False, a=action_id: kapi.trigger(a))
        grid.addWidget(go, 0, 3)
        self.list_layout.insertWidget(self.list_layout.count() - 1, row)
        self._rows.append((label, None, row))
        handler = lambda _event, a=action_id: kapi.trigger(a) if a else None
        row.mousePressEvent = handler
        text_holder.mousePressEvent = handler
        self._subscribe_select(row, handler)

    def _select_handler(self, name, res):
        def handler(_event):
            if kapi.select_preset(res):
                history = [name] + [h for h in kapi.get_list("presetHistory")
                                    if h != name]
                kapi.set_list("presetHistory", history[:12])
                self.refresh()
        return handler

    def _add_favorite(self, name, button):
        favorites = kapi.get_list("customPresets")
        if name in favorites:
            return
        favorites.append(name)
        kapi.set_list("customPresets", favorites)
        button.setEnabled(False)
        button.setToolTip("Already in Custom")

    def _open_customization(self, res, name):
        panel = self._host.get("brush_settings")
        if panel is None:
            return
        panel.set_target(res, name)
        panel.show_panel()
        panel.save_geometry()

    # -- state
    def refresh(self):
        if not self.isVisible():
            return
        # The preset library can still be empty when the panel is first built,
        # so keep retrying until the rows exist.
        if not self._rows:
            self._dirty = True
        self._rebuild()
        size = kapi.brush_size()
        opacity = kapi.brush_opacity() * 100.0
        if not self.size_row.slider.isSliderDown():
            self.size_row.set_value(size)
        if not self.opacity_row.slider.isSliderDown():
            self.opacity_row.set_value(opacity)
        preset = kapi.current_preset()
        name = kapi.preset_name() or "No brush"
        image = kapi.preset_preview(preset, 360, 44)
        self.preview.set_preset(image, name)
        self.title_label.setText("Brush (%d)" % max(0, len(self._rows)))

    def _on_size(self, value):
        kapi.set_brush_size(float(value))
        self.size_row.show_value(value)

    def _on_opacity(self, value):
        kapi.set_brush_opacity(value / 100.0)
        self.opacity_row.show_value(value)


class BrushSettingsPanel(FloatingPanel):
    """Brush Customization for one preset."""

    panel_id = "brush_settings"
    default_size = (390, 470)
    panel_icon = "settings"
    anchor_spec = ("left", "top")
    anchor_offset = (470, 8)

    def __init__(self, host):
        super().__init__("Brush Customization")
        self._host = host
        self._resource = None
        self._name = ""
        self._syncing = False

        self.name_label = QLabel("No brush")
        self.name_label.setObjectName("ibisTitle")
        self.body_layout.addWidget(self.name_label)

        self.size_row = _RangeRow("Size", 1, 300, "px")
        self.opacity_row = _RangeRow("Opacity", 0, 100, "%")
        self.flow_row = _RangeRow("Flow", 0, 100, "%")
        self.rotation_row = _RangeRow("Rotation", -180, 180, "deg")
        self.pattern_row = _RangeRow("Pattern size", 0, 100, "%")
        for row in (self.size_row, self.opacity_row, self.flow_row,
                    self.rotation_row, self.pattern_row):
            row.slider.valueChanged.connect(self._apply_live)
            self.body_layout.addWidget(row)

        self.size_row.slider.valueChanged.connect(
            lambda v: self.size_row.show_value(v))
        self.opacity_row.slider.valueChanged.connect(
            lambda v: self.opacity_row.show_value(v))
        self.flow_row.slider.valueChanged.connect(
            lambda v: self.flow_row.show_value(v))
        self.rotation_row.slider.valueChanged.connect(
            lambda v: self.rotation_row.show_value(v))
        self.pattern_row.slider.valueChanged.connect(
            lambda v: self.pattern_row.show_value(v))

        note = QLabel("Size, opacity, flow, rotation and pattern size are applied "
                      "to the active brush immediately. Spacing, texture, "
                      "pressure and stabilizer live in Krita's brush editor.")
        note.setObjectName("ibisMuted")
        note.setWordWrap(True)
        self.body_layout.addWidget(note)

        buttons = QHBoxLayout()
        editor = QToolButton()
        editor.setText("Krita Brush Editor")
        editor.setObjectName("ibisSecondary")
        editor.setFixedHeight(28)
        editor.clicked.connect(
            lambda: kapi.trigger_first(["show_brush_editor", "edit_brush_settings"]))
        buttons.addWidget(editor)
        buttons.addStretch(1)
        apply_btn = QToolButton()
        apply_btn.setText("Apply")
        apply_btn.setObjectName("ibisPrimary")
        apply_btn.setFixedHeight(28)
        apply_btn.clicked.connect(self._apply_live)
        buttons.addWidget(apply_btn)
        close_btn = QToolButton()
        close_btn.setText("Close")
        close_btn.setObjectName("ibisSecondary")
        close_btn.setFixedHeight(28)
        close_btn.clicked.connect(self.close)
        buttons.addWidget(close_btn)
        self.body_layout.addLayout(buttons)
        self.body_layout.addStretch(1)

    def set_target(self, resource, name):
        self._resource = resource
        self._name = name
        self.name_label.setText(name or "No brush")
        self.refresh()

    def refresh(self):
        if not self.isVisible():
            return
        self._syncing = True
        try:
            name = kapi.preset_name() or self._name
            self.name_label.setText(name)
            if not self.size_row.slider.isSliderDown():
                self.size_row.set_value(kapi.brush_size())
            if not self.opacity_row.slider.isSliderDown():
                self.opacity_row.set_value(kapi.brush_opacity() * 100.0)
            if not self.flow_row.slider.isSliderDown():
                self.flow_row.set_value(kapi.brush_flow() * 100.0)
            if not self.rotation_row.slider.isSliderDown():
                self.rotation_row.set_value(kapi.brush_rotation())
            if not self.pattern_row.slider.isSliderDown():
                self.pattern_row.set_value(kapi.brush_pattern_size() * 100.0)
        finally:
            self._syncing = False

    def _apply_live(self, *_):
        if self._syncing:
            return
        kapi.set_brush_size(self.size_row.slider.value())
        kapi.set_brush_opacity(self.opacity_row.slider.value() / 100.0)
        kapi.set_brush_flow(self.flow_row.slider.value() / 100.0)
        kapi.set_brush_rotation(self.rotation_row.slider.value())
        kapi.set_brush_pattern_size(self.pattern_row.slider.value() / 100.0)
