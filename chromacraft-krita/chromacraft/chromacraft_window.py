"""ChromaCraft modeless window."""

from __future__ import annotations

import json
import random
import typing
from pathlib import Path

from .qt_compat import (
    FRAME_NOFRAME,
    QAbstractButton,
    QAbstractItemView,
    QAbstractSlider,
    QAbstractSpinBox,
    QPlainTextEdit,
    QTextEdit,
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QKeySequence,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QShortcut,
    QSizePolicy,
    QSlider,
    Qt,
    QTimer,
    QVBoxLayout,
    QWidget,
    pyqtSignal,
)

from .chromacraft_widgets import (
    ColorBoxTile,
    ColorWheelCanvas,
    ProportionField,
    SavedSwatchStrip,
    SegmentedControl,
    VerticalRatioPreview,
    build_stylesheet,
    style_combo,
)
from .color_math import get_luminance, hex_to_rgb, percent_array, rgb_to_hex
from .harmonies import DEFAULT_MODE, DEFAULT_SPREAD, HARMONY_MODES
from .palette_generator import (
    DEFAULTS,
    PaletteGenerator,
    build_css_content,
    build_gpl_content,
    build_json_payload,
    format_tone_label,
)
from .palette_storage import PaletteStorage
from .style_engine import STYLE_PROFILES, style_groups


class ChromaCraftWindow(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ccRoot")
        self.setWindowTitle("ChromaCraft - Interactive Color Harmony Engine")
        self.setWindowFlags(Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setMinimumSize(680, 580)
        self.resize(1320, 880)
        self.setStyleSheet(build_stylesheet())

        self.generator = PaletteGenerator()
        self.storage = PaletteStorage()
        self._initialized = False
        self._last_columns_color = 0
        self._last_columns_prop = 0
        self._header_narrow = None
        self._main_narrow = None
        self._workspace_narrow = None
        self._tiles: typing.List[ColorBoxTile] = []
        self._fields: typing.List[ProportionField] = []
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._hide_toast)
        # Coalesce drag and slider updates to at most one render per frame.
        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(16)
        self._render_timer.timeout.connect(self._flush_render)
        self._pending_preserve = -1
        self._last_tile_count = -1
        self._last_field_count = -1
        self._last_base_hex = None
        self._last_readout = None
        self._last_badge = None
        self._last_ratio_text = None
        self._last_total_text = None
        self._last_style_desc = None
        self._last_tone_text = None
        self._last_spread_texts = None
        self._saved_entries: typing.List[typing.Dict[str, typing.Any]] = []
        self._omni_window = None

        self._build_ui()
        self._load_initial_state()
        self._space_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        self._space_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._space_shortcut.activated.connect(self.randomize_harmony)
        app = QApplication.instance()
        if app is not None:
            app.focusChanged.connect(self._on_focus_changed)
        self._initialized = True
        self._apply_responsive(force=True)
        self.update_spread_visibility()
        self.render_saved_palettes()
        self.render_all()

    # ------------------------------------------------------------------ UI
    def _make_button(self, text: str, kind: str = "btn", tooltip: str = "") -> QPushButton:
        button = QPushButton(text)
        button.setProperty("cc", kind)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        if tooltip:
            button.setToolTip(tooltip)
        return button

    def _make_section_label(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setProperty("cc", "section")
        return label

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Header -----------------------------------------------------------
        self.header = QWidget()
        self.header.setObjectName("ccHeader")
        self.header_grid = QGridLayout(self.header)
        self.header_grid.setContentsMargins(24, 12, 24, 12)
        self.header_grid.setHorizontalSpacing(12)
        self.header_grid.setVerticalSpacing(10)
        brand = QWidget()
        brand_layout = QHBoxLayout(brand)
        brand_layout.setContentsMargins(0, 0, 0, 0)
        brand_layout.setSpacing(10)
        from .chromacraft_widgets import BrandLogo

        brand_layout.addWidget(BrandLogo())
        title = QLabel("ChromaCraft Engine")
        title.setProperty("cc", "h1")
        brand_layout.addWidget(title)
        badge = QLabel("HSV | OKLCH | RYB")
        badge.setProperty("cc", "badge")
        brand_layout.addWidget(badge)
        brand_layout.addStretch(1)
        self.brand = brand

        self.toolbar = QWidget()
        toolbar_layout = QHBoxLayout(self.toolbar)
        toolbar_layout.setContentsMargins(0, 0, 0, 0)
        toolbar_layout.setSpacing(8)
        self.engine_toggle_btn = self._make_button(
            "OmniColor", "btn", "Switch to the OmniColor material engine"
        )
        self.reset_all_btn = self._make_button(
            "Reset Defaults", "btn", "Reset wheel, spread, tone step, and locks to default"
        )
        self.randomize_btn = self._make_button("Randomize (Space)", "btn", "Shortcut: Spacebar")
        self.save_palette_btn = self._make_button("Save Palette", "btn")
        self.export_krita_btn = self._make_button("Export Krita (.gpl)", "btnPrimary")
        self.add_layer_btn = self._make_button("Add as Layer", "btnPrimary")
        self.add_layer_btn.setToolTip(
            "Add the generated colors to a new transparent layer in the bottom-right corner of the canvas"
        )
        for button in (
            self.engine_toggle_btn,
            self.reset_all_btn,
            self.randomize_btn,
            self.save_palette_btn,
            self.export_krita_btn,
            self.add_layer_btn,
        ):
            toolbar_layout.addWidget(button)
        self.header_grid.addWidget(self.brand, 0, 0)
        self.header_grid.addWidget(self.toolbar, 0, 1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.header_grid.setColumnStretch(0, 0)
        self.header_grid.setColumnStretch(1, 1)
        root.addWidget(self.header)

        # Scroll area ------------------------------------------------------
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(FRAME_NOFRAME)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setStyleSheet("background: transparent;")
        outer = QHBoxLayout(content)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addStretch(1)
        self.container = QWidget()
        self.container.setMaximumWidth(1280)
        self.container.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        container_layout = QVBoxLayout(self.container)
        container_layout.setContentsMargins(22, 22, 22, 22)
        container_layout.setSpacing(0)
        self.content_grid = QGridLayout()
        self.content_grid.setHorizontalSpacing(22)
        self.content_grid.setVerticalSpacing(22)
        container_layout.addLayout(self.content_grid)
        outer.addWidget(self.container, 100)
        outer.addStretch(1)
        self.scroll.setWidget(content)
        root.addWidget(self.scroll, 1)

        # Left card --------------------------------------------------------
        self.left_card = QFrame()
        self.left_card.setProperty("cc", "card")
        left = QVBoxLayout(self.left_card)
        left.setContentsMargins(18, 18, 18, 18)
        left.setSpacing(16)
        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(8)
        title_row.addWidget(self._make_section_label("Color Wheel Controller"))
        title_row.addStretch(1)
        self.readout_label = QLabel("H:210 S:85% V:92%")
        self.readout_label.setProperty("cc", "strongMono")
        title_row.addWidget(self.readout_label)
        left.addLayout(title_row)

        toggles = QGridLayout()
        toggles.setContentsMargins(0, 0, 0, 0)
        toggles.setHorizontalSpacing(8)
        toggles.setVerticalSpacing(8)
        self.wheel_type_toggle = SegmentedControl((("rgb", "RGB Wheel"), ("ryb", "RYB Painter")))
        self.space_toggle = SegmentedControl((("hsv", "HSV Box"), ("oklch", "OKLCH Space")))
        toggles.addWidget(self.wheel_type_toggle, 0, 0)
        toggles.addWidget(self.space_toggle, 0, 1)
        left.addLayout(toggles)

        wheel_stage = QWidget()
        stage_layout = QHBoxLayout(wheel_stage)
        stage_layout.setContentsMargins(0, 4, 0, 4)
        stage_layout.setSpacing(0)
        stage_layout.addStretch(1)
        self.canvas = ColorWheelCanvas(self.generator)
        stage_layout.addWidget(self.canvas)
        stage_layout.addStretch(1)
        left.addWidget(wheel_stage)

        input_row = QHBoxLayout()
        input_row.setContentsMargins(0, 0, 0, 0)
        input_row.setSpacing(8)
        hex_wrap = QFrame()
        hex_wrap.setProperty("cc", "hexwrap")
        hex_layout = QHBoxLayout(hex_wrap)
        hex_layout.setContentsMargins(10, 4, 10, 4)
        hex_layout.setSpacing(8)
        self.base_preview_dot = QLabel()
        self.base_preview_dot.setFixedSize(18, 18)
        self.base_preview_dot.setStyleSheet(
            "background-color: #2488EB; border-radius: 4px; border: 1px solid rgba(255,255,255,64);"
        )
        hex_layout.addWidget(self.base_preview_dot)
        self.hex_input = QLineEdit("#2488EB")
        self.hex_input.setMaxLength(7)
        self.hex_input.setAccessibleName("Base Hex Color")
        hex_layout.addWidget(self.hex_input, 1)
        self.apply_hex_btn = self._make_button("Set Base", "btn")
        input_row.addWidget(hex_wrap, 1)
        input_row.addWidget(self.apply_hex_btn)
        left.addLayout(input_row)

        harmony_box = QVBoxLayout()
        harmony_box.setContentsMargins(0, 0, 0, 0)
        harmony_box.setSpacing(6)
        harmony_box.addWidget(self._make_section_label("Harmony Rule"))
        self.harmony_select = QComboBox()
        style_combo(self.harmony_select)
        for mode, label in HARMONY_MODES:
            self.harmony_select.addItem(label, mode)
        self.harmony_select.setCurrentIndex(self.harmony_select.findData(DEFAULT_MODE))
        harmony_box.addWidget(self.harmony_select)
        left.addLayout(harmony_box)

        self.spread_group = QFrame()
        self.spread_group.setProperty("cc", "sliderGroup")
        spread_layout = QVBoxLayout(self.spread_group)
        spread_layout.setContentsMargins(12, 10, 12, 10)
        spread_layout.setSpacing(6)
        spread_head = QHBoxLayout()
        spread_head.setContentsMargins(0, 0, 0, 0)
        spread_head.setSpacing(8)
        self.spread_label = QLabel("Harmony Spread Angle")
        self.spread_label.setProperty("cc", "small")
        spread_head.addWidget(self.spread_label)
        spread_head.addStretch(1)
        self.spread_value = QLabel("30 deg")
        self.spread_value.setProperty("cc", "strongMono")
        spread_head.addWidget(self.spread_value)
        self.reset_spread_btn = self._make_button("Reset", "btnSm")
        spread_head.addWidget(self.reset_spread_btn)
        spread_layout.addLayout(spread_head)
        self.spread_slider = QSlider(Qt.Orientation.Horizontal)
        self.spread_slider.setRange(10, 60)
        self.spread_slider.setValue(DEFAULT_SPREAD)
        self.spread_slider.setCursor(Qt.CursorShape.PointingHandCursor)
        spread_layout.addWidget(self.spread_slider)
        left.addWidget(self.spread_group)
        left.addStretch(1)

        # Right card -------------------------------------------------------
        self.right_card = QFrame()
        self.right_card.setProperty("cc", "card")
        right = QVBoxLayout(self.right_card)
        right.setContentsMargins(18, 18, 18, 18)
        right.setSpacing(16)
        ws_title = QHBoxLayout()
        ws_title.setContentsMargins(0, 0, 0, 0)
        ws_title.setSpacing(8)
        ws_title.addWidget(self._make_section_label("Harmony Workspace"))
        ws_title.addStretch(1)
        self.engine_badge = QLabel("Digital RGB | Standard HSV")
        self.engine_badge.setProperty("cc", "small")
        ws_title.addWidget(self.engine_badge)
        right.addLayout(ws_title)

        self.workspace_grid = QGridLayout()
        self.workspace_grid.setContentsMargins(0, 0, 0, 0)
        self.workspace_grid.setHorizontalSpacing(16)
        self.workspace_grid.setVerticalSpacing(10)

        # Selected palette card
        self.selected_card = QFrame()
        self.selected_card.setProperty("cc", "subcard")
        selected_layout = QVBoxLayout(self.selected_card)
        selected_layout.setContentsMargins(12, 12, 12, 12)
        selected_layout.setSpacing(10)
        selected_toolbar = QHBoxLayout()
        selected_toolbar.setContentsMargins(0, 0, 0, 0)
        selected_toolbar.setSpacing(10)
        selected_toolbar.addWidget(self._make_section_label("Selected Palette"))
        selected_toolbar.addStretch(1)
        tone_box = QFrame()
        tone_box.setProperty("cc", "toneBox")
        tone_layout = QHBoxLayout(tone_box)
        tone_layout.setContentsMargins(10, 4, 10, 4)
        tone_layout.setSpacing(8)
        tone_label = QLabel("Tone Step")
        tone_label.setProperty("cc", "small")
        tone_layout.addWidget(tone_label)
        self.tone_slider = QSlider(Qt.Orientation.Horizontal)
        self.tone_slider.setRange(-65, 80)
        self.tone_slider.setSingleStep(1)
        self.tone_slider.setValue(0)
        self.tone_slider.setFixedWidth(96)
        self.tone_slider.setCursor(Qt.CursorShape.PointingHandCursor)
        tone_layout.addWidget(self.tone_slider)
        self.tone_value = QLabel("Base")
        self.tone_value.setProperty("cc", "strongMono")
        self.tone_value.setMinimumWidth(44)
        self.tone_value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        tone_layout.addWidget(self.tone_value)
        self.reset_tone_btn = self._make_button("Reset", "btnSm")
        self.reset_tone_btn.setToolTip("Reset to Base")
        tone_layout.addWidget(self.reset_tone_btn)
        selected_toolbar.addWidget(tone_box)
        selected_layout.addLayout(selected_toolbar)
        self.color_boxes_container = QWidget()
        self.color_grid = QGridLayout(self.color_boxes_container)
        self.color_grid.setContentsMargins(0, 0, 0, 0)
        self.color_grid.setHorizontalSpacing(10)
        self.color_grid.setVerticalSpacing(10)
        selected_layout.addWidget(self.color_boxes_container)
        selected_layout.addStretch(1)

        # Vertical preview card
        self.preview_card = QFrame()
        self.preview_card.setProperty("cc", "subcard")
        preview_layout = QVBoxLayout(self.preview_card)
        preview_layout.setContentsMargins(12, 12, 12, 12)
        preview_layout.setSpacing(8)
        preview_head = QHBoxLayout()
        preview_head.setContentsMargins(0, 0, 0, 0)
        preview_head.setSpacing(8)
        preview_head.addWidget(self._make_section_label("Palette Ratio Preview"))
        preview_head.addStretch(1)
        self.proportion_total = QLabel("100% total")
        self.proportion_total.setProperty("cc", "footnote")
        preview_head.addWidget(self.proportion_total)
        preview_layout.addLayout(preview_head)
        self.ratio_summary = QLabel("60% / 30% / 10%")
        self.ratio_summary.setProperty("cc", "ratioSummary")
        self.ratio_summary.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview_layout.addWidget(self.ratio_summary)
        self.vertical_preview = VerticalRatioPreview()
        preview_layout.addWidget(self.vertical_preview)
        preview_note = QLabel(
            "This preview shows the actual relative area assigned to each harmony color. Adjust the matching sliders below."
        )
        preview_note.setProperty("cc", "footnote")
        preview_note.setWordWrap(True)
        preview_layout.addWidget(preview_note)
        preview_layout.addStretch(1)

        # Proportion engine
        self.proportion_card = QFrame()
        self.proportion_card.setProperty("cc", "subcard")
        prop_layout = QVBoxLayout(self.proportion_card)
        prop_layout.setContentsMargins(11, 9, 11, 9)
        prop_layout.setSpacing(6)
        prop_head = QHBoxLayout()
        prop_head.setContentsMargins(0, 0, 0, 0)
        prop_head.setSpacing(8)
        prop_title = QLabel("Palette Color Proportions")
        prop_title.setStyleSheet("font-size: 11px; font-weight: 700;")
        prop_head.addWidget(prop_title)
        prop_head.addStretch(1)
        self.reset_proportions_btn = self._make_button("Reset ratios", "btnSm")
        prop_head.addWidget(self.reset_proportions_btn)
        prop_layout.addLayout(prop_head)
        style_row = QHBoxLayout()
        style_row.setContentsMargins(0, 0, 0, 0)
        style_row.setSpacing(7)
        style_label = QLabel("Rendering style")
        style_label.setProperty("cc", "footnote")
        style_label.setFixedWidth(82)
        style_row.addWidget(style_label)
        self.style_select = QComboBox()
        self.style_select.setProperty("cc", "compact")
        style_combo(self.style_select)
        for group_label, ids in style_groups():
            self.style_select.addItem(group_label, None)
            model = self.style_select.model()
            item = model.item(self.style_select.count() - 1)
            if item is not None:
                item.setEnabled(False)
            for style_id in ids:
                self.style_select.addItem(STYLE_PROFILES[style_id]["label"], style_id)
        self.style_select.setCurrentIndex(self.style_select.findData("anime"))
        style_row.addWidget(self.style_select, 1)
        prop_layout.addLayout(style_row)
        self.style_description = QLabel(
            "Crisp color separation, clear light/shadow structure, strong accents and controlled complementary contrast."
        )
        self.style_description.setProperty("cc", "footnote")
        self.style_description.setWordWrap(False)
        self.style_description.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        prop_layout.addWidget(self.style_description)
        self.proportion_controls = QWidget()
        self.proportion_grid = QGridLayout(self.proportion_controls)
        self.proportion_grid.setContentsMargins(0, 0, 0, 0)
        self.proportion_grid.setHorizontalSpacing(10)
        self.proportion_grid.setVerticalSpacing(5)
        prop_layout.addWidget(self.proportion_controls)
        source_note = QLabel(
            "Style profiles adapted from the uploaded Swatch Tool engine files: app.js and the style selector in the supplied HTML."
        )
        source_note.setProperty("cc", "tiny")
        source_note.setWordWrap(False)
        source_note.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        prop_layout.addWidget(source_note)

        self.workspace_grid.addWidget(self.selected_card, 0, 0)
        self.workspace_grid.addWidget(self.preview_card, 0, 1, 2, 1)
        self.workspace_grid.addWidget(self.proportion_card, 1, 0)
        right.addLayout(self.workspace_grid)

        # Export section
        export_box = QVBoxLayout()
        export_box.setContentsMargins(0, 0, 0, 0)
        export_box.setSpacing(8)
        export_box.addWidget(self._make_section_label("Export Palette"))
        export_row = QHBoxLayout()
        export_row.setContentsMargins(0, 0, 0, 0)
        export_row.setSpacing(8)
        self.copy_css_btn = self._make_button("Copy CSS Variables", "btn")
        self.copy_json_btn = self._make_button("Copy JSON", "btn")
        self.download_gpl_btn = self._make_button("Download GIMP/Krita (.gpl)", "btn")
        export_row.addWidget(self.copy_css_btn)
        export_row.addWidget(self.copy_json_btn)
        export_row.addWidget(self.download_gpl_btn)
        export_row.addStretch(1)
        export_box.addLayout(export_row)
        right.addLayout(export_box)

        # Saved palettes
        saved_box = QVBoxLayout()
        saved_box.setContentsMargins(0, 0, 0, 0)
        saved_box.setSpacing(8)
        saved_head = QHBoxLayout()
        saved_head.setContentsMargins(0, 0, 0, 0)
        saved_head.setSpacing(8)
        saved_head.addWidget(self._make_section_label("Saved Palettes"))
        saved_head.addStretch(1)
        self.saved_count = QLabel("0 saved")
        self.saved_count.setProperty("cc", "monoSmall")
        saved_head.addWidget(self.saved_count)
        saved_box.addLayout(saved_head)
        self.saved_scroll = QScrollArea()
        self.saved_scroll.setWidgetResizable(True)
        self.saved_scroll.setMaximumHeight(200)
        self.saved_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.saved_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.saved_list_widget = QWidget()
        self.saved_list_widget.setStyleSheet("background: transparent;")
        self.saved_layout = QVBoxLayout(self.saved_list_widget)
        self.saved_layout.setContentsMargins(0, 0, 0, 0)
        self.saved_layout.setSpacing(8)
        self.saved_scroll.setWidget(self.saved_list_widget)
        saved_box.addWidget(self.saved_scroll)
        right.addLayout(saved_box)

        self.content_grid.addWidget(self.left_card, 0, 0)
        self.content_grid.addWidget(self.right_card, 0, 1)
        self.content_grid.setColumnStretch(1, 1)
        self.content_grid.setRowStretch(1, 1)

        # Toast overlay
        self.toast = QLabel("Copied to clipboard")
        self.toast.setProperty("cc", "toast")
        self.toast.setParent(self)
        self.toast.hide()

        # Signals ----------------------------------------------------------
        self.engine_toggle_btn.clicked.connect(self.open_omnicolor_engine)
        self.reset_all_btn.clicked.connect(self.reset_all)
        self.randomize_btn.clicked.connect(self.randomize_harmony)
        self.save_palette_btn.clicked.connect(self.save_palette)
        self.export_krita_btn.clicked.connect(self.export_krita)
        self.add_layer_btn.clicked.connect(self.add_as_layer)
        self.wheel_type_toggle.changed.connect(self._on_wheel_type_changed)
        self.space_toggle.changed.connect(self._on_space_changed)
        self.canvas.changed.connect(self._schedule_render)
        self.apply_hex_btn.clicked.connect(self.apply_hex_from_input)
        self.hex_input.returnPressed.connect(self.apply_hex_from_input)
        self.harmony_select.currentIndexChanged.connect(self._on_harmony_changed)
        self.spread_slider.valueChanged.connect(self._on_spread_changed)
        self.reset_spread_btn.clicked.connect(self.reset_spread)
        self.tone_slider.valueChanged.connect(self._on_tone_changed)
        self.reset_tone_btn.clicked.connect(self.reset_tone)
        self.vertical_preview.copyRequested.connect(self.copy_to_clipboard)
        self.style_select.currentIndexChanged.connect(self._on_style_changed)
        self.reset_proportions_btn.clicked.connect(self.reset_proportions)
        self.copy_css_btn.clicked.connect(self.copy_css)
        self.copy_json_btn.clicked.connect(self.copy_json)
        self.download_gpl_btn.clicked.connect(self.download_gpl)

    # ------------------------------------------------------- initial state
    def _load_initial_state(self):
        if self.storage.load_failed:
            QMessageBox.warning(
                self, "ChromaCraft",
                "Could not read the saved ChromaCraft state: %s\n\n"
                "Defaults were loaded. The old state file is kept and a copy "
                "is made before the next save."
                % (self.storage.last_error or "unknown error"))
        saved = self.storage.load_proportion_settings()
        style = saved.get("style")
        if isinstance(style, str) and style in STYLE_PROFILES:
            self.generator.proportion_style = style
        offsets_count = self.generator.mode_offset_count()
        ratios = saved.get("proportions")
        if (isinstance(ratios, list) and len(ratios) == offsets_count
                and all(isinstance(value, (int, float))
                        and not isinstance(value, bool)
                        and value == value and value >= 0
                        for value in ratios)):
            self.generator.proportion_values = percent_array(ratios)
            self.generator.current_proportion_count = offsets_count
        self.generator.ensure_proportions(offsets_count)
        self.style_select.blockSignals(True)
        self.style_select.setCurrentIndex(self.style_select.findData(self.generator.proportion_style))
        self.style_select.blockSignals(False)
        self._persist_proportions()

    def _persist_proportions(self):
        if not self.storage.save_proportion_settings(
            self.generator.proportion_style, self.generator.proportion_values
        ):
            self.show_toast("Could not save proportions: %s"
                            % (self.storage.last_error or "write failed"))

    # ---------------------------------------------------------- responsive
    def _apply_responsive(self, force: bool = False):
        width = self.width()
        header_narrow = width < 980
        if force or header_narrow != self._header_narrow:
            self._header_narrow = header_narrow
            self.header_grid.removeWidget(self.brand)
            self.header_grid.removeWidget(self.toolbar)
            if header_narrow:
                self.header_grid.addWidget(self.brand, 0, 0)
                self.header_grid.addWidget(self.toolbar, 1, 0, Qt.AlignmentFlag.AlignLeft)
            else:
                self.header_grid.addWidget(self.brand, 0, 0)
                self.header_grid.addWidget(
                    self.toolbar,
                    0,
                    1,
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                )

        main_narrow = width < 920
        if force or main_narrow != self._main_narrow:
            self._main_narrow = main_narrow
            self.content_grid.removeWidget(self.left_card)
            self.content_grid.removeWidget(self.right_card)
            if main_narrow:
                self.left_card.setMinimumWidth(0)
                self.left_card.setMaximumWidth(16777215)
                self.content_grid.addWidget(self.left_card, 0, 0)
                self.content_grid.addWidget(self.right_card, 1, 0)
                self.content_grid.setColumnStretch(0, 1)
                self.content_grid.setColumnStretch(1, 0)
                self.content_grid.setColumnMinimumWidth(0, 0)
            else:
                self.left_card.setMinimumWidth(380)
                self.left_card.setMaximumWidth(380)
                self.content_grid.addWidget(self.left_card, 0, 0)
                self.content_grid.addWidget(self.right_card, 0, 1)
                self.content_grid.setColumnStretch(0, 0)
                self.content_grid.setColumnStretch(1, 1)
                self.content_grid.setColumnMinimumWidth(0, 380)

        workspace_narrow = width < 720
        if force or workspace_narrow != self._workspace_narrow:
            self._workspace_narrow = workspace_narrow
            self.workspace_grid.removeWidget(self.selected_card)
            self.workspace_grid.removeWidget(self.preview_card)
            self.workspace_grid.removeWidget(self.proportion_card)
            if workspace_narrow:
                self.preview_card.setMinimumWidth(0)
                self.preview_card.setMaximumWidth(16777215)
                self.workspace_grid.addWidget(self.selected_card, 0, 0)
                self.workspace_grid.addWidget(self.proportion_card, 1, 0)
                self.workspace_grid.addWidget(self.preview_card, 2, 0)
                self.workspace_grid.setColumnStretch(0, 1)
                self.workspace_grid.setColumnStretch(1, 0)
                self.workspace_grid.setColumnMinimumWidth(0, 0)
            else:
                self.preview_card.setFixedWidth(220)
                self.workspace_grid.addWidget(self.selected_card, 0, 0)
                self.workspace_grid.addWidget(self.preview_card, 0, 1, 2, 1)
                self.workspace_grid.addWidget(self.proportion_card, 1, 0)
                self.workspace_grid.setColumnStretch(0, 1)
                self.workspace_grid.setColumnStretch(1, 0)
                self.workspace_grid.setColumnMinimumWidth(0, 0)
        self._reflow_color_tiles()
        self._reflow_proportion_fields()
        self._position_toast()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._initialized:
            self._apply_responsive()
            self._position_toast()

    def _reflow_color_tiles(self):
        if not self._tiles:
            return
        width = self.color_boxes_container.width()
        if width < 50:
            width = self.right_card.width() - 36
        if width < 50:
            width = max(300, self.width() - 120)
        columns = max(1, min(len(self._tiles), (width + 10) // (104 + 10)))
        count = len(self._tiles)
        if (columns == self._last_columns_color and count == self._last_tile_count
                and self.color_grid.count() == count):
            return
        self._last_columns_color = columns
        self._last_tile_count = count
        while self.color_grid.count():
            self.color_grid.takeAt(0)
        for index, tile in enumerate(self._tiles):
            self.color_grid.addWidget(tile, index // columns, index % columns)
        for column in range(max(columns, 8)):
            self.color_grid.setColumnStretch(column, 1 if column < columns else 0)

    def _reflow_proportion_fields(self):
        if not self._fields:
            return
        width = self.proportion_controls.width()
        if width < 50:
            width = self.right_card.width() - 60
        if width < 50:
            width = max(300, self.width() - 120)
        columns = max(1, min(len(self._fields), (width + 10) // (120 + 10)))
        count = len(self._fields)
        if (columns == self._last_columns_prop and count == self._last_field_count
                and self.proportion_grid.count() == count):
            return
        self._last_columns_prop = columns
        self._last_field_count = count
        while self.proportion_grid.count():
            self.proportion_grid.takeAt(0)
        for index, field in enumerate(self._fields):
            self.proportion_grid.addWidget(field, index // columns, index % columns)
        for column in range(max(columns, 8)):
            self.proportion_grid.setColumnStretch(column, 1 if column < columns else 0)

    def _position_toast(self):
        if not hasattr(self, "toast") or not self.toast.isVisible():
            return
        self.toast.adjustSize()
        x = max(10, self.width() - self.toast.width() - 20)
        y = max(10, self.height() - self.toast.height() - 20)
        self.toast.move(x, y)

    # ---------------------------------------------------------- rendering
    def update_spread_visibility(self):
        adjustable, label, value = self.generator.spread_description()
        key = (adjustable, label, value)
        if key == self._last_spread_texts:
            return
        self._last_spread_texts = key
        self.spread_group.setVisible(adjustable)
        if self.spread_label.text() != label:
            self.spread_label.setText(label)
        if self.spread_value.text() != value:
            self.spread_value.setText(value)

    def _schedule_render(self, preserve_proportion_index: int = -1):
        """Ask for one render on the next frame; many calls make one render."""
        self._pending_preserve = preserve_proportion_index
        if not self._render_timer.isActive():
            self._render_timer.start(16)

    def _flush_render(self):
        self._render_timer.stop()
        preserve = self._pending_preserve
        self._pending_preserve = -1
        self.render_all(preserve)

    def render_all(self, preserve_proportion_index: int = -1):
        self._render_timer.stop()
        self._pending_preserve = -1
        was_updates = self.updatesEnabled()
        if was_updates:
            self.setUpdatesEnabled(False)
        try:
            self._render_palette(preserve_proportion_index)
        finally:
            if was_updates:
                self.setUpdatesEnabled(True)

    def _render_palette(self, preserve_proportion_index: int = -1):
        generator = self.generator
        palette = generator.generate_palette()
        self.canvas.set_palette(palette)
        self.canvas.update()

        if int(self.spread_slider.value()) != int(generator.spread):
            self.spread_slider.blockSignals(True)
            self.spread_slider.setValue(int(generator.spread))
            self.spread_slider.blockSignals(False)
        if int(self.tone_slider.value()) != int(generator.tone_shift):
            self.tone_slider.blockSignals(True)
            self.tone_slider.setValue(int(generator.tone_shift))
            self.tone_slider.blockSignals(False)
        tone_text = format_tone_label(generator.tone_shift)
        if tone_text != self._last_tone_text:
            self._last_tone_text = tone_text
            self.tone_value.setText(tone_text)

        base_item = palette[0]
        base_hex = base_item["baseHex"]
        if not self.hex_input.hasFocus() and self.hex_input.text() != base_hex:
            self.hex_input.setText(base_hex)
        if base_hex != self._last_base_hex:
            self._last_base_hex = base_hex
            self.base_preview_dot.setStyleSheet(
                f"background-color: {base_hex}; border-radius: 4px; border: 1px solid rgba(255,255,255,64);"
            )
        readout = generator.readout_text()
        if readout != self._last_readout:
            self._last_readout = readout
            self.readout_label.setText(readout)
        badge = generator.engine_badge()
        if badge != self._last_badge:
            self._last_badge = badge
            self.engine_badge.setText(badge)

        self._render_color_boxes(palette)
        self.vertical_preview.set_palette(palette)
        pcts = [item["role"]["pct"] for item in palette]
        ratio_text = " / ".join(f"{pct}%" for pct in pcts) + " · 100%"
        if ratio_text != self._last_ratio_text:
            self._last_ratio_text = ratio_text
            self.ratio_summary.setText(ratio_text)
        total_text = f"{sum(pcts)}% total"
        if total_text != self._last_total_text:
            self._last_total_text = total_text
            self.proportion_total.setText(total_text)
        profile = STYLE_PROFILES.get(generator.proportion_style, STYLE_PROFILES["anime"])
        description = profile["description"]
        if description != self._last_style_desc:
            self._last_style_desc = description
            self.style_description.setText(description)
            self.style_description.setToolTip(description)
        self._render_proportions(palette, preserve_proportion_index)
        self._reflow_color_tiles()
        self._reflow_proportion_fields()
        self.update_spread_visibility()

    def _render_color_boxes(self, palette):
        if len(self._tiles) != len(palette):
            while self.color_grid.count():
                item = self.color_grid.takeAt(0)
                widget = item.widget()
                if widget is not None:
                    widget.deleteLater()
            self._tiles = []
            for index in range(len(palette)):
                tile = ColorBoxTile(index)
                tile.clicked.connect(lambda idx=index, t=tile: self._tile_clicked(idx, t))
                tile.lockToggled.connect(self._toggle_lock)
                self._tiles.append(tile)
        for tile, item in zip(self._tiles, palette):
            tile.set_item(item)

    def _tile_clicked(self, index: int, tile: ColorBoxTile):
        # The current palette is regenerated so the click always copies the
        # latest displayed color.
        palette = self.generator.generate_palette()
        if 0 <= index < len(palette):
            item = palette[index]
            self.copy_to_clipboard(
                item["hex"], f"Copied {item['hex']} ({item['stepLabel']})"
            )

    def _toggle_lock(self, index: int):
        palette = self.generator.generate_palette()
        if 0 <= index < len(palette):
            self.generator.toggle_lock(index, palette[index])
            self.render_all()

    def _render_proportions(self, palette, preserve_index: int):
        if len(self._fields) != len(palette):
            while self.proportion_grid.count():
                item = self.proportion_grid.takeAt(0)
                widget = item.widget()
                if widget is not None:
                    widget.deleteLater()
            self._fields = []
            for index in range(len(palette)):
                field = ProportionField(index)
                field.valueChanged.connect(self._on_proportion_slider)
                self._fields.append(field)
        for index, (field, item) in enumerate(zip(self._fields, palette)):
            field.set_item(item, preserve_value=(index == preserve_index))

    # -------------------------------------------------------------- events
    def _on_wheel_type_changed(self, value: str):
        self.generator.wheel_type = value
        self.canvas.rebuild_ring()
        self.render_all()

    def _on_space_changed(self, value: str):
        self.generator.color_space = value
        self.canvas.rebuild_ring()
        self.render_all()

    def _on_harmony_changed(self, _index):
        mode = self.harmony_select.currentData()
        if not mode:
            return
        self.generator.set_mode(mode)
        self.update_spread_visibility()
        self.render_all()
        self._persist_proportions()

    def _on_tone_changed(self, value: int):
        self.generator.tone_shift = int(value)
        text = format_tone_label(self.generator.tone_shift)
        if text != self._last_tone_text:
            self._last_tone_text = text
            self.tone_value.setText(text)
        self._schedule_render()

    def reset_tone(self):
        self.generator.tone_shift = DEFAULTS["toneShift"]
        self.render_all()
        self.show_toast("Tone step reset to Base")

    def _on_spread_changed(self, value: int):
        self.generator.spread = int(value)
        self.update_spread_visibility()
        self._schedule_render()

    def reset_spread(self):
        self.generator.spread = DEFAULT_SPREAD
        self.spread_slider.blockSignals(True)
        self.spread_slider.setValue(DEFAULT_SPREAD)
        self.spread_slider.blockSignals(False)
        self.update_spread_visibility()
        self.render_all()
        self.show_toast("Harmony spread reset to 30 deg")

    def reset_all(self):
        self.generator.reset_defaults()
        self.harmony_select.blockSignals(True)
        self.harmony_select.setCurrentIndex(self.harmony_select.findData(DEFAULTS["mode"]))
        self.harmony_select.blockSignals(False)
        self.spread_slider.blockSignals(True)
        self.spread_slider.setValue(DEFAULTS["spread"])
        self.spread_slider.blockSignals(False)
        self.tone_slider.blockSignals(True)
        self.tone_slider.setValue(DEFAULTS["toneShift"])
        self.tone_slider.blockSignals(False)
        self.style_select.blockSignals(True)
        self.style_select.setCurrentIndex(self.style_select.findData("anime"))
        self.style_select.blockSignals(False)
        self.generator.ensure_proportions(
            self.generator.mode_offset_count(), force_style_defaults=True
        )
        self._persist_proportions()
        self.update_spread_visibility()
        self.render_all()
        self.show_toast("All settings reset to default")

    def apply_hex_from_input(self):
        rgb = hex_to_rgb(self.hex_input.text())
        if rgb is None:
            self.show_toast("Enter a valid 6-digit Hex code (e.g. #3B82F6)")
            return
        self.generator.apply_hex(rgb)
        self.render_all()
        self.show_toast("Base color updated to " + rgb_to_hex(*rgb))

    def randomize_harmony(self):
        locked = self.generator.locked_colors
        if locked:
            total = self.generator.mode_offset_count()
            if total > 0 and all(i in locked for i in range(total)):
                self.show_toast("All colors are locked. Unlock one to randomize.")
                return
        self.generator.wheel_hue = float(random.randrange(0, 360))
        self.generator.s = 0.55 + random.random() * 0.4
        self.generator.v = 0.65 + random.random() * 0.32
        self.render_all()

    def _on_style_changed(self, _index):
        style = self.style_select.currentData()
        if not style:
            return
        self.generator.set_style(style)
        self._persist_proportions()
        self.render_all()

    def reset_proportions(self):
        self.generator.ensure_proportions(
            self.generator.mode_offset_count(), force_style_defaults=True
        )
        self._persist_proportions()
        self.render_all()
        label = STYLE_PROFILES[self.generator.proportion_style]["label"]
        self.show_toast("Palette proportions reset for " + label)

    def _on_proportion_slider(self, index: int, value: int):
        self.generator.redistribute_proportion(index, value)
        self._persist_proportions()
        self._schedule_render(index)

    def _on_focus_changed(self, _old, new):
        app = QApplication.instance()
        if app is None or not hasattr(self, "_space_shortcut"):
            return
        blocked = isinstance(
            new,
            (QLineEdit, QComboBox, QAbstractSlider, QAbstractSpinBox,
             QAbstractButton, QAbstractItemView, QTextEdit, QPlainTextEdit),
        )
        self._space_shortcut.setEnabled(not blocked)

    # ------------------------------------------------------------- export
    def show_toast(self, message: str):
        self.toast.setText(message)
        self.toast.adjustSize()
        self._position_toast()
        self.toast.show()
        self.toast.raise_()
        self._toast_timer.start(2200)

    def _hide_toast(self):
        self.toast.hide()

    def copy_to_clipboard(self, text: str, message: str = "Copied!"):
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(text)
        self.show_toast(message or "Copied!")

    def copy_css(self):
        palette = self.generator.generate_palette()
        self.copy_to_clipboard(
            build_css_content(self.generator, palette),
            "Copied CSS Variables to clipboard!",
        )

    def copy_json(self):
        palette = self.generator.generate_palette()
        payload = build_json_payload(self.generator, palette)
        self.copy_to_clipboard(
            json.dumps(payload, indent=2),
            "Copied JSON palette to clipboard!",
        )

    def download_gpl(self):
        palette = self.generator.generate_palette()
        filename = f"chromacraft-{self.generator.mode}.gpl"
        path, _ = QFileDialog.getSaveFileName(
            self, "Download GIMP/Krita (.gpl)", str(Path.home() / filename), "GIMP Palette (*.gpl)"
        )
        if not path:
            return
        if not path.lower().endswith(".gpl"):
            path += ".gpl"
        try:
            Path(path).write_text(build_gpl_content(self.generator, palette), encoding="utf-8")
            self.show_toast("Downloaded .gpl palette file!")
        except OSError as exc:
            QMessageBox.warning(self, "Download GIMP/Krita (.gpl)", str(exc))

    def export_krita(self):
        palette = self.generator.generate_palette()
        filename = f"krita-{self.generator.mode}-harmony.gpl"
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Krita (.gpl)", str(Path.home() / filename), "GIMP Palette (*.gpl)"
        )
        if not path:
            return
        if not path.lower().endswith(".gpl"):
            path += ".gpl"
        try:
            Path(path).write_text(build_gpl_content(self.generator, palette), encoding="utf-8")
            self.show_toast("Exported Krita-compatible palette (.gpl)!")
        except OSError as exc:
            QMessageBox.warning(self, "Export Krita (.gpl)", str(exc))

    # ------------------------------------------------------------ engine switch
    def open_omnicolor_engine(self):
        try:
            if self._omni_window is not None:
                self._omni_window.showNormal()
                self._omni_window.raise_()
                self._omni_window.activateWindow()
                return
            from .omnicolor_window import OmniColorStudioWindow

            geo = self.geometry()
            window = OmniColorStudioWindow()
            self._omni_window = window
            window.destroyed.connect(self._omni_window_destroyed)
            window.switchRequested.connect(lambda: self._return_from_omnicolor(window))
            window.setGeometry(geo)
            self.hide()
            window.show()
            window.raise_()
            window.activateWindow()
        except Exception as exc:
            QMessageBox.warning(self, "OmniColor", f"Could not open the OmniColor engine: {exc}")

    def _omni_window_destroyed(self, *_args):
        self._omni_window = None

    def _return_from_omnicolor(self, window):
        geo = window.geometry()
        self.setGeometry(geo)
        self.showNormal()
        self.raise_()
        self.activateWindow()
        if self._omni_window is window:
            self._omni_window = None
        try:
            window.close()
        except Exception:
            pass

    def add_as_layer(self):
        from .canvas_layer import add_palette_layer, chromacraft_groups

        palette = self.generator.generate_palette()
        groups = chromacraft_groups(palette)
        cursor = getattr(getattr(Qt, "CursorShape", Qt), "WaitCursor")
        QApplication.setOverrideCursor(cursor)
        try:
            ok, result = add_palette_layer("ChromaCraft", groups)
        finally:
            QApplication.restoreOverrideCursor()
        if ok:
            self.show_toast(f"Added colors to a new layer: {result}")
        else:
            QMessageBox.warning(self, "Add as Layer", str(result))

    # ------------------------------------------------------------- saved
    def render_saved_palettes(self):
        self._saved_entries = self.storage.load_saved_palettes()
        self.saved_count.setText(f"{len(self._saved_entries)} saved")
        while self.saved_layout.count():
            item = self.saved_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        if not self._saved_entries:
            hint = QLabel('No saved palettes yet. Click "Save Palette" above to bookmark one.')
            hint.setStyleSheet("font-size: 12px; color: #9ca3af; padding: 6px 0;")
            self.saved_layout.addWidget(hint)
            return
        for idx, entry in enumerate(self._saved_entries):
            row = QFrame()
            row.setProperty("cc", "subcard")
            row.setStyleSheet(
                "QFrame { background: #121419; border: 1px solid #2a2f3a; border-radius: 8px; }"
            )
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(10, 8, 10, 8)
            row_layout.setSpacing(10)
            strip = SavedSwatchStrip(entry.get("colors") or [])
            strip.clicked.connect(lambda i=idx: self._load_saved(i))
            row_layout.addWidget(strip, 1)
            delete_btn = self._make_button("X", "btnSm")
            delete_btn.setToolTip("Delete saved palette")
            delete_btn.clicked.connect(lambda _checked=False, i=idx: self._delete_saved(i))
            row_layout.addWidget(delete_btn)
            self.saved_layout.addWidget(row)

    def save_palette(self):
        palette = self.generator.generate_palette()
        items = self.storage.load_saved_palettes()
        items.insert(0, self.generator.snapshot_for_save(palette))
        if self.storage.save_saved_palettes(items[:20]):
            self.render_saved_palettes()
            self.show_toast("Saved palette to ChromaCraft storage!")
        else:
            self.show_toast("Could not save palette: %s"
                            % (self.storage.last_error or "write failed"))

    def _load_saved(self, index: int):
        items = self.storage.load_saved_palettes()
        if not (0 <= index < len(items)):
            return
        entry = items[index]
        if not self.generator.load_snapshot(entry):
            self.show_toast("This saved palette is damaged and was not loaded.")
            return
        self.harmony_select.blockSignals(True)
        self.harmony_select.setCurrentIndex(self.harmony_select.findData(self.generator.mode))
        self.harmony_select.blockSignals(False)
        self.spread_slider.blockSignals(True)
        self.spread_slider.setValue(int(self.generator.spread))
        self.spread_slider.blockSignals(False)
        self.style_select.blockSignals(True)
        self.style_select.setCurrentIndex(self.style_select.findData(self.generator.proportion_style))
        self.style_select.blockSignals(False)
        self._persist_proportions()
        self.update_spread_visibility()
        self.render_all()
        self.show_toast("Loaded saved palette!")

    def _delete_saved(self, index: int):
        items = self.storage.load_saved_palettes()
        if 0 <= index < len(items):
            del items[index]
            if not self.storage.save_saved_palettes(items):
                self.show_toast("Could not delete saved palette: %s"
                                % (self.storage.last_error or "write failed"))
                return
        self.render_saved_palettes()

    def closeEvent(self, event):
        omni = getattr(self, "_omni_window", None)
        if omni is not None:
            self._omni_window = None
            try:
                omni.close()
            except Exception:
                pass
        try:
            self._toast_timer.stop()
        except Exception:
            pass
        try:
            app = QApplication.instance()
            if app is not None:
                app.focusChanged.disconnect(self._on_focus_changed)
        except Exception:
            pass
        super().closeEvent(event)


# ---------------------------------------------------------------------------
# Window controller
# ---------------------------------------------------------------------------

_controller = None


class ChromaCraftController:
    def __init__(self):
        self.window: typing.Optional[ChromaCraftWindow] = None

    def open(self):
        if self.window is not None:
            try:
                omni = getattr(self.window, "_omni_window", None)
                if omni is not None:
                    self.window._omni_window = None
                    try:
                        omni.close()
                    except Exception:
                        pass
                self.window.showNormal()
                self.window.raise_()
                self.window.activateWindow()
                return self.window
            except Exception:
                self.window = None
        window = ChromaCraftWindow()
        window.destroyed.connect(self._window_destroyed)
        self.window = window
        window.show()
        window.raise_()
        window.activateWindow()
        return window

    def _window_destroyed(self, *_args):
        self.window = None


def get_controller() -> ChromaCraftController:
    global _controller
    if _controller is None:
        _controller = ChromaCraftController()
    return _controller


def open_chromacraft():
    return get_controller().open()
