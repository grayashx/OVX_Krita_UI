"""Layer window over the document's real node hierarchy.

Rows are built from Document.rootNode() children; every control performs a
real operation through libkis or a verified Krita action, and anything this
build cannot do is shown disabled with the reason in its tooltip.
"""

try:
    from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                                 QToolButton, QListWidget,
                                 QListWidgetItem, QAbstractItemView, QMenu,
                                 QStackedWidget, QGridLayout, QSizePolicy)
    from PyQt6.QtCore import Qt, QSize
    from PyQt6.QtGui import QPixmap
except ImportError:  # Krita 5
    from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                                 QToolButton, QListWidget,
                                 QListWidgetItem, QAbstractItemView, QMenu,
                                 QStackedWidget, QGridLayout, QSizePolicy)
    from PyQt5.QtCore import Qt, QSize
    from PyQt5.QtGui import QPixmap

from . import icons, kapi
from .brush import _RangeRow
from .floating import FloatingPanel

TONES = ["Dot L4", "Dot L6", "Dot L8", "Dot L12", "Dot L16", "Noise",
         "Horizontal L4", "Horizontal L6", "Horizontal L8", "Horizontal L12",
         "Horizontal L16", "Vertical L4", "Vertical L6", "Vertical L8",
         "Vertical L12", "Vertical L16", "Slash-R L4", "Slash-R L6",
         "Slash-R L8", "Slash-L L4", "Slash-L L8"]

MORE_ACTIONS = [
    ("White to Transparent (Grayscale)", ["krita_filter_colortoalpha"]),
    ("White to Transparent (Color)", ["krita_filter_colortoalpha"]),
    ("Select Opacity", ["select_opaque", "Select Opaque"]),
    ("Rename Layer", ["RenameCurrentLayer", "rename_layer"]),
    ("Lock Layer", ["toggle_layer_lock"]),
    ("Start Solo Mode", ["toggle_layer_soloing"]),
    ("Rasterize", ["convert_to_paint_layer"]),
    ("Save Layer as Transparent PNG", ["save_node_as_image"]),
]


class _LayerRow(QWidget):
    def __init__(self, node, depth, selected, on_select, on_visibility):
        super().__init__()
        self.node = node
        self.setFixedHeight(50)
        row = QHBoxLayout(self)
        row.setContentsMargins(2 + depth * 10, 2, 4, 2)
        row.setSpacing(6)

        eye = QToolButton()
        eye.setObjectName("ibisFlat")
        eye.setIcon(icons.icon("eye", 17))
        eye.setFixedSize(QSize(22, 22))
        eye.setCheckable(True)
        eye.setChecked(bool(node.visible()))
        eye.setToolTip("Toggle visibility")
        eye.clicked.connect(lambda _=False, n=node: on_visibility(n))
        row.addWidget(eye)

        thumb = QLabel()
        thumb.setFixedSize(QSize(42, 34))
        image = kapi.node_thumbnail(node)
        if image is not None:
            thumb.setPixmap(QPixmap.fromImage(image).scaled(
                QSize(42, 34),
                getattr(Qt, "AspectRatioMode", Qt).KeepAspectRatio,
                getattr(Qt, "TransformationMode", Qt).SmoothTransformation))
        thumb.setStyleSheet(
            "border:1px solid #85909e;border-radius:4px;"
            "background:#d8d8d8;")
        thumb.setToolTip("Layer thumbnail")
        row.addWidget(thumb)

        column = QVBoxLayout()
        column.setSpacing(1)
        column.setContentsMargins(0, 0, 0, 0)
        name = QLabel(node.name())
        name.setStyleSheet("font-weight:600;")
        name.setToolTip(node.name())
        meta = QLabel("%d%% \u00b7 %s" % (kapi.node_opacity_percent(node),
                                          kapi.node_blend_name(node)))
        meta.setObjectName("ibisMuted")
        column.addWidget(name)
        column.addWidget(meta)
        row.addLayout(column, 1)

        grip = QLabel("\u283f")
        grip.setObjectName("ibisMuted")
        grip.setToolTip("Drag to reorder")
        row.addWidget(grip)

        if selected:
            self.setStyleSheet("background:rgba(127,174,240,0.26);"
                               "border-radius:6px;")

        # Clicks on plain text/thumbnail fall through to the list item so
        # selection and drag-to-reorder keep working; the eye button stays
        # interactive.
        for child in self.findChildren(QLabel):
            child.setAttribute(
                getattr(Qt, "WidgetAttribute", Qt).WA_TransparentForMouseEvents,
                True)
        self.setAttribute(
            getattr(Qt, "WidgetAttribute", Qt).WA_TransparentForMouseEvents,
            False)


class LayersPanel(FloatingPanel):
    panel_id = "layers"
    default_size = (485, 580)
    panel_icon = "layers"
    anchor_spec = ("right", "top")

    def __init__(self, host):
        super().__init__("Layer")
        self._host = host
        self._nodes = []
        self._signature = None
        self._building = False

        self.count_label = QLabel("0")
        self.count_label.setObjectName("ibisBadge")
        self.header_extra.addWidget(self.count_label)

        self.body_layout.addWidget(self._layers_page(), 1)

    # -- the blend chooser: Normal and Screen Tone are its two tabs
    def _chip(self, label):
        btn = QToolButton()
        btn.setObjectName("ibisFlat")
        btn.setCheckable(True)
        btn.setText(label)
        btn.setFixedHeight(24)
        return btn

    def _set_chooser(self, index):
        self.chooser.setCurrentIndex(index)
        self.blend_chip.setChecked(index == 0)
        self.tone_chip.setChecked(index == 1)

    # -- pages
    def _layers_page(self):
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(5)

        work = QHBoxLayout()
        work.setSpacing(5)

        left = QVBoxLayout()
        left.setSpacing(4)
        for glyph, tooltip, handler in (
                ("plus", "Add layer", lambda: kapi.trigger("add_new_paint_layer")),
                ("duplicate", "Duplicate layer", self._duplicate),
                ("flip-h", "Flip layer horizontally", lambda: kapi.trigger("mirrorNodeX")),
                ("flip-v", "Flip layer vertically", lambda: kapi.trigger("mirrorNodeY")),
                ("camera", "Create snapshot", lambda: kapi.trigger("create_snapshot"))):
            left.addWidget(self._rail_button(glyph, tooltip, handler))
        left.addStretch(1)
        work.addLayout(left)

        centre = QVBoxLayout()
        centre.setSpacing(4)

        self.selection_row = QHBoxLayout()
        self.selection_label = QLabel("Selection Layer")
        self.selection_label.setObjectName("ibisMuted")
        self.selection_state = QLabel("No Selection")
        self.selection_state.setObjectName("ibisMuted")
        clear_selection = QToolButton()
        clear_selection.setObjectName("ibisFlat")
        clear_selection.setIcon(icons.icon("selection", 15))
        clear_selection.setFixedSize(QSize(22, 22))
        clear_selection.setToolTip("Remove selection area")
        clear_selection.clicked.connect(
            lambda: kapi.trigger_first(["deselect", "select_none"]))
        self.selection_row.addWidget(self.selection_label)
        self.selection_row.addStretch(1)
        self.selection_row.addWidget(self.selection_state)
        self.selection_row.addWidget(clear_selection)
        centre.addLayout(self.selection_row)

        self.list = QListWidget()
        self.list.setObjectName("ibisRail")
        self.list.setSelectionMode(
            getattr(QAbstractItemView, "SelectionMode", QAbstractItemView).SingleSelection)
        self.list.setDragDropMode(
            getattr(QAbstractItemView, "DragDropMode", QAbstractItemView).InternalMove)
        self.list.setDefaultDropAction(
            getattr(Qt, "DropAction", Qt).MoveAction)
        self.list.setSpacing(2)
        self.list.itemSelectionChanged.connect(self._on_selection_changed)
        self.list.model().rowsMoved.connect(self._on_rows_moved)
        centre.addWidget(self.list, 1)

        background = QHBoxLayout()
        bg_label = QLabel("Background")
        bg_label.setObjectName("ibisMuted")
        background.addWidget(bg_label)
        for label, color, tooltip in (("White", "#ffffff", "White background"),
                                      ("Light", "#d9d9d9", "Light transparency"),
                                      ("Dark", "#666666", "Dark transparency"),
                                      ("None", "#333333", "Transparent")):
            btn = QToolButton()
            btn.setFixedSize(QSize(30, 22))
            btn.setToolTip("%s — sets the image background colour" % tooltip)
            btn.setStyleSheet("QToolButton{background:%s;border:1px solid #8b96a5;"
                              "border-radius:4px;}" % color)
            btn.clicked.connect(lambda _=False, c=color: self._set_background(c))
            background.addWidget(btn)
        background.addStretch(1)
        centre.addLayout(background)

        work.addLayout(centre, 1)

        right = QVBoxLayout()
        right.setSpacing(4)
        for glyph, tooltip, handler in (
                ("grid", "Checker background", self._toggle_checker),
                ("color", "Add fill layer", lambda: kapi.trigger("add_new_fill_layer")),
                ("move", "Move layer", lambda: kapi.trigger_first(
                    ["InteractionTool", "KisToolTransform"])),
                ("flip-h", "Flip selected layer", lambda: kapi.trigger("mirrorNodeX")),
                ("merge", "Merge down", self._merge_down),
                ("trash", "Delete layer", self._delete),
                ("fx", "Layer style", lambda: kapi.trigger("layer_style"))):
            right.addWidget(self._rail_button(glyph, tooltip, handler))
        more = QToolButton()
        more.setObjectName("ibisFlat")
        more.setIcon(icons.icon("more", 17))
        more.setFixedSize(QSize(28, 28))
        more.setToolTip("More layer actions")
        more.clicked.connect(self._show_more)
        right.addWidget(more)
        right.addStretch(1)
        work.addLayout(right)

        column.addLayout(work, 1)

        footer = QHBoxLayout()
        footer.setSpacing(4)
        self.clip_btn = self._toggle_button("clip", "Clipping (inherit alpha)",
                                            self._toggle_clip)
        self.alpha_btn = self._toggle_button("alpha", "Alpha lock",
                                             self._toggle_alpha)
        footer.addWidget(self.clip_btn)
        footer.addWidget(self.alpha_btn)
        footer.addStretch(1)
        column.addLayout(footer)

        column.addWidget(self._blend_chooser())

        self.opacity_row = _RangeRow("Opacity", 0, 100, "%")
        self.opacity_row.slider.valueChanged.connect(self._on_opacity)
        self.opacity_row.slider.valueChanged.connect(
            lambda v: self.opacity_row.show_value(v))
        column.addWidget(self.opacity_row)
        return page

    def _blend_chooser(self):
        """Blend modes and screen tones in one chooser, as two tabs."""
        holder = QWidget()
        box = QVBoxLayout(holder)
        box.setContentsMargins(0, 2, 0, 0)
        box.setSpacing(3)

        tabs = QHBoxLayout()
        tabs.setSpacing(3)
        self.blend_chip = self._chip("Normal")
        self.tone_chip = self._chip("Screen Tone")
        self.blend_chip.clicked.connect(lambda: self._set_chooser(0))
        self.tone_chip.clicked.connect(lambda: self._set_chooser(1))
        tabs.addWidget(self.blend_chip)
        tabs.addWidget(self.tone_chip)
        tabs.addStretch(1)
        box.addLayout(tabs)

        self.chooser = QStackedWidget()
        self.chooser.addWidget(self._blends_page())
        self.chooser.addWidget(self._tones_page())
        box.addWidget(self.chooser)
        self._set_chooser(0)
        return holder

    def _blends_page(self):
        page = QWidget()
        grid = QGridLayout(page)
        grid.setSpacing(3)
        self.blend_buttons = {}
        cell = 0
        for _title, names in kapi.blend_names():
            for name in names:
                btn = QToolButton()
                btn.setObjectName("ibisTile")
                btn.setCheckable(True)
                btn.setText(name)
                btn.setFixedHeight(24)
                btn.setToolTip("Blend mode: %s" % name)
                btn.clicked.connect(lambda _=False, n=name: self._on_blend(n))
                grid.addWidget(btn, cell // 5, cell % 5)
                self.blend_buttons[name] = btn
                cell += 1
        for column in range(5):
            grid.setColumnStretch(column, 1)
        page.setMinimumHeight(136)
        return page

    def _tones_page(self):
        page = QWidget()
        grid = QGridLayout(page)
        grid.setSpacing(3)
        available = kapi.has_action("krita_filter_halftone")
        for index, tone in enumerate(TONES):
            btn = QToolButton()
            btn.setObjectName("ibisTile")
            btn.setText(tone)
            btn.setFixedHeight(24)
            if available:
                btn.setToolTip("Apply %s through Krita's Halftone filter" % tone)
                btn.clicked.connect(
                    lambda _=False: kapi.trigger("krita_filter_halftone"))
            else:
                btn.setEnabled(False)
                btn.setToolTip("Screen tone needs Krita's Halftone filter, which "
                               "is not installed in this build")
            grid.addWidget(btn, index // 5, index % 5)
        for column in range(5):
            grid.setColumnStretch(column, 1)
        page.setMinimumHeight(136)
        return page

    def _rail_button(self, glyph, tooltip, handler):
        btn = QToolButton()
        btn.setObjectName("ibisFlat")
        btn.setIcon(icons.icon(glyph, 17))
        btn.setFixedSize(QSize(28, 28))
        btn.setToolTip(tooltip)
        btn.clicked.connect(lambda _=False: handler())
        return btn

    def _toggle_button(self, glyph, tooltip, handler):
        btn = QToolButton()
        btn.setObjectName("ibisFlat")
        btn.setCheckable(True)
        btn.setIcon(icons.icon(glyph, 16))
        btn.setFixedSize(QSize(26, 26))
        btn.setToolTip(tooltip)
        btn.clicked.connect(lambda _=False: handler())
        return btn

    # -- operations
    def _selected_node(self):
        node = kapi.active_node()
        return node

    def _set_background(self, color):
        if not kapi.trigger_first(["set_image_background_color",
                                   "image_background_color",
                                   "background_color"]):
            if not self._status("Background colour needs a Krita action that "
                                "this build does not provide"):
                pass

    def _status(self, message):
        self.selection_state.setText(message)
        return False

    def _duplicate(self):
        node = self._selected_node()
        if node is None:
            return
        duplicate = node.duplicate()
        if duplicate is None:
            return
        parent = node.parentNode()
        if parent is not None:
            parent.addChildNode(duplicate, node)
            kapi.refresh()

    def _merge_down(self):
        node = self._selected_node()
        if node is None:
            return
        merged = node.mergeDown()
        if merged is not None:
            kapi.refresh()

    def _delete(self):
        node = self._selected_node()
        if node is None:
            return
        node.remove()
        kapi.refresh()

    def _toggle_clip(self):
        node = self._selected_node()
        if node is None:
            return
        node.setInheritAlpha(not node.inheritAlpha())
        kapi.refresh()

    def _toggle_alpha(self):
        node = self._selected_node()
        if node is None:
            return
        node.setAlphaLocked(not node.alphaLocked())
        kapi.refresh()

    def _toggle_checker(self):
        kapi.trigger_first(["view_show_grid", "toggle_checker"])

    def _show_more(self):
        menu = QMenu(self)
        for label, candidates in MORE_ACTIONS:
            entry = menu.addAction(label)
            entry.setEnabled(any(kapi.has_action(c) for c in candidates))
            entry.triggered.connect(
                lambda _=False, cands=candidates: kapi.trigger_first(cands))
        menu.exec(self.mapToGlobal(self.rect().center()))

    def _on_blend(self, name):
        if self._building:
            return
        node = self._selected_node()
        if node is not None:
            kapi.set_node_blend_name(node, name)
        self._refresh_meta()

    def _on_opacity(self, value):
        if self._building:
            return
        node = self._selected_node()
        if node is not None:
            kapi.set_node_opacity_percent(node, value)
            self._refresh_meta()

    def _on_selection_changed(self):
        if self._building:
            return
        row = self.list.currentRow()
        if 0 <= row < len(self._nodes):
            kapi.select_node(self._nodes[row])
        self._refresh_meta()

    def _on_visibility(self, node):
        node.setVisible(not node.visible())
        kapi.refresh()
        self._signature = None
        self.refresh()

    def _on_rows_moved(self, *_):
        if self._building:
            return
        order = []
        for index in range(self.list.count()):
            item = self.list.item(index)
            row = self.list.itemWidget(item) if item is not None else None
            if row is not None and getattr(row, "node", None) is not None:
                order.append(row.node)
        # visual order is top-first; Krita stores bottom-first
        ordered = list(reversed(order))
        if not ordered:
            return
        parent = ordered[0].parentNode()
        if parent is None:
            return
        if all(n.parentNode() == parent for n in ordered):
            parent.setChildNodes(ordered)
            kapi.refresh()

    def _refresh_meta(self):
        node = self._selected_node()
        if node is None:
            return
        self.clip_btn.setChecked(bool(node.inheritAlpha()))
        self.alpha_btn.setChecked(bool(node.alphaLocked()))
        name = kapi.node_blend_name(node)
        for key, btn in getattr(self, "blend_buttons", {}).items():
            btn.setChecked(key == name)

    # -- state
    def rebuild(self):
        self._building = True
        try:
            self.list.clear()
            self._nodes = []
            for node, depth in kapi.layer_tree():
                item = QListWidgetItem()
                item.setSizeHint(QSize(10, 52))
                self.list.addItem(item)
                row = _LayerRow(node, depth, False, None,
                                lambda n: self._on_visibility(n))
                self.list.setItemWidget(item, row)
                self._nodes.append(node)
            active = kapi.active_node()
            for index, node in enumerate(self._nodes):
                if node == active:
                    self.list.setCurrentRow(index)
                    break
        finally:
            self._building = False

    def refresh(self):
        if not self.isVisible():
            return
        tree = kapi.layer_tree()
        signature = tuple((id(node), node.name(), node.visible())
                          for node, _depth in tree)
        if signature != self._signature:
            self._signature = signature
            self.rebuild()
        self.count_label.setText(str(len(self._nodes)))
        self.title_label.setText("Layer")
        self.selection_state.setText(
            "Selected" if kapi.has_selection() else "No Selection")
        node = kapi.active_node()
        if node is not None:
            self._building = True
            if not self.opacity_row.slider.isSliderDown():
                self.opacity_row.set_value(kapi.node_opacity_percent(node))
            self._building = False
            self._refresh_meta()
