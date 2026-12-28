"""Qt 5 / Qt 6 compatibility layer for the ChromaCraft windows.

The plugin code uses Qt 6 scoped enum names such as
``Qt.AlignmentFlag.AlignLeft``. On Qt 5 those names do not exist; the wrappers
here resolve them to the Qt 5 names, so the same window code runs on both
Krita 5 (Qt 5) and Krita 6 (Qt 6).
"""

from __future__ import annotations

try:
    from PyQt6.QtCore import *  # noqa: F401,F403
    from PyQt6.QtGui import *  # noqa: F401,F403
    from PyQt6.QtWidgets import *  # noqa: F401,F403
    from PyQt6.QtCore import Qt as _QtReal, QPointF, QRectF, QSize, QTimer, pyqtSignal
    from PyQt6.QtGui import (
        QColor, QConicalGradient, QFont, QImage as _QImageReal, QKeySequence,
        QLinearGradient, QPainter as _QPainterReal, QPainterPath, QPen, QShortcut,
    )
    from PyQt6.QtWidgets import (
        QAbstractItemView as _QAbstractItemViewReal,
        QDialog, QFrame, QMessageBox as _QMessageBoxReal,
        QSizePolicy as _QSizePolicyReal,
    )
    _QT6 = True
except ImportError:  # Krita 5
    from PyQt5.QtCore import *  # noqa: F401,F403
    from PyQt5.QtGui import *  # noqa: F401,F403
    from PyQt5.QtWidgets import *  # noqa: F401,F403
    from PyQt5.QtCore import Qt as _QtReal, QPointF, QRectF, QSize, QTimer, pyqtSignal
    from PyQt5.QtGui import (
        QColor, QConicalGradient, QFont, QImage as _QImageReal, QKeySequence,
        QLinearGradient, QPainter as _QPainterReal, QPainterPath, QPen,
    )
    try:
        from PyQt5.QtGui import QShortcut
    except ImportError:
        from PyQt5.QtWidgets import QShortcut
    from PyQt5.QtWidgets import (
        QAbstractItemView as _QAbstractItemViewReal,
        QDialog, QFrame, QMessageBox as _QMessageBoxReal,
        QSizePolicy as _QSizePolicyReal,
    )
    _QT6 = False


class _Namespace:
    """Resolve ``Owner.Namespace.Name`` to the unscoped Qt 5 ``Owner.Name``."""

    def __init__(self, owner, namespace):
        self._owner = owner
        self._namespace = namespace

    def __getattr__(self, name):
        try:
            return getattr(self._owner, name)
        except AttributeError:
            try:
                return getattr(getattr(self._owner, self._namespace), name)
            except AttributeError:
                raise AttributeError(name)


class _EnumProxy:
    def __init__(self, real, names):
        self._real = real
        self._names = set(names)

    def __getattr__(self, name):
        if name in self._names:
            return _Namespace(self._real, name)
        return getattr(self._real, name)

    def __call__(self, *args, **kwargs):
        return self._real(*args, **kwargs)


if _QT6:
    Qt = _QtReal
    QImage = _QImageReal
    QPainter = _QPainterReal
    QSizePolicy = _QSizePolicyReal
    QMessageBox = _QMessageBoxReal
    QAbstractItemView = _QAbstractItemViewReal
else:
    Qt = _EnumProxy(_QtReal, (
        "AlignmentFlag", "CursorShape", "MouseButton", "BrushStyle", "PenStyle",
        "GlobalColor", "WidgetAttribute", "Orientation", "WindowType",
        "ScrollBarPolicy", "ShortcutContext", "Key", "ItemDataRole",
        "FocusPolicy", "TextElideMode", "PenCapStyle", "PenJoinStyle",
        "FillRule", "Corner", "WindowModality", "TextFlag",
    ))
    QImage = _EnumProxy(_QImageReal, ("Format",))
    QPainter = _EnumProxy(_QPainterReal, ("RenderHint", "CompositionMode"))
    QSizePolicy = _EnumProxy(_QSizePolicyReal, ("Policy",))
    QMessageBox = _EnumProxy(_QMessageBoxReal, ("StandardButton", "Icon"))
    QAbstractItemView = _EnumProxy(_QAbstractItemViewReal,
                                   ("SelectionMode", "SelectionBehavior"))

# Real (non-proxied) classes that the windows subclass or compare with.
if _QT6:
    FRAME_NOFRAME = QFrame.Shape.NoFrame
    DIALOG_ACCEPTED = QDialog.DialogCode.Accepted
    DIALOG_REJECTED = QDialog.DialogCode.Rejected
    MESSAGE_YES = _QMessageBoxReal.StandardButton.Yes
    MESSAGE_NO = _QMessageBoxReal.StandardButton.No
else:
    FRAME_NOFRAME = QFrame.NoFrame
    DIALOG_ACCEPTED = QDialog.Accepted
    DIALOG_REJECTED = QDialog.Rejected
    MESSAGE_YES = _QMessageBoxReal.Yes
    MESSAGE_NO = _QMessageBoxReal.No
