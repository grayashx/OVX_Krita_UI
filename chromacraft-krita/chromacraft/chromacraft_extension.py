"""Krita Extension entry point for ChromaCraft."""

from __future__ import annotations

from krita import Extension


class ChromaCraftExtension(Extension):
    def __init__(self, parent):
        super().__init__(parent)

    def setup(self):
        # ChromaCraft has no startup work; the window opens from the + button.
        pass

    def createActions(self, window):
        # No menu actions are added; the entry point is the plus button in
        # the canvasstudio floating bar that holds the color selector.
        pass

    def stop(self):
        # Close any open ChromaCraft / OmniColor windows and release timers.
        try:
            from .chromacraft_window import _controller

            if _controller is not None and _controller.window is not None:
                window = _controller.window
                try:
                    omni = getattr(window, "_omni_window", None)
                    if omni is not None:
                        window._omni_window = None
                        omni.close()
                except Exception:
                    pass
                try:
                    window.close()
                except Exception:
                    pass
        except Exception:
            pass
