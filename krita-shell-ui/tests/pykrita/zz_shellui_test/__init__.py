"""Throwaway verification driver.  Not part of the plugin deliverable."""

import os
import time
import traceback

from krita import Krita, Extension

try:
    from PyQt6.QtCore import QTimer, QPoint
    from PyQt6.QtGui import QAction, QPainter
    from PyQt6.QtWidgets import QApplication, QDockWidget, QToolBar, QMenu
except ImportError:
    from PyQt5.QtCore import QTimer, QPoint
    from PyQt5.QtGui import QPainter
    from PyQt5.QtWidgets import QAction, QApplication, QDockWidget, QToolBar, QMenu

TEST_LOG = os.environ.get("SHELLUI_TEST_LOG", "/tmp/shellui-test.log")
OUT_DIR = os.environ.get("SHELLUI_OUT_DIR", "/tmp/shellui-test")


def tlog(message):
    line = "%s %s\n" % (time.strftime("%H:%M:%S"), message)
    try:
        with open(TEST_LOG, "a", encoding="utf-8") as handle:
            handle.write(line)
    except Exception:
        pass


def main_qwin():
    try:
        window = Krita.instance().activeWindow()
        if window is None:
            wins = Krita.instance().windows()
            window = wins[-1] if wins else None
        if window is not None:
            return window.qwindow()
    except Exception:
        pass
    return None


def find_action(qwin, action_id):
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


def dump_state(qwin):
    lines = []
    try:
        sb = qwin.statusBar()
        lines.append(
            "WINDOW geo=%d,%d,%d,%d style=%d statusbar_visible=%s style_len=%d"
            % (
                qwin.geometry().x(), qwin.geometry().y(),
                qwin.geometry().width(), qwin.geometry().height(),
                len(qwin.styleSheet()),
                sb.isVisible() if sb is not None else None,
                len(sb.styleSheet()) if sb is not None else -1,
            )
        )
    except Exception as exc:
        lines.append("WINDOW error=%s" % exc)
    try:
        for dock in sorted(qwin.findChildren(QDockWidget),
                           key=lambda d: d.objectName()):
            tb = dock.titleBarWidget()
            lines.append(
                "DOCK %s title=%r visible=%s hidden=%s floating=%s "
                "geo=%d,%d,%d,%d tabs=%s style=%d tbvis=%s"
                % (
                    dock.objectName(), dock.windowTitle(), dock.isVisible(),
                    dock.isHidden(), dock.isFloating(),
                    dock.geometry().x(), dock.geometry().y(),
                    dock.geometry().width(), dock.geometry().height(),
                    [d.objectName() for d in qwin.tabifiedDockWidgets(dock)],
                    len(dock.styleSheet()),
                    tb.isVisible() if tb is not None else None,
                )
            )
    except Exception as exc:
        lines.append("DOCK error=%s" % exc)
    try:
        for toolbar in sorted(qwin.findChildren(QToolBar),
                              key=lambda t: t.objectName()):
            lines.append(
                "TOOLBAR %s visible=%s floating=%s geo=%d,%d,%d,%d style=%d"
                % (
                    toolbar.objectName(), toolbar.isVisible(),
                    toolbar.isFloating(), toolbar.geometry().x(),
                    toolbar.geometry().y(), toolbar.geometry().width(),
                    toolbar.geometry().height(), len(toolbar.styleSheet()),
                )
            )
    except Exception as exc:
        lines.append("TOOLBAR error=%s" % exc)
    try:
        for action_id in ("toggle_shell_ui", "showStatusBar",
                          "view_toggledockers", "view_toggledockertitlebars",
                          "view_show_canvas_only"):
            action = find_action(qwin, action_id)
            lines.append(
                "ACTION %s exists=%s checked=%s enabled=%s"
                % (action_id, action is not None,
                   action.isChecked() if action is not None else None,
                   action.isEnabled() if action is not None else None)
            )
    except Exception as exc:
        lines.append("ACTION error=%s" % exc)
    return "\n".join(lines) + "\n"


def dump_menus(qwin):
    out = []
    try:
        for menu in qwin.findChildren(QMenu):
            title = menu.title()
            if "tool" not in title.lower():
                continue
            items = []
            for action in menu.actions():
                text = action.text()
                if action.menu() is not None:
                    sub = [a.text() for a in action.menu().actions()]
                    items.append("%s -> %s" % (text, sub))
                elif text:
                    items.append(text)
            out.append("MENU %r: %s" % (title, items))
    except Exception as exc:
        out.append("MENU error=%s" % exc)
    return "\n".join(out) + "\n"


def save_capture(qwin, name):
    """Grab the main window and composite visible floating dockers on it.

    Full-screen X11 grabs are black in this session, and QWidget.grab() on
    the main window omits separate floating docker windows.  The composite is
    only for verification.
    """
    path = os.path.join(OUT_DIR, name)
    try:
        pix = qwin.grab()
        image = pix.toImage()
        origin = qwin.mapToGlobal(QPoint(0, 0))
        painter = QPainter(image)
        floating = [
            d for d in qwin.findChildren(QDockWidget)
            if d.isVisible() and d.isFloating()
        ]
        # Match the raise order used by the controller.
        order = ["PresetDocker", "KisLayerBox", "TextProperties",
                 "GridDocker", "sharedtooldocker", "BrushHudDocker"]
        floating.sort(key=lambda d: order.index(d.objectName())
                      if d.objectName() in order else 99)
        for dock in floating:
            try:
                shot = dock.grab()
                pos = dock.mapToGlobal(QPoint(0, 0)) - origin
                painter.drawPixmap(pos, shot)
            except Exception as exc:
                tlog("composite %s error=%s" % (dock.objectName(), exc))
        painter.end()
        ok = image.save(path, "PNG")
        tlog("capture %s ok=%s size=%dx%d floating=%d"
             % (path, ok, image.width(), image.height(), len(floating)))
    except Exception as exc:
        tlog("capture %s error=%s" % (path, exc))


def save_text(name, text):
    try:
        with open(os.path.join(OUT_DIR, name), "w", encoding="utf-8") as handle:
            handle.write(text)
    except Exception as exc:
        tlog("save_text %s error=%s" % (name, exc))


def diff_lines(a, b):
    al = a.splitlines()
    bl = b.splitlines()
    out = []
    for line in al:
        if line not in bl:
            out.append("- " + line)
    for line in bl:
        if line not in al:
            out.append("+ " + line)
    return out


def run():
    try:
        os.makedirs(OUT_DIR, exist_ok=True)
        qwin = main_qwin()
        if qwin is None:
            tlog("ERROR no main window")
            return
        tlog("main window %s %s" % (qwin.objectName(), type(qwin).__name__))
        action = find_action(qwin, "toggle_shell_ui")
        tlog("action toggle_shell_ui exists=%s" % (action is not None))
        save_text("menus.txt", dump_menus(qwin))
        if action is None:
            tlog("ERROR toggle_shell_ui action missing")
            QTimer.singleShot(1000, QApplication.quit)
            return

        qwin.raise_()
        qwin.activateWindow()
        baseline = dump_state(qwin)
        save_text("baseline-state.txt", baseline)
        save_capture(qwin, "off.png")
        tlog("baseline checked=%s style_len=%d"
             % (action.isChecked(), len(qwin.styleSheet())))

        def step_on():
            try:
                action.trigger()
                tlog("trigger ON; checked=%s" % action.isChecked())
            except Exception:
                tlog("trigger ON error\n" + traceback.format_exc())
                QApplication.quit()
                return
            QTimer.singleShot(1200, step_after_on)

        def step_after_on():
            qwin.raise_()
            qwin.activateWindow()
            tree = dump_state(qwin)
            save_text("on-state.txt", tree)
            save_capture(qwin, "on.png")
            tlog("ON state checked=%s style_len=%d statusbar=%s"
                 % (action.isChecked(), len(qwin.styleSheet()),
                    qwin.statusBar().isVisible() if qwin.statusBar() else None))
            QTimer.singleShot(300, step_off)

        def step_off():
            action.trigger()
            tlog("trigger OFF; checked=%s" % action.isChecked())
            QTimer.singleShot(1200, step_after_off)

        def step_after_off():
            qwin.raise_()
            qwin.activateWindow()
            restored = dump_state(qwin)
            save_text("off-restored-state.txt", restored)
            save_capture(qwin, "off-restored.png")
            diff = diff_lines(baseline, restored)
            save_text("baseline-vs-restored.diff", "\n".join(diff) + "\n")
            tlog("OFF restored diff lines=%d" % len(diff))
            if diff:
                tlog("DIFF:\n" + "\n".join(diff[:80]))
            QTimer.singleShot(300, step_on2)

        def step_on2():
            action.trigger()
            tlog("trigger ON2; checked=%s" % action.isChecked())
            QTimer.singleShot(1000, step_after_on2)

        def step_after_on2():
            tree2 = dump_state(qwin)
            save_text("on2-state.txt", tree2)
            first = ""
            try:
                first = open(os.path.join(OUT_DIR, "on-state.txt"),
                             encoding="utf-8").read()
            except Exception:
                pass
            diff = diff_lines(first, tree2) if first else []
            save_text("on-vs-on2.diff", "\n".join(diff) + "\n")
            tlog("ON2 state checked=%s style_len=%d on-vs-on2 diff=%d"
                 % (action.isChecked(), len(qwin.styleSheet()), len(diff)))
            if diff:
                tlog("ON2 DIFF:\n" + "\n".join(diff[:60]))
            QTimer.singleShot(300, step_final_off)

        def step_final_off():
            action.trigger()
            tlog("trigger final OFF; checked=%s" % action.isChecked())
            QTimer.singleShot(1000, step_after_final_off)

        def step_after_final_off():
            restored = dump_state(qwin)
            save_text("off-final-state.txt", restored)
            diff = diff_lines(baseline, restored)
            save_text("final-vs-baseline.diff", "\n".join(diff) + "\n")
            tlog("final OFF diff lines=%d checked=%s style_len=%d"
                 % (len(diff), action.isChecked(), len(qwin.styleSheet())))
            if diff:
                tlog("FINAL DIFF:\n" + "\n".join(diff[:80]))
            tlog("DONE")
            QTimer.singleShot(1500, QApplication.quit)

        QTimer.singleShot(400, step_on)
    except Exception:
        tlog("ERROR\n" + traceback.format_exc())
        QTimer.singleShot(1000, QApplication.quit)


class ShellUITestExtension(Extension):
    def __init__(self, parent):
        super().__init__(parent)

    def setup(self):
        pass

    def createActions(self, window):
        pass


try:
    Krita.instance().addExtension(ShellUITestExtension(Krita.instance()))
except Exception:
    pass

QTimer.singleShot(22000, run)
