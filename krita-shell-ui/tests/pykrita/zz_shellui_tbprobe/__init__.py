"""Throwaway probe: inspect editToolBar after toggle ON."""

import os
import time

from krita import Krita, Extension

try:
    from PyQt6.QtCore import QTimer, QPoint
    from PyQt6.QtGui import QAction
    from PyQt6.QtWidgets import QApplication, QToolBar, QToolButton, QWidget
except ImportError:
    from PyQt5.QtCore import QTimer, QPoint
    from PyQt5.QtWidgets import QApplication, QToolBar, QToolButton, QWidget

OUT_DIR = os.environ.get("SHELLUI_OUT_DIR", "/tmp/tbprobe")


def tlog(message):
    try:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(os.path.join(OUT_DIR, "tb.log"), "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%H:%M:%S"), message))
    except Exception:
        pass


def main_qwin():
    window = Krita.instance().activeWindow()
    if window is None:
        wins = Krita.instance().windows()
        window = wins[-1] if wins else None
    return window.qwindow() if window is not None else None


def dump(qwin, label):
    for tb in qwin.findChildren(QToolBar):
        if tb.objectName() != "editToolBar":
            continue
        tlog(
            "%s TOOLBAR vis=%s hid=%s geo=%s size=%s iconSize=%s style=%s "
            "toolButtonStyle=%s parent=%s"
            % (label, tb.isVisible(), tb.isHidden(), tb.geometry(),
               tb.size(), tb.iconSize(), tb.toolButtonStyle(),
               tb.parent().__class__.__name__)
        )
        for act in tb.actions():
            tlog(
                "%s   ACTION %r text=%r vis=%s iconNull=%s checkable=%s"
                % (label, act.objectName(), act.text(), act.isVisible(),
                   act.icon().isNull(), act.isCheckable())
            )
        for child in tb.findChildren(QWidget):
            info = ""
            if isinstance(child, QToolButton):
                info = " iconNull=%s iconSize=%s" % (
                    child.icon().isNull(), child.iconSize())
            tlog(
                "%s   CHILD %s name=%r vis=%s hid=%s geo=%s%s"
                % (label, child.__class__.__name__, child.objectName(),
                   child.isVisible(), child.isHidden(), child.geometry(), info)
            )
        try:
            tb.grab().save(os.path.join(OUT_DIR, "toolbar-%s.png" % label))
            tlog("%s saved toolbar-%s.png" % (label, label))
        except Exception as exc:
            tlog("grab error %s" % exc)


def run():
    try:
        os.makedirs(OUT_DIR, exist_ok=True)
        qwin = main_qwin()
        if qwin is None:
            tlog("ERROR no window")
            QApplication.quit()
            return
        for tb in qwin.findChildren(QToolBar):
            if tb.objectName() == "editToolBar":
                tb.hide()
        action = qwin.findChild(QAction, "toggle_shell_ui")
        if action is None:
            action = Krita.instance().action("toggle_shell_ui")
        tlog("off dump, toolbar hidden; action=%s" % (action is not None,))
        dump(qwin, "off")
        action.trigger()
        tlog("triggered ON checked=%s" % action.isChecked())
        QTimer.singleShot(3000, step_after)
    except Exception as exc:
        tlog("ERROR %s" % exc)
        QApplication.quit()


def step_after():
    qwin = main_qwin()
    dump(qwin, "on")
    try:
        qwin.grab().save(os.path.join(OUT_DIR, "window-on.png"))
    except Exception:
        pass
    tlog("DONE")
    QTimer.singleShot(1000, QApplication.quit)


class TBProbeExtension(Extension):
    def __init__(self, parent):
        super().__init__(parent)

    def setup(self):
        pass

    def createActions(self, window):
        pass


try:
    Krita.instance().addExtension(TBProbeExtension(Krita.instance()))
except Exception:
    pass

QTimer.singleShot(22000, run)
