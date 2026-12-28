"""Qt imports for Krita 5 (PyQt5) and Krita 6 (PyQt6)."""

try:
    from PyQt6.QtCore import Qt, QTimer, QRect, QPoint, QSize
    from PyQt6.QtGui import QAction, QGuiApplication
    from PyQt6.QtWidgets import (
        QApplication, QDockWidget, QToolBar, QStatusBar, QMainWindow,
        QWidget, QToolButton, QAbstractButton, QTabBar, QMenuBar, QMenu,
        QLabel, QLineEdit, QComboBox, QPushButton, QAbstractItemView,
    )
except ImportError:  # Krita 5
    from PyQt5.QtCore import Qt, QTimer, QRect, QPoint, QSize
    from PyQt5.QtWidgets import (
        QAction, QApplication, QDockWidget, QToolBar, QStatusBar, QMainWindow,
        QWidget, QToolButton, QAbstractButton, QTabBar, QMenuBar, QMenu,
        QLabel, QLineEdit, QComboBox, QPushButton, QAbstractItemView,
    )
    from PyQt5.QtGui import QGuiApplication


def dock_area(name):
    """Return a DockWidgetArea enum value on Qt 5 or Qt 6."""
    holder = getattr(Qt, "DockWidgetArea", None)
    if holder is not None:
        return getattr(holder, name)
    return getattr(Qt, name)


def toolbar_area(name):
    """Return a ToolBarArea enum value on Qt 5 or Qt 6."""
    holder = getattr(Qt, "ToolBarArea", None)
    if holder is not None:
        return getattr(holder, name)
    return getattr(Qt, name)


def orientation(name):
    """Return an Orientation enum value on Qt 5 or Qt 6."""
    holder = getattr(Qt, "Orientation", None)
    if holder is not None:
        return getattr(holder, name)
    return getattr(Qt, name)
