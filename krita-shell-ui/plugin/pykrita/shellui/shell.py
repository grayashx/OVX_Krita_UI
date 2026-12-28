"""Shell UI controller.

Adapts existing Krita dockers, toolbars, the status bar and actions to the
OmniPaint shell layout.  It creates no widgets and adds no actions to toolbars.
Every change is made from a snapshot and is restored on toggle OFF.
"""

import os
import time
import traceback

from krita import Krita, Extension

from .qt import (
    Qt, QTimer, QRect, QPoint, QSize, QAction, QApplication, QDockWidget,
    QToolBar, QWidget, dock_area, toolbar_area, orientation,
)
from .style import build_qss

SETTINGS_GROUP = "shellui"
SETTINGS_KEY = "enabled"
ACTION_ID = "toggle_shell_ui"
ACTION_TEXT = "Toggle Shell UI"
ACTION_MENU = "tools/scripts"
LOG_PATH = os.environ.get(
    "SHELLUI_LOG", os.path.expanduser("~/.local/share/krita/shellui.log")
)
QSS = build_qss()

LEFT_AREA = dock_area("LeftDockWidgetArea")
TOP_TOOLBAR_AREA = toolbar_area("TopToolBarArea")
HORIZONTAL = orientation("Horizontal")

# Floating dockers: (objectName, title, x, y, width, height)
FLOATING = (
    ("PresetDocker", "Brush", 78, 46, 296, 420),
    ("KisLayerBox", "LAYERS", 700, 46, 312, 460),
    ("TextProperties", "TEXT", 340, 46, 310, 380),
    ("GridDocker", "GRID SETTINGS", 340, 46, 286, 330),
    ("sharedtooldocker", "TOOL OPTIONS", 400, 222, 240, 280),
    ("BrushHudDocker", "QUICK ADJUST", 480, 432, 316, 96),
)

# The Color and Materials windows become one tabbed left dock.  Qt can only
# tabify docked QDockWidgets, so a floating tab group is not possible.
TABBED_GROUP = (
    ("ColorSelectorNg", "Color"),
    ("PaletteDocker", "Palette"),
    ("SpecificColorSelector", "RGB"),
    ("PatternDocker", "MATERIALS"),
    ("SvgSymbolCollectionDocker", "SYMBOLS"),
)

MAPPED_DOCKERS = set(
    [item[0] for item in FLOATING]
    + [item[0] for item in TABBED_GROUP]
    + ["ToolBox"]
)

# The other 27 dockers found by the discovery run.  They are hidden on ON and
# restored from the snapshot on OFF.  Unknown dockers from other plugins are
# left alone.
EXTRA_DOCKERS = (
    "quick_settings_docker", "PresetHistory", "History", "ChannelDocker",
    "OverviewDocker", "ArrangeDocker", "CompositionDocker", "Snapshot",
    "HistogramDocker", "SmallColorSelector", "WideGamutColorSelector",
    "ArtisticColorSelector", "DigitalMixer", "GamutMask",
    "AnimationCurvesDocker", "TimelineDocker", "OnionSkinsDocker",
    "StoryboardDocker", "TasksetDocker", "LogDocker", "LutDocker",
    "RecorderDocker", "TouchDocker", "mutatorDocker",
    "lastdocumentsdocker", "comics_project_manager_docker",
    "pykrita_workflow_buttons",
)

ACTION_IDS = (
    "showStatusBar",
    "view_toggledockers",
    "view_toggledockertitlebars",
    "view_show_canvas_only",
)


def log(message, level="INFO"):
    line = "%s [%s] %s\n" % (
        time.strftime("%Y-%m-%d %H:%M:%S"), level, message
    )
    try:
        directory = os.path.dirname(LOG_PATH)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as handle:
            handle.write(line)
    except Exception:
        pass


def _window_key(qwin):
    """Stable key for a Krita main window (PyQt wrappers can change)."""
    try:
        name = qwin.objectName()
        if name:
            return name
    except Exception:
        pass
    try:
        return int(qwin.winId())
    except Exception:
        return id(qwin)


def _find_action(qwin, action_id):
    try:
        action = qwin.findChild(QAction, action_id)
        if action is not None:
            return action
    except Exception:
        pass
    try:
        return Krita.instance().action(action_id)
    except Exception:
        return None


def _set_action_checked(action, checked):
    if action is None:
        return
    try:
        action.blockSignals(True)
        action.setChecked(bool(checked))
        action.blockSignals(False)
    except Exception as exc:
        log("set action state failed: %s" % exc, "WARN")


def _workspace_origin(qwin):
    """Top-left of the shell workspace in global screen coordinates."""
    origin = qwin.mapToGlobal(QPoint(0, 0))
    try:
        central = qwin.centralWidget()
        if central is not None:
            # x stays at the window's left edge (the rail is part of the
            # workspace); y starts below the menu bar and top toolbars.
            central_top = central.mapToGlobal(QPoint(0, 0)).y()
            origin = QPoint(origin.x(), central_top)
    except Exception:
        pass
    return origin


def _screen_rect(qwin, workspace, x, y, w, h):
    return QRect(workspace.x() + x, workspace.y() + y, w, h)


def _settle_layout():
    """Let Qt process hide/show/style changes before fixing geometry."""
    try:
        QApplication.processEvents()
    except Exception:
        pass


def _restore_hidden_geometry(snap):
    """Put hidden docked docker geometry back after the layout settles."""
    for ds in snap.docks.values():
        if ds.tabified or ds.floating or ds.visible:
            continue
        try:
            ds.dock.setGeometry(ds.geometry)
        except Exception:
            pass


def _restore_window_geometry(qwin, snap):
    """Keep the main window exactly where and how it was before ON."""
    try:
        if snap.is_maximized:
            # Do not call setGeometry() on a maximized window: that can
            # unmaximize it asynchronously and leave the wrong size.
            qwin.showMaximized()
        else:
            if qwin.isMaximized():
                qwin.showNormal()
            qwin.setGeometry(snap.window_geometry)
        log(
            "window geometry restored: %s maximized=%s/%s state=%s"
            % (qwin.geometry(), qwin.isMaximized(), snap.is_maximized,
               snap.window_state)
        )
    except Exception as exc:
        log("restore window geometry failed: %s" % exc, "WARN")


class DockSnapshot:
    def __init__(self, qwin, dock):
        self.dock = dock
        self.object_name = dock.objectName()
        self.window_title = dock.windowTitle()
        self.features = dock.features()
        try:
            self.area = qwin.dockWidgetArea(dock)
        except Exception:
            self.area = None
        self.floating = dock.isFloating()
        self.visible = dock.isVisible()
        self.hidden = dock.isHidden()
        self.geometry = dock.geometry()
        self.minimum_size = dock.minimumSize()
        self.maximum_size = dock.maximumSize()
        self.allowed_areas = dock.allowedAreas()
        self.style_sheet = dock.styleSheet()
        self.titlebar_widget = dock.titleBarWidget()
        try:
            self.titlebar_visible = (
                self.titlebar_widget.isVisible()
                if self.titlebar_widget is not None else None
            )
        except Exception:
            self.titlebar_visible = None
        try:
            self.tabified = [
                d.objectName() for d in qwin.tabifiedDockWidgets(dock)
            ]
        except Exception:
            self.tabified = []


class ToolbarSnapshot:
    def __init__(self, qwin, toolbar):
        self.toolbar = toolbar
        self.object_name = toolbar.objectName()
        self.window_title = toolbar.windowTitle()
        self.visible = toolbar.isVisible()
        self.floating = toolbar.isFloating()
        try:
            self.area = qwin.toolBarArea(toolbar)
        except Exception:
            self.area = None
        self.geometry = toolbar.geometry()
        self.allowed_areas = toolbar.allowedAreas()
        self.style_sheet = toolbar.styleSheet()
        self.icon_size = toolbar.iconSize()
        self.tool_button_style = toolbar.toolButtonStyle()
        self.minimum_size = toolbar.minimumSize()
        self.maximum_size = toolbar.maximumSize()


class WindowSnapshot:
    def __init__(self, qwin):
        self.qwin = qwin
        self.state = qwin.saveState()
        self.geometry = qwin.saveGeometry()
        self.window_geometry = qwin.geometry()
        try:
            self.window_max_size = qwin.maximumSize()
            self.window_state = qwin.windowState()
            self.is_maximized = qwin.isMaximized()
            self.normal_geometry = qwin.normalGeometry()
        except Exception:
            self.window_max_size = QSize(16777215, 16777215)
            self.window_state = None
            self.is_maximized = False
            self.normal_geometry = None
        self.style_sheet = qwin.styleSheet()
        self.docks = {}
        for dock in qwin.findChildren(QDockWidget):
            name = dock.objectName()
            if name in self.docks:
                log("duplicate docker objectName %r; keeping first" % name, "WARN")
                continue
            self.docks[name] = DockSnapshot(qwin, dock)
        self.toolbars = {}
        for toolbar in qwin.findChildren(QToolBar):
            self.toolbars[toolbar.objectName()] = ToolbarSnapshot(
                qwin, toolbar
            )
        self.statusbar = qwin.statusBar()
        self.statusbar_visible = (
            self.statusbar.isVisible() if self.statusbar is not None else False
        )
        self.actions = {}
        for action_id in ACTION_IDS:
            action = _find_action(qwin, action_id)
            if action is not None:
                self.actions[action_id] = action.isChecked()


class WindowState:
    def __init__(self, qwin, action=None, auto_pending=False):
        self.qwin = qwin
        self.action = action
        self.snapshot = None
        self.enabled = False
        self.auto_pending = auto_pending
        self.retries = 0
        self.ready_since = None
        self.auto_checks = 0


class ShellUIController:
    def __init__(self):
        self.windows = {}
        self.actions = {}
        self.started = False
        self.timer = None
        try:
            self.persisted_enabled = (
                Krita.instance().readSetting(
                    SETTINGS_GROUP, SETTINGS_KEY, "false"
                ) == "true"
            )
        except Exception as exc:
            self.persisted_enabled = False
            log("read persisted setting failed: %s" % exc, "WARN")

    # ------------------------------------------------------------- lifecycle
    def start(self):
        if self.started:
            return
        self.started = True
        notifier = None
        try:
            notifier = Krita.instance().notifier()
        except Exception as exc:
            log("notifier unavailable: %s" % exc, "WARN")
        if notifier is not None:
            try:
                notifier.windowCreated.connect(
                    lambda: QTimer.singleShot(700, self._attach_all)
                )
            except Exception as exc:
                log("windowCreated connect failed: %s" % exc, "WARN")
        QTimer.singleShot(300, self._attach_all)
        # QTimer fallback for the first seconds of startup.
        self.timer = QTimer()
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._attach_all)
        self.timer.start()
        QTimer.singleShot(15000, self._stop_timer)

    def _stop_timer(self):
        if self.timer is not None:
            self.timer.stop()

    def ensure_action(self, window):
        try:
            qwin = window.qwindow()
        except Exception:
            qwin = None
        if qwin is None:
            return None
        key = _window_key(qwin)
        if key in self.actions:
            return self.actions[key]
        action = None
        try:
            action = window.createAction(ACTION_ID, ACTION_TEXT, ACTION_MENU)
        except TypeError:
            try:
                action = window.createAction(ACTION_ID, ACTION_TEXT)
                log(
                    "createAction does not accept menuLocation; "
                    "action may not be under Tools > Scripts",
                    "WARN",
                )
            except Exception as exc:
                log("createAction fallback failed: %s" % exc, "ERROR")
        except Exception as exc:
            log("createAction failed: %s" % exc, "ERROR")
        if action is None:
            return None
        action.setCheckable(True)
        state = self.windows.get(key)
        state_enabled = state.enabled if state is not None else False
        action.setChecked(bool(state_enabled))
        action.triggered.connect(
            lambda checked, key=key: self._action_triggered(key, checked)
        )
        self.actions[key] = action
        if state is not None:
            state.action = action
        log("action created for %s (key=%r)" % (qwin.objectName(), key))
        return action

    def _action_triggered(self, key, checked):
        state = self.windows.get(key)
        if state is None:
            log("toggle action for unknown window", "WARN")
            return
        self.toggle_window(state.qwin, bool(checked))

    def _sync_action(self, state):
        action = state.action
        if action is None:
            return
        try:
            action.blockSignals(True)
            action.setChecked(bool(state.enabled))
            action.blockSignals(False)
        except Exception as exc:
            log("sync action failed: %s" % exc, "WARN")

    def _attach_all(self):
        try:
            windows = Krita.instance().windows()
        except Exception as exc:
            log("windows() failed: %s" % exc, "WARN")
            return
        for window in windows:
            try:
                qwin = window.qwindow()
            except Exception:
                qwin = None
            if qwin is None:
                continue
            key = _window_key(qwin)
            action = self.ensure_action(window)
            if key not in self.windows:
                state = WindowState(
                    qwin, action=action,
                    auto_pending=bool(self.persisted_enabled),
                )
                self.windows[key] = state
                try:
                    qwin.destroyed.connect(
                        lambda *_, key=key: self._drop_window(key)
                    )
                except Exception:
                    pass
                log(
                    "window attached: %s (%s)"
                    % (qwin.objectName(), type(qwin).__name__)
                )
            state = self.windows[key]
            if action is not None and state.action is not action:
                state.action = action
                self._sync_action(state)
            if state.auto_pending and not state.enabled:
                self._maybe_auto_apply(state)

    def _drop_window(self, key):
        self.windows.pop(key, None)
        self.actions.pop(key, None)

    def _mapped_ready(self, qwin):
        names = {d.objectName() for d in qwin.findChildren(QDockWidget)}
        missing = sorted(MAPPED_DOCKERS - names)
        return (not missing), missing

    def _has_view(self, qwin):
        try:
            for window in Krita.instance().windows():
                if window.qwindow() is qwin and window.activeView() is not None:
                    return True
        except Exception:
            pass
        return False

    def _maybe_auto_apply(self, state):
        if not state.auto_pending or state.enabled:
            return
        ready, missing = self._mapped_ready(state.qwin)
        try:
            shown = state.qwin.isVisible()
        except Exception:
            shown = False
        if not ready or not shown or not self._has_view(state.qwin):
            state.ready_since = None
            if state.retries < 30:
                state.retries += 1
                log(
                    "waiting for startup (try %d): ready=%s shown=%s missing=%s"
                    % (state.retries, ready, shown, ", ".join(missing)),
                    "WARN",
                )
                QTimer.singleShot(700, self._attach_all)
            return
        # Krita restores the workspace around the time the first view opens.
        # Wait until the window has been stable for a few seconds so the
        # snapshot is taken after that restore.
        now = time.monotonic()
        if state.ready_since is None:
            state.ready_since = now
            QTimer.singleShot(700, self._attach_all)
            return
        if now - state.ready_since < 4.0:
            QTimer.singleShot(700, self._attach_all)
            return
        state.auto_pending = False
        self.toggle_window(state.qwin, True, auto=True)
        QTimer.singleShot(1500, lambda s=state: self._verify_auto(s, 0))

    def _auto_state_ok(self, state):
        qwin = state.qwin
        docks = {d.objectName(): d for d in qwin.findChildren(QDockWidget)}
        for name, _title, _x, _y, _w, _h in FLOATING:
            dock = docks.get(name)
            if dock is None or not dock.isVisible() or not dock.isFloating():
                return "docker %s not floating" % name
        toolbar = None
        for tb in qwin.findChildren(QToolBar):
            if tb.objectName() == "editToolBar":
                toolbar = tb
        if toolbar is None or not toolbar.isVisible():
            return "editToolBar not visible"
        statusbar = qwin.statusBar()
        if statusbar is None or not statusbar.isVisible():
            return "status bar not visible"
        return None

    def _verify_auto(self, state, attempt):
        if not state.enabled or state.snapshot is None:
            return
        problem = self._auto_state_ok(state)
        if problem is None:
            return
        if attempt >= 8:
            log("auto ON did not stick: %s" % problem, "ERROR")
            return
        log("auto ON reverted (%s); re-applying" % problem, "WARN")
        try:
            self._apply(state)
            self._sync_action(state)
        except Exception as exc:
            log("auto re-apply failed: %s\n%s"
                % (exc, traceback.format_exc()), "ERROR")
            return
        QTimer.singleShot(1500, lambda s=state, a=attempt + 1: self._verify_auto(s, a))

    def _persist(self, value):
        try:
            Krita.instance().writeSetting(
                SETTINGS_GROUP, SETTINGS_KEY, "true" if value else "false"
            )
        except Exception as exc:
            log("write persisted setting failed: %s" % exc, "WARN")

    # ---------------------------------------------------------------- toggle
    def toggle_window(self, qwin, checked=None, auto=False):
        key = _window_key(qwin)
        state = self.windows.get(key)
        if state is None:
            state = WindowState(qwin, auto_pending=False)
            self.windows[key] = state
        if checked is None:
            target = not state.enabled
        else:
            target = bool(checked)
        if target == state.enabled:
            self._sync_action(state)
            return
        if target:
            self._enable(state)
        else:
            self._disable(state)
        self._sync_action(state)
        if not auto:
            self.persisted_enabled = state.enabled
            self._persist(state.enabled)
            log(
                "persisted enabled=%s" % ("true" if state.enabled else "false")
            )

    def _enable(self, state):
        qwin = state.qwin
        if state.snapshot is not None:
            log("ON requested while already enabled", "WARN")
            self._sync_action(state)
            return
        try:
            state.snapshot = WindowSnapshot(qwin)
            self._apply(state)
            state.enabled = True
            log(
                "ON ok: %d dockers, %d toolbars"
                % (len(state.snapshot.docks), len(state.snapshot.toolbars))
            )
        except Exception as exc:
            log("ON failed: %s\n%s" % (exc, traceback.format_exc()), "ERROR")
            try:
                if state.snapshot is not None:
                    self._restore(state)
            except Exception as restore_exc:
                log(
                    "auto-restore after ON error failed: %s\n%s"
                    % (restore_exc, traceback.format_exc()),
                    "ERROR",
                )
            state.snapshot = None
            state.enabled = False
            state.auto_pending = False
            if not state.enabled:
                self.persisted_enabled = False
                self._persist(False)

    def _disable(self, state):
        if state.snapshot is None:
            state.enabled = False
            return
        try:
            self._restore(state)
            state.enabled = False
            state.snapshot = None
            log("OFF ok")
        except Exception as exc:
            log("OFF failed: %s\n%s" % (exc, traceback.format_exc()), "ERROR")
            state.enabled = False

    # ----------------------------------------------------------------- apply
    def _apply(self, state):
        qwin = state.qwin
        snap = state.snapshot
        # Showing the status bar and toolbar can grow a maximized window past
        # its original height.  Temporarily cap the height to the snapshot.
        try:
            qwin.setMaximumHeight(snap.window_geometry.height())
        except Exception:
            pass
        dock_map = {}
        for dock in qwin.findChildren(QDockWidget):
            name = dock.objectName()
            if name and name not in dock_map:
                dock_map[name] = dock

        # One QSS from SHELL_SPEC tokens.  Set it on the main window and on
        # each dock/toolbar that becomes top-level so floating windows get it.
        qwin.setStyleSheet(QSS)
        for name in MAPPED_DOCKERS:
            dock = dock_map.get(name)
            if dock is not None:
                dock.setStyleSheet(QSS)
            else:
                log("skipped missing docker %s" % name, "WARN")
        toolbar = None
        for tb in qwin.findChildren(QToolBar):
            if tb.objectName() == "editToolBar":
                toolbar = tb
                tb.setStyleSheet(QSS)
            else:
                tb.hide()
        if toolbar is None:
            log("skipped missing toolbar editToolBar", "WARN")

        # Status bar: show and keep the menu check in sync without triggering
        # Krita's config-writing slot.
        statusbar = qwin.statusBar()
        if statusbar is not None:
            statusbar.setVisible(True)
            _set_action_checked(_find_action(qwin, "showStatusBar"), True)
        else:
            log("skipped missing status bar", "WARN")

        # Hide the 27 known extras.  Unknown dockers stay untouched.
        for name in EXTRA_DOCKERS:
            dock = dock_map.get(name)
            if dock is not None:
                dock.hide()
            else:
                log("skipped missing extra docker %s" % name, "WARN")

        # Left rail: ToolBox docked, 66 px wide, no header.
        toolbox = dock_map.get("ToolBox")
        if toolbox is not None:
            toolbox.setWindowTitle("Tools")
            qwin.addDockWidget(LEFT_AREA, toolbox)
            toolbox.setFloating(False)
            toolbox.setMinimumWidth(66)
            toolbox.setMaximumWidth(66)
            titlebar = toolbox.titleBarWidget()
            if titlebar is not None:
                titlebar.setVisible(False)
            toolbox.show()
        else:
            log("skipped missing docker ToolBox", "WARN")

        # Color + Materials tab group, docked at the left next to the rail.
        group = []
        for name, title in TABBED_GROUP:
            dock = dock_map.get(name)
            if dock is None:
                log("skipped missing docker %s" % name, "WARN")
                continue
            dock.setWindowTitle(title)
            qwin.addDockWidget(LEFT_AREA, dock)
            dock.setFloating(False)
            dock.show()
            if group:
                qwin.tabifyDockWidget(group[-1], dock)
            group.append(dock)
        if group:
            first = group[0]
            first.setMinimumWidth(300)
            first.setMaximumWidth(300)
            for dock in group:
                titlebar = dock.titleBarWidget()
                if titlebar is not None:
                    titlebar.setVisible(False)
            if toolbox is not None:
                try:
                    qwin.splitDockWidget(toolbox, first, HORIZONTAL)
                except Exception as exc:
                    log("splitDockWidget failed: %s" % exc, "WARN")
            first.raise_()
            first.show()
        else:
            log("skipped Color/Materials tab group", "WARN")

        # Undo/Redo toolbar: show in the top toolbar area.  QToolBar has no
        # setFloating() in PyQt6, so a floating top-right cluster is not
        # possible without a new widget; see MAPPING.md.
        if toolbar is not None:
            qwin.addToolBar(TOP_TOOLBAR_AREA, toolbar)
            toolbar.show()
            log("toolbar editToolBar shown in top area at %s"
                % toolbar.geometry())

        # Keep the main window the same size; showing the status bar and a
        # toolbar can make QMainWindow grow past the original geometry.
        _settle_layout()
        _restore_window_geometry(qwin, snap)

        # Workspace origin is below the menu bar and the top toolbar.
        workspace = _workspace_origin(qwin)

        # Floating panels at their shell defaults, in workspace coordinates.
        for name, title, x, y, w, h in FLOATING:
            dock = dock_map.get(name)
            if dock is None:
                log("skipped missing docker %s" % name, "WARN")
                continue
            dock.setWindowTitle(title)
            dock.setFloating(True)
            dock.show()
            dock.setGeometry(_screen_rect(qwin, workspace, x, y, w, h))
            titlebar = dock.titleBarWidget()
            if titlebar is not None:
                titlebar.setVisible(True)
            dock.raise_()
            dock.show()

        # Fixed rail and colour panel widths.
        try:
            docks = []
            sizes = []
            if toolbox is not None:
                docks.append(toolbox)
                sizes.append(66)
            if group:
                docks.append(group[0])
                sizes.append(300)
            if docks:
                qwin.resizeDocks(docks, sizes, HORIZONTAL)
        except Exception as exc:
            log("resizeDocks failed: %s" % exc, "WARN")

        _settle_layout()
        _restore_window_geometry(qwin, snap)
        _settle_layout()
        _restore_window_geometry(qwin, snap)
        try:
            qwin.update()
        except Exception:
            pass

    # ---------------------------------------------------------------- restore
    def _restore(self, state):
        qwin = state.qwin
        snap = state.snapshot
        if snap is None:
            return

        # Remove our QSS first.
        try:
            qwin.setMaximumHeight(snap.window_geometry.height())
        except Exception:
            pass
        try:
            qwin.setStyleSheet(snap.style_sheet)
        except Exception as exc:
            log("restore window stylesheet failed: %s" % exc, "WARN")
        for dock in qwin.findChildren(QDockWidget):
            ds = snap.docks.get(dock.objectName())
            try:
                dock.setStyleSheet(ds.style_sheet if ds else "")
            except Exception as exc:
                log("restore docker stylesheet failed: %s" % exc, "WARN")
        for toolbar in qwin.findChildren(QToolBar):
            ts = snap.toolbars.get(toolbar.objectName())
            try:
                toolbar.setStyleSheet(ts.style_sheet if ts else "")
                # QSS min-width/min-height on tool buttons can leave stale
                # size hints after the sheet is removed; repolish them.
                for child in toolbar.findChildren(QWidget):
                    try:
                        child.style().unpolish(child)
                        child.style().polish(child)
                        child.updateGeometry()
                    except Exception:
                        pass
                toolbar.style().unpolish(toolbar)
                toolbar.style().polish(toolbar)
                toolbar.updateGeometry()
            except Exception as exc:
                log("restore toolbar stylesheet failed: %s" % exc, "WARN")
        _settle_layout()

        # Restore status bar and action checked states without side effects.
        statusbar = qwin.statusBar()
        if statusbar is not None:
            try:
                statusbar.setVisible(snap.statusbar_visible)
            except Exception as exc:
                log("restore status bar failed: %s" % exc, "WARN")
        for action_id in ACTION_IDS:
            if action_id in snap.actions:
                _set_action_checked(
                    _find_action(qwin, action_id), snap.actions[action_id]
                )

        # Restore per-docker metadata.
        for ds in snap.docks.values():
            dock = ds.dock
            try:
                if ds.titlebar_widget is not None:
                    ds.titlebar_widget.setVisible(bool(ds.titlebar_visible))
                dock.setWindowTitle(ds.window_title)
                dock.setFeatures(ds.features)
                dock.setMinimumSize(ds.minimum_size)
                dock.setMaximumSize(ds.maximum_size)
                dock.setAllowedAreas(ds.allowed_areas)
            except Exception as exc:
                log(
                    "restore docker metadata failed (%s): %s"
                    % (ds.object_name, exc), "WARN"
                )

        # Restore per-toolbar metadata.
        for ts in snap.toolbars.values():
            toolbar = ts.toolbar
            try:
                toolbar.setWindowTitle(ts.window_title)
                toolbar.setIconSize(ts.icon_size)
                toolbar.setToolButtonStyle(ts.tool_button_style)
                toolbar.setAllowedAreas(ts.allowed_areas)
            except Exception as exc:
                log(
                    "restore toolbar metadata failed (%s): %s"
                    % (ts.object_name, exc), "WARN"
                )

        # The main snapshot restore fixes areas, tab groups, floating state
        # and toolbar positions in one step.
        try:
            ok = qwin.restoreState(snap.state)
            if not ok:
                log("restoreState returned False", "WARN")
        except Exception as exc:
            log("restoreState failed: %s" % exc, "ERROR")
        try:
            ok = qwin.restoreGeometry(snap.geometry)
            log("restoreGeometry ok=%s geometry=%s" % (ok, qwin.geometry()))
        except Exception as exc:
            log("restoreGeometry failed: %s" % exc, "WARN")

        # Per-docker correction for non-tabified dockers (visibility, floating
        # flag, hidden geometry and floating geometry).  Tabified groups were
        # restored by restoreState.
        for ds in snap.docks.values():
            dock = ds.dock
            if ds.tabified:
                continue
            try:
                dock.setFloating(ds.floating)
                if ds.floating or not ds.visible:
                    dock.setGeometry(ds.geometry)
                if ds.visible:
                    dock.show()
                else:
                    dock.hide()
                if ds.titlebar_widget is not None:
                    ds.titlebar_widget.setVisible(bool(ds.titlebar_visible))
            except Exception as exc:
                log(
                    "restore docker state failed (%s): %s"
                    % (ds.object_name, exc), "WARN"
                )

        # Per-toolbar correction.  QToolBar cannot be floated via its API,
        # so toolbar areas/order/floating state are left to restoreState().
        # Only restore visibility here; calling addToolBar() would reorder.
        for ts in snap.toolbars.values():
            toolbar = ts.toolbar
            try:
                toolbar.setVisible(ts.visible)
            except Exception as exc:
                log(
                    "restore toolbar state failed (%s): %s"
                    % (ts.object_name, exc), "WARN"
                )

        # Action/status state can be touched by restoreState; set it again.
        if statusbar is not None:
            try:
                statusbar.setVisible(snap.statusbar_visible)
            except Exception:
                pass
        for action_id in ACTION_IDS:
            if action_id in snap.actions:
                _set_action_checked(
                    _find_action(qwin, action_id), snap.actions[action_id]
                )
        # Do a final geometry/state restore after all dock/toolbar corrections.
        _settle_layout()
        _restore_window_geometry(qwin, snap)
        _settle_layout()
        _restore_window_geometry(qwin, snap)
        # Remove the temporary height cap and restore the original state.
        try:
            qwin.setMaximumSize(snap.window_max_size)
        except Exception:
            pass
        _settle_layout()
        _restore_window_geometry(qwin, snap)
        _settle_layout()
        _restore_window_geometry(qwin, snap)

        # Hidden docked dockers can be resized by the dock layout even while
        # hidden.  Pin their saved size briefly, then release the pin.
        pinned_docks = []
        for ds in snap.docks.values():
            if ds.tabified or ds.floating or ds.visible:
                continue
            try:
                ds.dock.setMinimumSize(ds.geometry.size())
                ds.dock.setMaximumSize(ds.geometry.size())
                ds.dock.setGeometry(ds.geometry)
                pinned_docks.append(ds)
            except Exception:
                pass
        # Toolbars are also laid out by QMainWindow; pin the saved height
        # briefly so stale stylesheet size hints do not keep them taller.
        pinned_toolbars = []
        for ts in snap.toolbars.values():
            if ts.floating:
                continue
            try:
                ts.toolbar.setMaximumHeight(ts.geometry.height())
                ts.toolbar.setGeometry(ts.geometry)
                pinned_toolbars.append(ts)
            except Exception:
                pass
        _settle_layout()
        for ds in pinned_docks:
            try:
                ds.dock.setMinimumSize(ds.minimum_size)
                ds.dock.setMaximumSize(ds.maximum_size)
                ds.dock.setGeometry(ds.geometry)
            except Exception:
                pass
        for ts in pinned_toolbars:
            try:
                ts.toolbar.setMaximumSize(ts.maximum_size)
                ts.toolbar.setGeometry(ts.geometry)
            except Exception:
                pass
        try:
            qwin.update()
        except Exception:
            pass
        QTimer.singleShot(0, lambda snap=snap: _restore_hidden_geometry(snap))


class ShellUIExtension(Extension):
    def __init__(self, parent):
        super().__init__(parent)
        self.controller = ShellUIController()

    def setup(self):
        pass

    def createActions(self, window):
        self.controller.ensure_action(window)
        self.controller.start()


# Test hook used by the verification plugin.  The normal plugin entry point is
# in __init__.py.
extension = None
