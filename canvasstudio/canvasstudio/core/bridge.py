"""Thin, verified access to Krita. No guessed action ids."""

import os

from krita import Krita

try:
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtGui import QIcon
except ImportError:  # Krita 5
    from PyQt5.QtWidgets import QApplication
    from PyQt5.QtGui import QIcon

SETTINGS_GROUP = "canvasstudio"


def binary_path():
    try:
        return QApplication.applicationFilePath() or ""
    except Exception:
        return ""


def app():
    return Krita.instance()


def window():
    try:
        return Krita.instance().activeWindow()
    except Exception:
        return None


def view():
    win = window()
    if win is None:
        return None
    try:
        candidate = win.activeView()
        if candidate is not None and candidate.document() is not None:
            return candidate
    except Exception:
        pass
    return None


def qwindow():
    win = window()
    if win is None:
        return None
    try:
        return win.qwindow()
    except Exception:
        return None


def window_for_qwindow(qwindow):
    """The Krita window that owns a Qt main window (fallback: active)."""
    if qwindow is None:
        return window()
    try:
        for win in Krita.instance().windows():
            try:
                if win.qwindow() == qwindow:
                    return win
            except Exception:
                continue
    except Exception:
        pass
    return window()


def action(action_id):
    try:
        return Krita.instance().action(action_id)
    except Exception:
        return None


def has_action(action_id):
    return action(action_id) is not None


def trigger(action_id):
    act = action(action_id)
    if act is None:
        return False
    try:
        if not act.isEnabled():
            return False
        act.trigger()
        return True
    except Exception:
        return False


def action_text(action_id, fallback=""):
    act = action(action_id)
    if act is None:
        return fallback
    try:
        return act.text().replace("&", "").strip() or fallback
    except Exception:
        return fallback


def action_icon(action_id):
    act = action(action_id)
    if act is None:
        return QIcon()
    try:
        return act.icon()
    except Exception:
        return QIcon()


# --------------------------------------------------------------- brush state
def brush_value(name, default=0.0):
    v = view()
    if v is None:
        return default
    try:
        return float(getattr(v, name)())
    except Exception:
        return default


def set_brush(name, value):
    v = view()
    if v is None:
        return False
    try:
        getattr(v, name)(float(value))
        return True
    except Exception:
        return False


def eraser_mode():
    v = view()
    if v is None:
        return None
    try:
        return bool(v.eraserMode())
    except Exception:
        return None


def set_eraser_mode(on):
    v = view()
    if v is None:
        return False
    try:
        v.setEraserMode(bool(on))
    except Exception:
        return False
    try:
        return bool(v.eraserMode()) == bool(on)
    except Exception:
        return True


# ----------------------------------------------------------------- settings
def read_setting(key, default=""):
    try:
        value = Krita.instance().readSetting(SETTINGS_GROUP, key, default)
    except Exception:
        return default
    return default if value in (None, "") else value


def write_setting(key, value):
    try:
        Krita.instance().writeSetting(SETTINGS_GROUP, key, str(value))
        return True
    except Exception:
        return False
