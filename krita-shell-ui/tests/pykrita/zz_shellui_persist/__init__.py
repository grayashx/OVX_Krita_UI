"""Throwaway probe: check that Shell UI auto-applies ON at startup."""

import os
import time

from krita import Krita, Extension

try:
    from PyQt6.QtCore import QTimer, QPoint
    from PyQt6.QtGui import QAction, QPainter
    from PyQt6.QtWidgets import QApplication, QDockWidget
except ImportError:
    from PyQt5.QtCore import QTimer, QPoint
    from PyQt5.QtGui import QPainter
    from PyQt5.QtWidgets import QAction, QApplication, QDockWidget

OUT_DIR = os.environ.get("SHELLUI_OUT_DIR", "/tmp/shellui-persist")


def plog(message):
    try:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(os.path.join(OUT_DIR, "persist.log"), "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%H:%M:%S"), message))
    except Exception:
        pass


def run():
    try:
        wins = Krita.instance().windows()
        window = wins[-1] if wins else None
        if window is None:
            plog("ERROR no window")
            QApplication.quit()
            return
        qwin = window.qwindow()
        action = qwin.findChild(QAction, "toggle_shell_ui")
        if action is None:
            action = Krita.instance().action("toggle_shell_ui")
        floating = [
            d.objectName() for d in qwin.findChildren(QDockWidget)
            if d.isVisible() and d.isFloating()
        ]
        sb = qwin.statusBar()
        plog(
            "WINDOW style_len=%d statusbar=%s action_exists=%s checked=%s "
            "floating=%d %s geo=%d,%d,%d,%d"
            % (
                len(qwin.styleSheet()),
                sb.isVisible() if sb is not None else None,
                action is not None,
                action.isChecked() if action is not None else None,
                len(floating), sorted(floating),
                qwin.geometry().x(), qwin.geometry().y(),
                qwin.geometry().width(), qwin.geometry().height(),
            )
        )
        try:
            image = qwin.grab().toImage()
            origin = qwin.mapToGlobal(QPoint(0, 0))
            painter = QPainter(image)
            order = ["PresetDocker", "KisLayerBox", "TextProperties",
                     "GridDocker", "sharedtooldocker", "BrushHudDocker"]
            docks = [d for d in qwin.findChildren(QDockWidget)
                     if d.isVisible() and d.isFloating()]
            docks.sort(key=lambda d: order.index(d.objectName())
                       if d.objectName() in order else 99)
            for dock in docks:
                pos = dock.mapToGlobal(QPoint(0, 0)) - origin
                painter.drawPixmap(pos, dock.grab())
            painter.end()
            ok = image.save(os.path.join(OUT_DIR, "on.png"), "PNG")
            plog("capture ok=%s" % ok)
        except Exception as exc:
            plog("capture error=%s" % exc)
    except Exception as exc:
        plog("ERROR %s" % exc)
    QTimer.singleShot(1000, QApplication.quit)


class PersistExtension(Extension):
    def __init__(self, parent):
        super().__init__(parent)

    def setup(self):
        pass

    def createActions(self, window):
        pass


try:
    Krita.instance().addExtension(PersistExtension(Krita.instance()))
except Exception:
    pass

QTimer.singleShot(52000, run)
