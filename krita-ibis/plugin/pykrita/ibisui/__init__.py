"""ibisui — the compact ibisPaint-style workspace for Krita.

Layout
  top strip       Undo · Redo · Quick Settings · Selection · Stabilizer ·
                  Shape · Ruler · Reference Image
  canvas          the real Krita view, framed by the two strips
  bottom strip    Tool Switcher · Brush · Eraser · size disc · colour ·
                  move · layers (count) · back · zoom

Every panel is a floating window opened from its strip icon. Brush, Brush
Customization, Quick Adjustment, Colour, Layers and the Tool Switcher are
separate draggable, resizable panels whose position and size persist in
kritarc and are clamped to the screen on restore.

Nothing here re-implements Krita: controls call verified actions or the public
Python API, and a control whose feature this build does not expose is disabled
with the reason in its tooltip.
"""

from krita import (Krita, DockWidget, DockWidgetFactory, DockWidgetFactoryBase,
                   Extension)

try:  # Krita 6 (Qt 6)
    from PyQt6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QToolButton,
                                 QLabel, QSizePolicy, QToolBar, QStatusBar,
                                 QApplication)
    from PyQt6.QtCore import Qt, QSize, QTimer, QEvent, QObject
except ImportError:  # Krita 5 (Qt 5)
    from PyQt5.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QToolButton,
                                 QLabel, QSizePolicy, QToolBar, QStatusBar,
                                 QApplication)
    from PyQt5.QtCore import Qt, QSize, QTimer, QEvent, QObject

from . import icons, kapi
from .style import STYLE, STRIP_TOP, STRIP_BOTTOM, TEXT
from .floating import PanelHost
from .brush import BrushPanel, BrushSettingsPanel
from .quickbar import QuickBar
from .color import ColorPanel
from .layers import LayersPanel
from .tools import ToolPanel
from .settings import (QuickSettingsPanel, GridPanel, ManuscriptPanel,
                       SelectionPanel, StabilizerPanel, ShapePanel, RulerPanel,
                       ReferencePanel)

TOP_H = 44
BOTTOM_H = 52


def _enum(holder, name):
    return getattr(holder, name)


def _dock_position(name):
    base = DockWidgetFactoryBase
    holder = getattr(base, "DockPosition", base)
    return getattr(holder, name)


def _left_area():
    return getattr(getattr(Qt, "DockWidgetArea", Qt), "LeftDockWidgetArea")


def _bottom_area():
    return getattr(getattr(Qt, "DockWidgetArea", Qt), "BottomDockWidgetArea")


def _top_area():
    return getattr(getattr(Qt, "DockWidgetArea", Qt), "TopDockWidgetArea")


HOST = PanelHost()
HOST.register("brush", lambda: BrushPanel(HOST,
                                          BrushSettingsPanel(HOST)))
HOST.register("brush_settings", lambda: BrushSettingsPanel(HOST))
HOST.register("quickbar", lambda: QuickBar(HOST))
HOST.register("color", lambda: ColorPanel(HOST))
HOST.register("layers", lambda: LayersPanel(HOST))
HOST.register("tools", lambda: ToolPanel(HOST))
HOST.register("quick", lambda: QuickSettingsPanel(HOST))
HOST.register("grid", lambda: GridPanel(HOST))
HOST.register("manuscript", lambda: ManuscriptPanel(HOST))
HOST.register("selection", lambda: SelectionPanel(HOST))
HOST.register("stabilizer", lambda: StabilizerPanel(HOST))
HOST.register("shape", lambda: ShapePanel(HOST))
HOST.register("ruler", lambda: RulerPanel(HOST))
HOST.register("reference", lambda: ReferencePanel(HOST))


# Krita dockers the compact workspace replaces; they stay hidden so the canvas
# is not squeezed by a permanent toolbox or docker column.
KRITA_DOCKERS = (
    "ToolBox", "sharedtooldocker", "KisLayerBox", "PresetDocker",
    "PresetHistory", "SpecificColorSelector", "ColorSelectorNg",
    "ArtisticColorSelector", "SmallColorSelector", "WideGamutColorSelector",
    "KisReferenceImagesDocker", "digitalmixerbox", "CompositionDocker",
    "KisGridDocker", "PaletteDocker", "KisPaintopBox", "AdvancedColorSelector",
)
IBIS_DOCKERS = ("ibisTopStrip", "ibisBottomStrip")


def _find_docker(name):
    for docker in Krita.instance().dockers():
        if docker is None:
            continue
        try:
            if docker.objectName() == name:
                return docker
        except Exception:
            continue
    return None


def _set_dockers_visible(names, visible):
    for name in names:
        docker = _find_docker(name)
        if docker is not None:
            docker.setVisible(visible)


def _all_qt_windows():
    out = []
    for window in Krita.instance().windows():
        try:
            qwindow = window.qwindow()
        except Exception:
            continue
        if qwindow is not None:
            out.append(qwindow)
    return out


def _action(action_id):
    return kapi.action(action_id)


class _Strip(QWidget):
    """Base for the two strips: a row of icon buttons on a flat bar."""

    def __init__(self, background):
        super().__init__()
        self.setStyleSheet(STYLE + "QWidget#strip{background:%s;}" % background)
        self.setObjectName("strip")
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(9, 4, 9, 4)
        self.row.setSpacing(4)

    def icon_button(self, glyph, tooltip, handler, size=34, checkable=False,
                    name="ibisIcon"):
        btn = QToolButton()
        btn.setObjectName(name)
        btn.setIcon(icons.icon(glyph, 19, TEXT))
        btn.setIconSize(QSize(19, 19))
        btn.setFixedSize(QSize(size, size))
        btn.setToolTip(tooltip)
        btn.setCheckable(checkable)
        btn.clicked.connect(handler)
        self.row.addWidget(btn)
        return btn


class TopStrip(DockWidget):
    def __init__(self):
        global _TOP_STRIP
        super().__init__()
        _TOP_STRIP = self
        self.setWindowTitle("Ibis Top Strip")
        self.setMinimumHeight(TOP_H)
        self.setMaximumHeight(TOP_H)

        root = QWidget()
        root.setStyleSheet(STYLE + "QWidget#strip{background:%s;}" % STRIP_TOP)
        root.setObjectName("strip")
        row = QHBoxLayout(root)
        row.setContentsMargins(9, 4, 9, 4)
        row.setSpacing(5)

        undo = self._round(row, "undo", "Undo")
        undo.clicked.connect(lambda: kapi.trigger("edit_undo"))
        redo = self._round(row, "redo", "Redo")
        redo.clicked.connect(lambda: kapi.trigger("edit_redo"))

        separator = QWidget()
        separator.setFixedSize(QSize(1, 24))
        separator.setStyleSheet("background:rgba(70,74,78,0.55);")
        row.addWidget(separator)

        for glyph, tooltip, panel_id in (
                ("settings", "Quick Settings", "quick"),
                ("selection", "Selection", "selection"),
                ("stabilizer", "Stabilizer", "stabilizer"),
                ("shape", "Shape Tool", "shape"),
                ("ruler", "Ruler", "ruler"),
                ("reference", "Reference Image", "reference")):
            btn = self._round(row, glyph, tooltip)
            btn.clicked.connect(
                lambda _=False, p=panel_id: HOST.toggle(p))

        row.addStretch(1)

        self.context = QLabel("")
        self.context.setObjectName("ibisEyebrow")
        self.context.setStyleSheet("color:#4a4e52;")
        row.addWidget(self.context)
        self.setWidget(root)

    def _round(self, row, glyph, tooltip):
        btn = QToolButton()
        btn.setObjectName("ibisRound")
        btn.setIcon(icons.icon(glyph, 18, "#ffffff"))
        btn.setIconSize(QSize(18, 18))
        btn.setFixedSize(QSize(34, 34))
        btn.setToolTip(tooltip)
        row.addWidget(btn)
        return btn

    def refresh(self):
        tool = _active_tool_name()
        brush = kapi.preset_name()
        self.context.setText("%s \u00b7 %s" % (tool, brush) if brush else tool)

    def canvasChanged(self, canvas):
        pass


TOOL_NAMES = [
    ("KritaShape/KisToolBrush", "Brush"),
    ("KritaShape/KisToolLine", "Pen"),
    ("KritaFill/KisToolFill", "Bucket"),
    ("KritaShape/KisToolText", "Text"),
    ("KisToolTransform", "Transform"),
    ("KritaShape/KisToolRectangle", "Shape"),
    ("KritaShape/KisToolEllipse", "Ellipse"),
    ("KisToolSelectOutline", "Lasso"),
    ("KisToolSelectContiguous", "Wand"),
    ("KritaSelected/KisToolColorSampler", "Eyedropper"),
    ("KritaSmudgeBrush/KisToolSmudge", "Smudge"),
]


def _active_tool_name():
    if kapi.eraser_mode() is True:
        return "Eraser"
    for action_id, label in TOOL_NAMES:
        act = kapi.action(action_id)
        if act is None:
            continue
        try:
            if act.isChecked():
                return label
        except Exception:
            continue
    return ""


class BottomStrip(DockWidget):
    def __init__(self):
        global _BOTTOM_STRIP
        super().__init__()
        _BOTTOM_STRIP = self
        self.setWindowTitle("Ibis Bottom Strip")
        self.setMinimumHeight(BOTTOM_H)
        self.setMaximumHeight(BOTTOM_H)

        root = QWidget()
        root.setStyleSheet(STYLE + "QWidget#strip{background:%s;}" % STRIP_BOTTOM)
        root.setObjectName("strip")
        row = QHBoxLayout(root)
        row.setContentsMargins(9, 4, 9, 4)
        # Evenly spaced group, centred in the strip; the zoom controls close it.
        row.setSpacing(9)
        row.addStretch(1)

        self.tools_btn = self._icon(row, "tools", "Tool Switcher")
        self.tools_btn.clicked.connect(lambda: HOST.toggle("tools"))

        self.brush_btn = self._icon(row, "brush", "Brush")
        self.brush_btn.clicked.connect(lambda: HOST.toggle("brush"))

        # One brush/eraser switch: its icon follows the mode, like ibisPaint.
        self._erasing = False
        self._eraser_token = 0
        self.eraser_btn = self._icon(row, "brush", "Click for the eraser")
        self.eraser_btn.setCheckable(True)
        self.eraser_btn.clicked.connect(self._flip_eraser)

        self.color_btn = self._icon(row, "color", "Color")
        self.color_btn.clicked.connect(lambda: HOST.toggle("color"))

        self.move_btn = self._icon(row, "down", "Move layer down")
        self.move_btn.clicked.connect(lambda: kapi.trigger("move_layer_down"))

        self.layers_btn = self._icon(row, "layers", "Layers")
        self.layers_btn.clicked.connect(lambda: HOST.toggle("layers"))
        self.layer_badge = QLabel("0", self.layers_btn)
        self.layer_badge.setObjectName("ibisBadge")
        self.layer_badge.setAlignment(
            getattr(Qt, "AlignmentFlag", Qt).AlignCenter)
        self.layer_badge.setFixedSize(QSize(16, 13))
        self.layer_badge.move(27, 2)

        self.back_btn = self._icon(row, "back", "Close the image")
        self.back_btn.clicked.connect(lambda: kapi.trigger("file_close"))

        self.zoom_out = self._icon(row, "minus", "Zoom out")
        self.zoom_out.clicked.connect(
            lambda: kapi.trigger_first(["view_zoom_out", "zoom_out"]))
        self.zoom_value = QLabel("")
        self.zoom_value.setObjectName("ibisMuted")
        self.zoom_value.setFixedWidth(40)
        self.zoom_value.setAlignment(
            getattr(Qt, "AlignmentFlag", Qt).AlignCenter)
        self.zoom_value.hide()  # until a view can report its zoom
        row.addWidget(self.zoom_value)
        self.zoom_in = self._icon(row, "plus", "Zoom in")
        self.zoom_in.clicked.connect(
            lambda: kapi.trigger_first(["view_zoom_in", "zoom_in"]))

        row.addStretch(1)
        self.setWidget(root)

    def _icon(self, row, glyph, tooltip):
        btn = QToolButton()
        btn.setObjectName("ibisFlat")
        btn.setIcon(icons.icon(glyph, 22, "#ffffff"))
        btn.setIconSize(QSize(22, 22))
        btn.setFixedSize(QSize(43, 43))
        btn.setToolTip(tooltip)
        row.addWidget(btn)
        return btn

    def _flip_eraser(self):
        # The switch follows its own state, not a read-back: without a document
        # Krita reports "not erasing" for every tool, which used to make every
        # second click set eraser mode again.
        erasing = not self._erasing
        self._eraser_token += 1
        self._sync_eraser(erasing)
        kapi.select_brush_tool()
        kapi.set_eraser_mode(erasing)
        token = self._eraser_token
        # Krita's tool can still be switching when the flag is set, and then it
        # drops it; re-apply until the view agrees.
        for delay in (90, 260, 600):
            QTimer.singleShot(
                delay, lambda e=erasing, t=token: self._enforce_eraser(e, t))

    def _enforce_eraser(self, erasing, token):
        if token != getattr(self, "_eraser_token", 0):
            return
        actual = kapi.eraser_mode()
        if actual is None or actual == erasing:
            return
        kapi.select_brush_tool()
        if kapi.set_eraser_mode(erasing):
            self._sync_eraser(erasing)

    def _sync_eraser(self, erasing):
        self._erasing = bool(erasing)
        self.eraser_btn.setIcon(icons.icon("eraser" if erasing else "brush",
                                          22, "#ffffff"))
        self.eraser_btn.setChecked(bool(erasing))
        self.eraser_btn.setToolTip("Eraser mode \u2014 click for the brush"
                                   if erasing else
                                   "Brush mode \u2014 click for the eraser")

    def canvasChanged(self, canvas):
        pass

    def refresh(self):
        self.layer_badge.setText(str(kapi.layer_count()))
        self.color_btn.setIcon(icons.color_icon(kapi.fg_color().name(), 22))
        self._update_zoom()
        erasing = kapi.eraser_mode()
        if erasing is not None and erasing != self._erasing:
            self._eraser_token += 1
            self._sync_eraser(erasing)

    def _zoom_available(self):
        available = (kapi.has_action("view_zoom_in") or
                     kapi.has_action("zoom_in"))
        self.zoom_in.setEnabled(available)
        self.zoom_out.setEnabled(available)
        if not available:
            reason = "Zoom actions are not exposed by this build"
            self.zoom_in.setToolTip(reason)
            self.zoom_out.setToolTip(reason)

    def _update_zoom(self):
        """The canvas' real zoom; libkis reports 1.0 for 100%."""
        zoom = 0.0
        try:
            zoom = float(kapi.view().canvas().zoomLevel())
        except Exception:
            zoom = 0.0
        if zoom <= 0:
            self.zoom_value.setVisible(False)
            return
        self.zoom_value.setText("%d%%" % round(zoom * 100))
        self.zoom_value.setVisible(True)


_TOP_STRIP = None
_BOTTOM_STRIP = None


def _show_quickbar():
    """The size/opacity card is always there, above the bottom strip."""
    try:
        if not _MODE.enabled:
            return
    except NameError:
        return
    panel = HOST.get("quickbar")
    if panel is not None and not panel.isVisible():
        panel.show_panel()


# ------------------------------------------------------------ chrome / layout
CHROME_ACTIONS = ("showStatusBar",)


def _show_krita_chrome(qwin, visible):
    """Krita's dockers, toolbars and status bar are replaced by the strips, so
    ibis mode hides them. Toolbars are removed from the window because Krita
    shows them again on the next layout change when merely hidden."""
    for action_id in CHROME_ACTIONS:
        act = _action(action_id)
        if act is not None:
            try:
                act.setChecked(visible)
            except Exception:
                pass
    _set_dockers_visible(KRITA_DOCKERS, visible)
    if qwin is None:
        return
    if not visible:
        for toolbar in qwin.findChildren(QToolBar):
            qwin.removeToolBar(toolbar)
    for status in qwin.findChildren(QStatusBar):
        status.setVisible(visible)


def _arrange_strips(qwin):
    if qwin is None:
        return
    top = _real_docker(qwin, "ibisTopStrip")
    bottom = _real_docker(qwin, "ibisBottomStrip")
    if top is not None:
        qwin.addDockWidget(_top_area(), top)
        top.setMinimumHeight(TOP_H)
        top.setMaximumHeight(TOP_H)
        _drop_title_bar(top)
    if bottom is not None:
        qwin.addDockWidget(_bottom_area(), bottom)
        bottom.setMinimumHeight(BOTTOM_H)
        bottom.setMaximumHeight(BOTTOM_H)
        _drop_title_bar(bottom)


def _real_docker(qwin, name):
    for widget in qwin.findChildren(QWidget):
        try:
            if widget.objectName() == name:
                return widget
        except Exception:
            continue
    return None


def _drop_title_bar(widget):
    current = widget.titleBarWidget()
    if current is not None and current.objectName() == "ibisEmptyTitleBar":
        return
    empty = QWidget(widget)
    empty.setObjectName("ibisEmptyTitleBar")
    empty.setFixedHeight(0)
    widget.setTitleBarWidget(empty)


def _clamp_window(qwin):
    try:
        screen = qwin.screen()
        if screen is None:
            return
        area = screen.availableGeometry()
        geometry = qwin.geometry()
        width = min(geometry.width(), area.width())
        height = min(geometry.height(), area.height())
        if geometry.width() != width or geometry.height() != height:
            qwin.resize(width, height)
        x = max(area.x(), min(geometry.x(), area.right() - width + 1))
        y = max(area.y(), min(geometry.y(), area.bottom() - height + 1))
        if (x, y) != (geometry.x(), geometry.y()):
            qwin.move(x, y)
    except Exception:
        pass


_APPLIED = set()


class _WindowWatch(QObject):
    """Keep the floating panels with Krita's window.

    A tool window parented to Krita is not hidden by every window manager when
    Krita is minimised, so the panels are hidden explicitly and brought back
    when the window returns.
    """

    def eventFilter(self, obj, event):
        types = getattr(QEvent, "Type", QEvent)
        etype = event.type()
        if etype in (getattr(types, "Hide"), getattr(types, "Show"),
                     getattr(types, "WindowStateChange"),
                     getattr(types, "Close")):
            QTimer.singleShot(0, _panels_follow_window)
        return False


_WATCH = None
_WATCHED = set()


def _panels_follow_window():
    try:
        if not _MODE.enabled:
            return
    except NameError:
        return
    alive = [w for w in _all_qt_windows()
             if w.isVisible() and not w.isMinimized()]
    if alive:
        _show_quickbar()
    else:
        HOST.hide_all()


def _watch_window(qwin):
    global _WATCH
    if id(qwin) in _WATCHED:
        return
    if _WATCH is None:
        _WATCH = _WindowWatch()
    _WATCHED.add(id(qwin))
    qwin.installEventFilter(_WATCH)


def _apply_window(qwin, force=False):
    if qwin is None:
        return
    if force or id(qwin) not in _APPLIED:
        _APPLIED.add(id(qwin))
        _watch_window(qwin)
        _show_krita_chrome(qwin, False)
        _set_dockers_visible(IBIS_DOCKERS, True)
    _arrange_strips(qwin)
    _clamp_window(qwin)


def _ensure_layout():
    try:
        if not _MODE.enabled:
            return
    except NameError:
        return
    for qwin in _all_qt_windows():
        _apply_window(qwin, force=True)


class IbisMode(Extension):
    def __init__(self, parent):
        super().__init__(parent)
        self.action = None
        self.enabled = False

    def setup(self):
        pass

    def createActions(self, window):
        self.action = window.createAction("toggle_ibis_mode",
                                          "Ibis Mode (ibisPaint layout)")
        self.action.setCheckable(True)
        self.action.setChecked(False)
        self.action.triggered.connect(self.toggle)

    def toggle(self, checked=None):
        if checked is None:
            checked = (self.action.isChecked()
                       if self.action is not None else not self.enabled)
        self.enabled = bool(checked)
        if self.action is not None:
            self.action.setChecked(self.enabled)
        _APPLIED.clear()
        if not self.enabled:
            _set_dockers_visible(IBIS_DOCKERS, False)
            _set_dockers_visible(KRITA_DOCKERS, True)
            HOST.close_all()
            for qwin in _all_qt_windows():
                _show_krita_chrome(qwin, True)
            return
        try:
            if Krita.instance().readSetting("", "showDockerTitleBars", "") != "false":
                Krita.instance().writeSetting("", "showDockerTitleBars", "false")
        except Exception:
            pass
        for qwin in _all_qt_windows():
            _apply_window(qwin, force=True)
        QTimer.singleShot(400, _ensure_layout)
        QTimer.singleShot(600, _show_quickbar)
        QTimer.singleShot(1200, _ensure_layout)
        QTimer.singleShot(1400, _show_quickbar)


def _refresh():
    """Keep the strips and any open panel in step with Krita."""
    if not _MODE.enabled:
        return
    if _BOTTOM_STRIP is not None:
        try:
            _BOTTOM_STRIP.refresh()
        except Exception:
            pass
    if _TOP_STRIP is not None:
        try:
            _TOP_STRIP.refresh()
        except Exception:
            pass
    HOST.refresh_all()


try:
    Krita.instance().addDockWidgetFactory(
        DockWidgetFactory("ibisTopStrip", _dock_position("DockTop"), TopStrip))
    Krita.instance().addDockWidgetFactory(
        DockWidgetFactory("ibisBottomStrip", _dock_position("DockBottom"),
                          BottomStrip))
    _MODE = IbisMode(Krita.instance())
    Krita.instance().addExtension(_MODE)

    _notifier = Krita.instance().notifier()
    if _notifier is not None:
        _notifier.windowCreated.connect(lambda: QTimer.singleShot(700, _ensure_layout))
        _notifier.configurationChanged.connect(
            lambda: QTimer.singleShot(700, _ensure_layout))
except Exception:
    raise


def _start():
    if _BOTTOM_STRIP is not None:
        try:
            _BOTTOM_STRIP._zoom_available()
            _BOTTOM_STRIP.refresh()
        except Exception:
            pass
    win = Krita.instance().activeWindow()
    if win is None:
        QTimer.singleShot(800, _start)
        return
    try:
        _MODE.toggle(True)
    except Exception:
        pass


QTimer.singleShot(1200, _start)

_refresh_timer = QTimer()
_refresh_timer.setInterval(250)
_refresh_timer.timeout.connect(_refresh)
_refresh_timer.start()

for _delay in (1500, 2500, 4000, 6000, 9000, 14000):
    QTimer.singleShot(_delay, _ensure_layout)
