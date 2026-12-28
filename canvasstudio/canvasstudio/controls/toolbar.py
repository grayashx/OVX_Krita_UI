"""Six icon-only controls; brush/eraser is one state-synced control.

Every button uses a real Krita icon: a native tool icon read from the live
toolbox, the icon Krita gives the docker it opens, or an SVG from the icon
theme Krita is running. The docker panels it opens are pinned: no title bar,
no dragging, opened and closed only by their own button.
"""

try:
    from PyQt6.QtCore import Qt, QSize, QPoint, QRect, QTimer, QEvent
    from PyQt6.QtGui import QIcon
    from PyQt6.QtWidgets import QToolButton, QApplication
except ImportError:  # Krita 5
    from PyQt5.QtCore import Qt, QSize, QPoint, QRect, QTimer, QEvent
    from PyQt5.QtGui import QIcon
    from PyQt5.QtWidgets import QToolButton, QApplication

from ..core import bridge, dockers, icons, appearance, bar_settings, preset_edit
from ..core.log import log
from ..core.surface import FloatingSurface
from ..style import STYLE
from ..toolbox import inventory

from krita import Krita

_LEFT = getattr(Qt, "MouseButton", Qt).LeftButton
LASSO_PRESET = "lassofill"

BUTTON = 32
ICON = 20
# One floating panel per role; the linked dockers inside it are tabs, the
# same way Krita tabs linked dockers in its own dock area.
GROUPS = {
    "brush": ("presets",),
    "color": ("wide_gamut", "palette"),
    "layers": ("layers",),
}

_CONTROL_TOKENS = {
    "brush": ("brush", "paint", "draw", "pencil", "pen", "preset",
              "airbrush", "sketch", "bristle"),
    "color": ("color", "colour", "picker", "palette", "gamut", "swatch",
              "foreground", "background", "selector"),
    "layers": ("layer", "stack", "group", "flatten", "transparency"),
    "fill": ("fill", "bucket", "gradient", "enclose", "patch", "colorize",
             "sampler"),
    "transform": ("transform", "crop", "move", "scale", "rotate", "mirror",
                  "warp", "perspective", "shear", "deform"),
    "reference": ("reference", "image", "insert", "picture", "photo",
                  "import", "gallery"),
    "mode": ("brush", "paint", "draw", "pencil", "pen", "preset"),
    "mode_eraser": ("eraser", "erase", "rubber"),
    "lasso": ("lasso", "select", "selection", "outline", "fill", "erase"),
}


class MainControls(FloatingSurface):
    kind = "controls"
    icon_tint = True

    def __init__(self, parent, toolbox, reference_board=None,
                 defer_moves=False):
        super().__init__(parent, horizontal=True)
        self.setStyleSheet(STYLE)
        self.toolbox = toolbox
        self.reference_board = reference_board
        self.panels = {}          # role -> [DockerPanel]
        self._brush_icon = None
        self._eraser_icon = None
        self._brush_source = "none"
        self._eraser_source = "none"
        self._default_icons = {}
        self._default_sources = {}
        self._icon_overrides = bar_settings.load_overrides(self.kind)
        self._borrowed = {}
        self._borrowed_edit = {}
        self._moved_out = set()
        self._moved_out_icons = set()
        self._mode_key = "mode"
        self.peer = toolbox
        if toolbox is not None:
            toolbox.peer = self
        self.edit = bar_settings.EditMode(self, "controls")
        self._sync_timer = QTimer(self)
        self._sync_timer.setInterval(300)
        self._sync_timer.timeout.connect(self._sync)
        self._build()
        if self.toolbox is not None and not defer_moves:
            bar_settings.apply_moves(self.toolbox, self)
        self._sync_timer.start()
        # An open panel closes again as soon as the click lands elsewhere.
        self._ensure_app_filter()

    def _ensure_app_filter(self):
        """Keep this filter first in line for application-wide clicks."""
        app = QApplication.instance()
        if app is None:
            return
        self._app = app
        # Installing again moves the filter to the front, ahead of Krita's
        # own application filters that may consume the press event.
        app.installEventFilter(self)

    # --------------------------------------------------------------- buttons
    def _build(self):
        self.buttons = {}
        for key, tip in (("brush", "Brush presets"),
                         ("color", "Colour selectors"),
                         ("layers", "Layers"),
                         ("fill", "Fill tools"),
                         ("transform", "Transform tools"),
                         ("lasso", "Lasso fill / erase"),
                         ("reference", "Reference images"),
                         ("mode", "Brush / eraser")):
            button = QToolButton()
            button.setFixedSize(QSize(BUTTON, BUTTON))
            button.setIconSize(QSize(ICON, ICON))
            button.setAutoRaise(True)
            button.setToolTip(tip)
            button.setProperty("role", key)
            if key in ("mode", "reference", "fill", "transform", "lasso"):
                # setChecked() is silently ignored on a button that is not
                # checkable, which left these toggles with no on/off state.
                button.setCheckable(True)
            button.clicked.connect(lambda _checked=False, role=key: self._clicked(role))
            self.body_layout.addWidget(button)
            self.buttons[key] = button
        self._assign_icons()
        for key, button in self.buttons.items():
            self.edit.register(key, button)
        self.edit.load_order()
        self._apply_icons()
        self.adjustSize()

    def _assign_icons(self):
        entries = self.toolbox._entries
        native_brush = inventory.tool_icon(entries, "freehand")
        native_eraser = inventory.tool_icon(entries, "eraser")
        if native_brush is not None:
            self._brush_icon = native_brush
            self._brush_source = "toolbox:freehand"
            self._set("brush", native_brush, self._brush_source)
        else:
            icon, source = icons.resolve(
                action_id="KritaShape/KisToolBrush",
                names=("krita_tool_freehand", "draw-brush"))
            self._brush_icon = icon
            self._brush_source = source
            self._set("brush", icon, source)
        if native_eraser is not None:
            self._eraser_icon = native_eraser
            self._eraser_source = "toolbox:eraser"
        else:
            icon, source = icons.resolve(
                action_id="KritaShape/KisToolEraser",
                names=("krita_tool_eraser", "draw-eraser"))
            self._eraser_icon = icon
            self._eraser_source = source
        # The docker's own windowIcon is the generic Krita application icon,
        # so the Color and Layers buttons use real tool / theme icons.
        native_color = inventory.tool_icon(entries, "colorpicker", "color picker")
        if native_color is not None:
            self._set("color", native_color, "toolbox:colorpicker")
        else:
            self._set("color", *icons.resolve(
                names=("color-picker", "color-gradient", "krita_tool_colorpicker",
                       "krita_artistic_color_selector")))
        self._set("layers", *icons.resolve(
            names=("dialog-layers", "view-sidetree", "layer-new",
                   "draw-layer", "krita_layers")))
        self._set("reference", *icons.resolve(
            action_id="KritaReferenceImagesTool",
            names=("krita_tool_reference_images", "insert-image",
                   "draw-image", "image-x-generic")))
        self._set("lasso", *icons.resolve(
            action_id="KritaSelected/KisToolSelectOutline",
            names=("edit-select-lasso", "tool_outline_selection",
                   "krita_tool_select_outline", "draw-eraser")))
        for key in ("fill", "transform"):
            tools = entries.get(key, [])
            icon = inventory.category_icon(tools)
            if icon is not None:
                self._set(key, icon, "toolbox:" + key)
            elif key == "transform":
                self._set(key, *icons.resolve(
                    names=("krita_tool_transform", "transform-crop",
                           "transform")))
            else:
                self._set(key, *icons.resolve(
                    names=("krita_tool_color_fill", "krita_tool_fill",
                           "fill-color", "color-fill")))
        self._default_icons["mode"] = (self._brush_icon if self._brush_icon
                                       is not None else QIcon())
        self._default_sources["mode"] = self._brush_source
        self._default_icons["mode_eraser"] = (self._eraser_icon
                                              if self._eraser_icon is not None
                                              else QIcon())
        self._default_sources["mode_eraser"] = self._eraser_source
        self._set_mode_icon(bridge.eraser_mode() or False)

    def _set(self, key, icon, source="none"):
        self._default_icons[key] = icon if icon is not None else QIcon()
        self._default_sources[key] = source
        self._render_icon(key)

    def _set_mode_icon(self, mode):
        button = self.buttons["mode"]
        self._mode_key = "mode_eraser" if mode else "mode"
        if mode:
            button.setToolTip("Eraser mode — click for brush")
            button.setChecked(True)
        else:
            button.setToolTip("Brush mode — click for eraser")
            button.setChecked(False)
        self._render_icon(self._mode_key)

    # -------------------------------------------------------- bar settings
    def _button_for(self, key):
        entry = self._borrowed.get(key)
        if entry is not None:
            return entry["button"]
        if key in ("mode", "mode_eraser"):
            return self.buttons.get("mode")
        return self.buttons.get(key)

    def _local_key_for(self, origin_kind, origin_key):
        for local_key, entry in self._borrowed.items():
            if (entry["origin"].kind == origin_kind
                    and entry["origin_key"] == origin_key):
                return local_key
        return None

    def icon_keys_for_edit(self, key):
        if key == "mode":
            return ["mode", "mode_eraser"]
        return [key]

    def icon_label(self, key):
        if key in self._borrowed:
            return self._borrowed[key]["label"]
        labels = {
            "brush": "Brush presets",
            "color": "Colour selectors",
            "layers": "Layers",
            "fill": "Fill tools",
            "transform": "Transform tools",
            "lasso": "Lasso fill / erase",
            "reference": "Reference images",
            "mode": "Brush icon",
            "mode_eraser": "Eraser icon",
        }
        return labels.get(key, key)

    def icon_key_available(self, key):
        if key in ("mode", "mode_eraser"):
            return key == getattr(self, "_mode_key", "mode")
        return True

    def _render_icon(self, key):
        bar_settings.render_icon(self, key, self._button_for(key))

    def _apply_icons(self):
        bar_settings.apply_icon_colors(self)

    def reload_appearance(self):
        super().reload_appearance()
        self._apply_icons()
        if self.toolbox is not None and self.toolbox.flyout.isVisible():
            self.toolbox.flyout.reload_appearance()

    def icon_targets(self):
        labels = (("brush", "Brush presets"),
                  ("color", "Colour selectors"),
                  ("layers", "Layers"),
                  ("fill", "Fill tools"),
                  ("transform", "Transform tools"),
                  ("lasso", "Lasso fill / erase"),
                  ("reference", "Reference images"),
                  ("mode", "Brush icon"),
                  ("mode_eraser", "Eraser icon"))
        targets = []
        for key, label in labels:
            if key in self._moved_out_icons:
                continue
            targets.append((key, label, self._button_for(key)))
        for key, entry in self._borrowed.items():
            targets.append((key, entry["label"], entry["button"]))
        return targets

    def default_button_icon(self, key):
        icon = self._default_icons.get(key)
        return icon if icon is not None else QIcon()

    def bar_label(self):
        return "Main controls"

    def icon_tokens(self, key):
        entry = self._borrowed.get(key)
        if entry is not None:
            return entry["origin"].icon_tokens(entry["origin_key"])
        entries = self.toolbox._entries if self.toolbox is not None else {}
        tokens = list(_CONTROL_TOKENS.get(key, ()))
        seeds = []

        def add_group(group):
            for tool in entries.get(group, []):
                if tool.id not in seeds:
                    seeds.append(tool.id)

        if key in ("fill", "transform"):
            add_group(key)
        else:
            wanted = {
                "brush": ("brush", "pencil", "pen", "airbrush"),
                "mode": ("brush", "freehand", "pencil", "pen", "airbrush"),
                "mode_eraser": ("eraser", "erase"),
                "color": ("color", "picker", "palette", "gamut"),
                "layers": ("layer",),
                "lasso": ("lasso", "outline", "select"),
                "reference": ("reference", "image"),
            }.get(key, ())
            if key == "lasso":
                seeds.append("KritaSelected/KisToolSelectOutline")
            for word in wanted:
                for tools in entries.values():
                    for tool in tools:
                        text = (tool.id + " " + tool.label).lower()
                        if word in text and tool.id not in seeds:
                            seeds.append(tool.id)
        if key in ("brush", "mode") and self._brush_source.startswith("action:"):
            seeds.append(self._brush_source.split(":", 1)[1])
        if key == "mode_eraser" and self._eraser_source.startswith("action:"):
            seeds.append(self._eraser_source.split(":", 1)[1])
        return tokens, seeds

    # ---------------------------------------------------------------- actions
    def _clicked(self, role):
        if role not in ("fill", "transform"):
            flyout = getattr(self.toolbox, "flyout", None)
            if flyout is not None and flyout.isVisible():
                flyout.hide()
        if role in GROUPS:
            self._toggle_group(role)
        elif role in ("fill", "transform"):
            self._toggle_tool_group(role)
        elif role == "reference":
            self._toggle_reference()
        elif role == "lasso":
            self._toggle_lasso_list()
        elif role == "mode":
            self._flip_mode()

    def _toggle_lasso_list(self):
        """The Lasso button opens the same flyout as the other tool buttons."""
        if self.toolbox is None:
            return
        button = self.buttons.get("lasso")
        if button is None:
            return
        try:
            surface = button.window()
        except Exception:
            surface = self
        if not isinstance(surface, FloatingSurface):
            surface = self
        self.toolbox.click_lasso(
            button, edge=getattr(surface, "edge", self.edge),
            surface=surface, kind=getattr(surface, "kind", "controls"))

    # -------------------------------------------------------- fill / transform
    def _toggle_tool_group(self, role):
        """Open the moved native tool group beside its button."""
        if role not in GROUPS and role not in ("fill", "transform"):
            return
        if self.toolbox is None:
            return
        button = self.buttons[role]
        try:
            surface = button.window()
        except Exception:
            surface = self
        if not isinstance(surface, FloatingSurface):
            surface = self
        self.toolbox.click_tool_group(
            role, button, getattr(surface, "edge", self.edge),
            surface, getattr(surface, "kind", "controls"))

    # ------------------------------------------------------------- reference
    def _toggle_reference(self):
        board = self.reference_board
        if board is None:
            return
        if board.isVisible():
            board.close()
        else:
            board.present()
            board.raise_()
            board.activateWindow()

    def _sync_reference_button(self):
        board = self.reference_board
        if board is None:
            return
        self.buttons["reference"].setChecked(board.isVisible())

    def _flip_mode(self):
        current = bridge.eraser_mode()
        if current is None:
            self.buttons["mode"].setToolTip("Open a document to switch modes")
            return
        if bridge.set_eraser_mode(not current):
            self._set_mode_icon(not current)

    # ----------------------------------------------------------------- lasso
    @staticmethod
    def _lasso_presets():
        """Every installed copy of the LassoFill brush preset."""
        try:
            resources = Krita.instance().resources("preset")
        except Exception:
            return []
        items = (list(resources.values()) if hasattr(resources, "values")
                 else list(resources))
        found = []
        for item in items:
            try:
                name = (item.name() or "").lower()
                filename = (item.filename() or "").lower()
            except Exception:
                continue
            if (filename in (LASSO_PRESET + ".kpp", LASSO_PRESET)
                    or name == LASSO_PRESET):
                found.append(item)
        return found

    @classmethod
    def _lasso_preset(cls):
        presets = cls._lasso_presets()
        for item in presets:
            try:
                if (item.filename() or "").lower().startswith(LASSO_PRESET):
                    return item
            except Exception:
                continue
        return presets[0] if presets else None

    @classmethod
    def _lasso_state(cls):
        """'fill' or 'erase' when the LassoFill brush is active, else None."""
        view = bridge.view()
        if view is None:
            return None
        try:
            preset = view.currentBrushPreset()
            if preset is None:
                return None
            name = (preset.name() or "").lower()
            filename = (preset.filename() or "").lower()
        except Exception:
            return None
        if not (name == LASSO_PRESET
                or filename in (LASSO_PRESET + ".kpp", LASSO_PRESET)
                or filename.startswith(LASSO_PRESET + ".")):
            return None
        return "erase" if bridge.eraser_mode() else "fill"

    def _leave_lasso(self):
        """Put the brush and eraser state back from before LassoFill."""
        view = bridge.view()
        prior = getattr(self, "_prior_lasso_preset", None)
        if view is not None and prior is not None:
            try:
                view.setCurrentBrushPreset(prior)
            except Exception:
                pass
        prior_eraser = getattr(self, "_prior_lasso_eraser", False)
        bridge.set_eraser_mode(prior_eraser)
        self._prior_lasso_preset = None
        self._prior_lasso_eraser = False

    def _pick_lasso(self, mode):
        """Pick Lasso Fill or Lasso Erase; picking the active one turns it off.

        Both choices activate the LassoFill brush preset. Lasso Fill leaves
        eraser mode off; Lasso Erase turns eraser mode on.
        """
        current = self._lasso_state()
        if current == mode:
            self._leave_lasso()
            self._sync_lasso_button()
            return
        preset = self._lasso_preset()
        view = bridge.view()
        if preset is None or view is None:
            log("lasso pick %s ignored: no LassoFill preset" % mode)
            return
        if current is None:
            try:
                self._prior_lasso_preset = view.currentBrushPreset()
            except Exception:
                self._prior_lasso_preset = None
            self._prior_lasso_eraser = bool(bridge.eraser_mode())
        try:
            bridge.trigger("KritaShape/KisToolBrush")
        except Exception:
            pass
        try:
            view.setCurrentBrushPreset(preset)
        except Exception:
            log("lasso pick %s failed to set the brush preset" % mode)
            return
        bridge.set_eraser_mode(mode == "erase")
        self._sync_lasso_button()

    def _sync_lasso_button(self):
        """Lasso button checked state and tooltip follow the live mode."""
        button = self.buttons.get("lasso")
        if button is None:
            return
        mode = self._lasso_state()
        button.setChecked(mode in ("fill", "erase"))
        if mode == "fill":
            button.setToolTip("Lasso Fill is on \u2014 click for Lasso options")
        elif mode == "erase":
            button.setToolTip("Lasso Erase is on \u2014 click for Lasso options")
        else:
            button.setToolTip("Lasso fill / erase")

    def _anchor_for(self, role):
        button = self.buttons.get(role)
        if button is not None:
            try:
                window = button.window()
                if isinstance(window, FloatingSurface):
                    return window
            except Exception:
                pass
        return self

    def _toggle_group(self, role):
        """Pinned panel: click opens it, the same button closes it."""
        panels = self.panel_for(role)
        if not panels:
            return
        open_now = any(panel.isVisible() for panel in panels)
        self._close_roles(except_role=role)
        if open_now:
            for panel in panels:
                try:
                    panel.close()
                except Exception:
                    pass
            self._prune_panels()
            return
        self._ensure_app_filter()
        anchor = self._anchor_for(role)
        for index, panel in enumerate(panels):
            self._position(panel, index, anchor)
            panel.show()
            panel.raise_()

    def _close_roles(self, except_role=None):
        for role, panels in list(self.panels.items()):
            if role == except_role:
                continue
            for panel in panels:
                try:
                    if panel.isVisible():
                        panel.close()
                except Exception:
                    pass
        self._prune_panels()

    def _prune_panels(self):
        """Drop closed panels and free them; a reopened panel is built fresh."""
        for role, panels in list(self.panels.items()):
            live = []
            for panel in panels:
                if getattr(panel, "dead", False):
                    try:
                        panel.deleteLater()
                    except Exception:
                        pass
                else:
                    live.append(panel)
            if live:
                self.panels[role] = live
            else:
                self.panels.pop(role, None)

    def panel_for(self, role):
        """One panel per role: the linked dockers inside it are its tabs.

        Krita links its own dockers into tab groups; the panel mirrors that
        instead of splitting one role over several floating windows, so
        Wide Gamut Color Selector / Palette arrive as tabs of one panel, in
        Krita's own tab order.
        """
        self._prune_panels()
        live = self.panels.get(role, [])
        if live:
            return live
        qmain = self.parentWidget() or bridge.qwindow()
        found = []
        for found_role in GROUPS[role]:
            for docker in dockers.find(found_role, qmain):
                if not any(docker is item for item in found):
                    found.append(docker)
        if not found:
            return []
        panel = dockers.DockerPanel(qmain, role,
                                    dockers.tab_order(found, qmain))
        panel.setStyleSheet(STYLE)
        if role == "layers":
            # Clipping is one compact button inside the real Layers docker,
            # not a second strip under it.
            from ..layers.clipping import ClippingBar
            clipping = ClippingBar(panel, found)
            panel.extra.append(clipping)
            docker = found[0]
            inner = docker.widget() if hasattr(docker, "widget") else None
            clipping.attach(inner or docker)
        if role == "brush":
            self._attach_preset_editor(panel, found)
            self._attach_new_preset_button(panel, found)
        if role == "color":
            # The Colour panel holds Wide Gamut Color Selector + Palette as
            # tabs. Its tab-bar "+" opens the ChromaCraft window, like the
            # "+" on the Brush Presets tab opens the Brush Editor window.
            from ..core.chromacraft_plus import attach_chromacraft_plus
            attach_chromacraft_plus(panel)
        panel.adjustSize()
        panels = [panel]
        self.panels[role] = panels
        self._position_panels()
        return panels

    def _attach_new_preset_button(self, panel, found):
        """A small plus on the Brush Presets tab to start a new brush."""
        presets_index = 0
        for docker in found:
            try:
                text = ((docker.objectName() or "") + " "
                        + (docker.windowTitle() or "")).lower()
            except Exception:
                continue
            if "preset" in text and "history" not in text:
                index = panel.tabs.indexOf(docker)
                if index >= 0:
                    presets_index = index
                break
        button = QToolButton(panel.tabs)
        button.setObjectName("csNewPreset")
        button.setFixedSize(QSize(24, 22))
        button.setIconSize(QSize(14, 14))
        button.setAutoRaise(True)
        button.setToolTip("New brush preset — opens Krita's Brush Editor")
        icon, _source = icons.resolve(
            names=("list-add", "document-new", "add", "list-add-symbolic"))
        if icon is not None and not icon.isNull():
            button.setIcon(icon)
        else:
            button.setText("+")
        button.clicked.connect(
            lambda _checked=False: preset_edit.open_new_brush_editor())
        corner = getattr(getattr(Qt, "Corner", Qt), "TopRightCorner")
        panel.tabs.setCornerWidget(button, corner)
        panel.new_preset_button = button
        panel.extra.append(button)

        def sync_visible(index):
            try:
                button.setVisible(index == presets_index)
            except Exception:
                pass

        panel.tabs.currentChanged.connect(sync_visible)
        sync_visible(panel.tabs.currentIndex())

    def _attach_preset_editor(self, panel, found):
        """Give every brush preset in Krita's docker an edit and favorite button."""
        from ..core.preset_edit import PresetEditOverlay
        for docker in found:
            try:
                text = ((docker.objectName() or "") + " "
                        + (docker.windowTitle() or "")).lower()
            except Exception:
                continue
            if "preset" not in text or "history" in text:
                continue
            overlay = PresetEditOverlay(docker)
            if overlay.attach():
                panel.extra.append(overlay)
                return

    def _position(self, panel, index=0, anchor=None):
        """Pinned beside the bar, on the side facing the canvas."""
        anchor = anchor or self
        area = anchor.screen_area()
        geo = anchor.frameGeometry()
        panel.adjustSize()
        size = panel.size()
        if anchor.horizontal:
            x = geo.center().x() - size.width() // 2
            y = (geo.top() - size.height() - 8 if anchor.edge == "bottom"
                 else geo.bottom() + 8)
        else:
            x = (geo.left() - size.width() - 8 if anchor.edge == "right"
                 else geo.right() + 8)
            y = geo.center().y() - size.height() // 2
        x += index * 26
        y += index * 26
        x = max(area.left() + 6, min(x, area.right() - size.width() - 6))
        y = max(area.top() + 6, min(y, area.bottom() - size.height() - 6))
        panel.move(QPoint(x, y))

    # --------------------------------------------------- click-away collapse
    @staticmethod
    def _button_held():
        try:
            app = QApplication.instance()
            return bool(app is not None
                        and (app.mouseButtons() & _LEFT))
        except Exception:
            return False

    def eventFilter(self, obj, event):
        if not self.edit.enabled and self.toolbox is not None:
            role = None
            for name in ("fill", "transform", "lasso"):
                if obj is self.buttons.get(name):
                    role = name
                    break
            if role is not None:
                button = self.buttons[role]
                if event.type() == QEvent.Type.Enter:
                    if self._button_held():
                        # A drag (for example a lasso stroke) can make Qt
                        # send Enter to a button under the pointer. Do not
                        # open a hover list while the mouse button is down.
                        return super().eventFilter(obj, event)
                    if (self.toolbox.flyout.isVisible()
                            and self.toolbox.flyout._pinned):
                        return super().eventFilter(obj, event)
                    try:
                        surface = button.window()
                    except Exception:
                        surface = self
                    if not isinstance(surface, FloatingSurface):
                        surface = self
                    if role == "lasso":
                        if self._lasso_state() is None:
                            # No lasso mode is on: hovering lists the two
                            # modes. While one is on, hovering does nothing;
                            # a click on the Lasso icon turns it off.
                            self.toolbox.show_lasso_list(
                                button, edge=getattr(surface, "edge", self.edge),
                                surface=surface,
                                kind=getattr(surface, "kind", "controls"),
                                pinned=False)
                    else:
                        self.toolbox.hover_tool_list(
                            role, button, getattr(surface, "edge", self.edge),
                            surface, getattr(surface, "kind", "controls"))
                elif event.type() == QEvent.Type.Leave:
                    self.toolbox.flyout.dismiss_if_away()
        if event.type() == QEvent.Type.MouseMove:
            flyout = getattr(self.toolbox, "flyout", None) if self.toolbox else None
            if (flyout is not None and flyout.isVisible()
                    and not getattr(flyout, "_pinned", False)):
                flyout.dismiss_if_away()
        if event.type() == QEvent.Type.MouseButtonPress:
            try:
                point = (event.globalPosition().toPoint()
                         if hasattr(event, "globalPosition") else event.globalPos())
            except Exception:
                point = None
            if point is not None:
                if self._open_panels() and not self._keeps_panels(point):
                    self._close_roles()
                flyout = getattr(self.toolbox, "flyout", None) if self.toolbox else None
                if (flyout is not None and flyout.isVisible()
                        and not self._keeps_flyout(point, flyout)):
                    flyout.hide()
        return super().eventFilter(obj, event)

    def _keeps_flyout(self, point, flyout):
        """True when this click belongs to a click-opened tool list."""
        if flyout.frameGeometry().contains(point):
            return True
        owner = getattr(self.toolbox, "_flyout_owner", None)
        if owner is not None:
            try:
                rect = QRect(owner.mapToGlobal(QPoint(0, 0)), owner.size())
                if rect.contains(point):
                    return True
            except Exception:
                pass
        return False

    @staticmethod
    def _popup_blocks_close():
        try:
            popup = QApplication.activePopupWidget()
        except Exception:
            return False
        if popup is None:
            return False
        try:
            if not popup.isVisible():
                return False
            klass = popup.metaObject().className() or ""
        except Exception:
            klass = ""
        if "ToolTip" in klass or "TipLabel" in klass:
            return False
        return True

    def _open_panels(self):
        return [panel for panels in self.panels.values()
                for panel in panels if panel.isVisible()]

    def _keeps_panels(self, point):
        """True when this click belongs to the bar or to an open panel."""
        if self.rect().contains(self.mapFromGlobal(point)):
            return True
        # A menu or dropdown opened from inside a panel is not a click away.
        # Tooltips are popup widgets too, and they must not block closing.
        if self._popup_blocks_close():
            return True
        widget = QApplication.widgetAt(point)
        while widget is not None:
            for panels in self.panels.values():
                for panel in panels:
                    if widget is panel:
                        return True
            widget = widget.parentWidget()
        for panel in self._open_panels():
            if panel.frameGeometry().contains(point):
                return True
        return False

    def _position_panels(self):
        for role, panels in list(getattr(self, "panels", {}).items()):
            anchor = self._anchor_for(role)
            for index, panel in enumerate(panels):
                if panel.isVisible():
                    self._position(panel, index, anchor)

    def on_moved(self):
        # Pinned panels are not draggable, so they follow their bar instead.
        self._position_panels()

    def _show_panel(self, panel, index=0):
        self._position(panel, index)
        panel.show()
        panel.raise_()

    # ------------------------------------------------------------------- sync
    def _sync(self):
        mode = bridge.eraser_mode()
        self.buttons["mode"].setEnabled(mode is not None)
        if mode is not None and mode != self.buttons["mode"].isChecked():
            self._set_mode_icon(mode)
        self._sync_reference_button()
        self._sync_lasso_button()
        for key in ("fill", "transform"):
            tools = self.toolbox._entries.get(key, []) if self.toolbox else []
            self.buttons[key].setChecked(any(tool.checked() for tool in tools))

    def default_position(self):
        area = self.screen_area()
        return QPoint(area.right() - 240, area.top() + 24)

    def set_orientation(self, horizontal):
        super().set_orientation(horizontal)
        bar_settings.sync_history_direction(self)

    def present(self):
        super().present()
        self.edge = self.edge or "top"
        self.set_orientation(self.edge in ("top", "bottom"))
        self.apply_edge()
        self._ensure_app_filter()

    def close(self):
        app = getattr(self, "_app", None)
        if app is not None:
            app.removeEventFilter(self)
            self._app = None
        for panels in list(self.panels.values()):
            for panel in panels:
                try:
                    panel.close()
                except Exception:
                    pass
        self._prune_panels()
        self.panels = {}
        super().close()
