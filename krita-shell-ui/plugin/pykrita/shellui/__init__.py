"""Shell UI plugin entry point.

Adds the Extension, connects startup timers and exposes the controller for the
verification plugin.  Krita calls createActions() for each new window.
"""

from krita import Krita

from .qt import QTimer
from . import shell as _shell
from .shell import ShellUIExtension


def _make_extension():
    extension = ShellUIExtension(Krita.instance())
    _shell.extension = extension
    try:
        Krita.instance().addExtension(extension)
    except Exception as exc:
        _shell.log("addExtension failed: %s" % exc, "ERROR")
        return extension
    # Fallback start in case Krita has already created the main window and
    # does not call createActions() again.
    QTimer.singleShot(900, extension.controller.start)
    return extension


extension = _make_extension()
