"""Canvas Studio: an interaction layer over the real Krita engine.

Nothing here re-implements painting. Every control either drives a verified
Krita action/property or is disabled with the reason in its tooltip.
"""

import traceback

from krita import Krita

try:
    from PyQt6.QtCore import QTimer
except ImportError:  # Krita 5
    from PyQt5.QtCore import QTimer

from .core.bridge import binary_path
from .core.log import log

_controller = None


class CanvasStudio:
    def __init__(self):
        self.window = None
        self.toolbox = None
        self.controls = None
        self.brush_editor = None
        self.colour_drop = None
        self._shape_filter = None
        self.lasso_filter = None
        self._sessions = {}
        self._tools_ready = False
        self._timer = QTimer()
        self._timer.setInterval(400)
        self._timer.timeout.connect(self._attach)
        self._timer.start()
        # The surfaces belong to a document, not to Krita's start screen.
        self._doc_timer = QTimer()
        self._doc_timer.setInterval(500)
        self._doc_timer.timeout.connect(self._sync_visibility)
        # Canvas-only mode (Tab), docker changes and window moves change the
        # workspace rectangle; snapped bars must follow it.
        self._area_timer = QTimer()
        self._area_timer.setInterval(120)
        self._area_timer.timeout.connect(self._sync_workspace)
        self._build_session_hooks()

    def _build_session_hooks(self):
        pass

    # ------------------------------------------------------------ sessions
    def _krita_windows(self):
        wins = []
        try:
            app = Krita.instance()
            active = app.activeWindow()
            if active is not None:
                wins.append(active)
            for win in app.windows():
                if win is not None and win not in wins:
                    wins.append(win)
        except Exception:
            pass
        return wins

    def _attach(self):
        """Attach one set of surfaces to every Krita window.

        A second Krita window gets its own toolbox, controls, brush editor
        and custom bars instead of being left without any Canvas Studio UI.
        """
        try:
            for win in self._krita_windows():
                try:
                    qwindow = win.qwindow()
                except Exception:
                    qwindow = None
                if qwindow is None:
                    continue
                if any(qwindow == key for key in self._sessions):
                    continue
                self._build_session(qwindow)
        except Exception:
            log("attach failed:\n" + traceback.format_exc())

    def _build_session(self, qwindow):
        from .toolbox.toolbar import ToolboxBar
        from .controls.toolbar import MainControls
        from .brush.editor import BrushEditor
        from .reference.window import ReferenceBoard
        from .core import bar_settings
        from .core.custom_bar import CustomBar

        toolbox = ToolboxBar(qwindow)
        reference = ReferenceBoard(qwindow)
        controls = MainControls(qwindow, toolbox, reference, defer_moves=True)
        brush_editor = BrushEditor(qwindow)
        custom_bars = []
        for bar_id in bar_settings.load_custom_bars():
            custom_bars.append(CustomBar(qwindow, bar_id))
        bars = [toolbox, controls, brush_editor] + custom_bars
        for bar in bars:
            bar._bars = bars
        bar_settings.apply_moves(toolbox, controls, bars=bars)
        session = {
            "window": qwindow,
            "toolbox": toolbox,
            "reference": reference,
            "controls": controls,
            "brush_editor": brush_editor,
            "custom_bars": custom_bars,
            "bars": bars,
            "shown": False,
            "last_workspace": None,
        }
        self._sessions[qwindow] = session
        if self.window is None:
            self.window = qwindow
        # The timers stay owned by this controller, not by a window, so a
        # closed window cannot delete them while other windows are open.
        try:
            qwindow.destroyed.connect(
                lambda *_args, key=qwindow: self._drop_session(key))
        except Exception:
            pass
        self._ensure_tools(controls)
        try:
            log("Canvas Studio attached to window; tools: %s" % {
                key: len(value) for key, value in toolbox._entries.items()})
        except Exception:
            pass
        self._doc_timer.start()
        self._sync_visibility()

    def _ensure_tools(self, controls):
        if not self._tools_ready:
            from .brush.colour_drop import ColourDropFilter
            from .brush.shape import ShapeFilter
            from .brush.lasso import LassoFilter

            self.colour_drop = ColourDropFilter(self)
            self.colour_drop.install()
            self._shape_filter = ShapeFilter(self)
            self._shape_filter.install()
            self.lasso_filter = LassoFilter(self)
            self.lasso_filter.install()
            self._tools_ready = True
            try:
                from PyQt6.QtWidgets import QApplication
            except ImportError:
                from PyQt5.QtWidgets import QApplication
            app = QApplication.instance()
            if app is not None:
                try:
                    app.aboutToQuit.connect(self.shutdown)
                except Exception:
                    pass
    def lasso_active(self):
        """True while Lasso Fill or Lasso Erase is on in any window."""
        for session in list(self._sessions.values()):
            controls = session.get("controls")
            if controls is None:
                continue
            try:
                if controls._lasso_state() is not None:
                    return True
            except Exception:
                continue
        return False

    def _drop_session(self, qwindow):
        session = self._sessions.pop(qwindow, None)
        if session is None:
            return
        for part in self._session_parts(session):
            try:
                part.close()
            except Exception:
                pass
        if self.window == qwindow:
            self.window = None
            for key, other in list(self._sessions.items()):
                self.window = key
                break
        if not self._sessions:
            self._doc_timer.stop()
            self._area_timer.stop()
        else:
            self._update_area_timer()

    def _update_area_timer(self):
        """Run the workspace timer only while surfaces are on screen."""
        shown = any(session.get("shown") for session in self._sessions.values())
        if shown:
            if not self._area_timer.isActive():
                self._area_timer.start()
        else:
            self._area_timer.stop()

    def _first_session(self):
        for session in self._sessions.values():
            return session
        return None

    def _session_parts(self, session):
        parts = []
        for name in ("toolbox", "controls", "brush_editor"):
            part = session.get(name)
            if part is not None:
                parts.append(part)
        for bar in session.get("bars") or []:
            if bar is not None and bar not in parts:
                parts.append(bar)
        return parts

    def _parts(self):
        parts = []
        for session in list(self._sessions.values()):
            for part in self._session_parts(session):
                if part not in parts:
                    parts.append(part)
        return parts

    def _document_for(self, qwindow):
        for win in self._krita_windows():
            try:
                if win.qwindow() != qwindow:
                    continue
                view = win.activeView()
                return view.document() if view is not None else None
            except Exception:
                continue
        if len(self._sessions) == 1:
            return self._document()
        return None

    def _sync_workspace(self):
        """Keep snapped bars on their edge when the canvas area changes.

        Tab (canvas-only mode), docker visibility and window layout changes
        move Krita's canvas widget; bars snapped to an edge follow it instead
        of staying frozen where the workspace used to be.
        """
        for session in list(self._sessions.values()):
            if not session.get("shown"):
                continue
            try:
                reference = (session.get("brush_editor")
                             or session.get("controls"))
                if reference is None or not reference.isVisible():
                    continue
                area = reference.workspace_area()
                if area == session.get("last_workspace"):
                    continue
                session["last_workspace"] = area
                for part in self._session_parts(session):
                    if part is None or not part.isVisible():
                        continue
                    if getattr(part, "_drag_origin", None) is not None:
                        continue
                    if getattr(part, "edge", ""):
                        try:
                            part.apply_edge(area)
                        except Exception:
                            pass
            except Exception:
                pass

    def _document(self):
        try:
            win = Krita.instance().activeWindow()
            view = win.activeView() if win is not None else None
            return view.document() if view is not None else None
        except Exception:
            return None

    def _sync_visibility(self):
        """Show each window's surfaces with its first document."""
        try:
            for session in list(self._sessions.values()):
                try:
                    present = self._document_for(session["window"]) is not None
                except Exception:
                    present = False
                if present == session.get("shown"):
                    continue
                session["shown"] = present
                session["last_workspace"] = None
                if present:
                    for part in self._session_parts(session):
                        try:
                            part.present()
                        except Exception:
                            pass
                    log("document open; surfaces shown")
                else:
                    self._hide_session(session)
                    log("no document; surfaces hidden")
            self._update_area_timer()
        except Exception:
            log("visibility sync failed:\n" + traceback.format_exc())

    def _hide_session(self, session):
        extra = session.get("reference")
        if extra is not None:
            try:
                extra.hide()
            except Exception:
                pass
        controls = session.get("controls")
        if controls is not None:
            for panels in list(getattr(controls, "panels", {}).values()):
                for panel in panels:
                    try:
                        panel.close()
                    except Exception:
                        pass
            prune = getattr(controls, "_prune_panels", None)
            if prune is not None:
                try:
                    prune()
                except Exception:
                    pass
        for part in self._session_parts(session):
            try:
                part.hide()
            except Exception:
                pass

    def _hide_parts(self):
        for session in list(self._sessions.values()):
            self._hide_session(session)

    def shutdown(self):
        for attr in ("_shape_filter", "colour_drop", "lasso_filter"):
            tool = getattr(self, attr, None)
            if tool is not None:
                try:
                    tool.remove()
                except Exception:
                    pass
            try:
                setattr(self, attr, None)
            except Exception:
                pass
        for name in ("_timer", "_doc_timer", "_area_timer"):
            try:
                getattr(self, name).stop()
            except Exception:
                pass
        sessions = list(self._sessions.values())
        self._sessions.clear()
        for session in sessions:
            extra = session.get("reference")
            if extra is not None:
                try:
                    extra.close()
                except Exception:
                    pass
            for part in self._session_parts(session):
                try:
                    part.close()
                except Exception:
                    pass
        self._tools_ready = False
        self.window = None
        self.toolbox = None
        self.controls = None
        self.brush_editor = None


def start():
    """Attach to whichever Krita is running.

    Everything is written through Krita's own actions and docker widgets, and
    the plugin lives only in the user's Krita resource directory, so it does
    not alter the Krita installation itself.
    """
    global _controller
    log("starting in %s" % (binary_path() or "unknown binary"))
    _controller = CanvasStudio()


def unregister():
    global _controller
    if _controller is not None:
        try:
            _controller.shutdown()
        except Exception:
            pass
        _controller = None


start()
