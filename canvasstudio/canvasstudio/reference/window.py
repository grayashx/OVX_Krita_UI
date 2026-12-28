"""Reference image workspace: a floating board beside the canvas.

References are held here, never in the document. The board has its own zoom,
pan, rotation, flips and opacity per image, so the painting canvas is never
touched, and it remembers its geometry, collection and transforms across
restarts through Krita's own settings file.
"""

import json
import math
import os

try:
    from PyQt6.QtCore import Qt, QPoint, QPointF, QRect, QRectF, QSize, QTimer, QEvent
    from PyQt6.QtGui import (QColor, QImage, QPainter, QPen, QBrush, QTransform,
                             QCursor, QPolygonF)
    from PyQt6.QtWidgets import (QWidget, QLabel, QToolButton, QSlider, QComboBox,
                                 QListWidget, QListWidgetItem, QHBoxLayout,
                                 QVBoxLayout, QGridLayout, QFileDialog, QSizeGrip,
                                 QApplication, QStyle)
except ImportError:  # Krita 5
    from PyQt5.QtCore import Qt, QPoint, QPointF, QRect, QRectF, QSize, QTimer, QEvent
    from PyQt5.QtGui import (QColor, QImage, QPainter, QPen, QBrush, QTransform,
                             QCursor, QPolygonF)
    from PyQt5.QtWidgets import (QWidget, QLabel, QToolButton, QSlider, QComboBox,
                                 QListWidget, QListWidgetItem, QHBoxLayout,
                                 QVBoxLayout, QGridLayout, QFileDialog, QSizeGrip,
                                 QApplication, QStyle)

from krita import ManagedColor

from ..core import bridge
from ..core.log import log
from ..core.surface import FloatingSurface
from ..style import STYLE, ACCENT

_ORIENT = getattr(Qt, "Orientation", Qt)
_ALIGN = getattr(Qt, "AlignmentFlag", Qt)
_BUTTONS = getattr(Qt, "MouseButton", Qt)
_KEY = getattr(Qt, "KeyboardModifier", Qt)
_TYPES = getattr(Qt, "WindowType", Qt)
_FORMATS = "Images (*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tif *.tiff *.kra *.ora)"


def _default_image(path=""):
    return {"path": path, "zoom": 1.0, "rotation": 0.0, "flip_h": False,
            "flip_v": False, "opacity": 100, "x": 0.0, "y": 0.0,
            "locked": False}


def _finite(value, default):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def _sanitize_collections(raw):
    """Keep only well-formed collections and entries from saved data.

    Old or damaged settings must never crash painting or the controls.
    """
    collections = []
    if not isinstance(raw, list):
        return collections
    for item in raw:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        if not (isinstance(name, str) and name.strip()):
            name = "Collection %d" % (len(collections) + 1)
        images = []
        raw_images = item.get("images")
        if isinstance(raw_images, list):
            for entry in raw_images:
                if not isinstance(entry, dict):
                    continue
                path = entry.get("path")
                if not (isinstance(path, str) and path.strip()):
                    continue
                clean = _default_image(path)
                clean["zoom"] = max(0.05, min(16.0, _finite(entry.get("zoom"), 1.0)))
                clean["rotation"] = _finite(entry.get("rotation"), 0.0)
                clean["flip_h"] = bool(entry.get("flip_h", False))
                clean["flip_v"] = bool(entry.get("flip_v", False))
                opacity = _finite(entry.get("opacity"), 100.0)
                clean["opacity"] = max(0, min(100, int(round(opacity))))
                clean["x"] = _finite(entry.get("x"), 0.0)
                clean["y"] = _finite(entry.get("y"), 0.0)
                clean["locked"] = bool(entry.get("locked", False))
                images.append(clean)
        collections.append({"name": name, "images": images})
    return collections


class ReferenceView(QWidget):
    """Paints every reference in the collection with its own transform."""

    def __init__(self, board):
        super().__init__()
        self.board = board
        self.setMinimumSize(240, 200)
        self.setMouseTracking(True)
        self._drag = None
        self._images = {}
        self.setObjectName("csReferenceView")

    def image_for(self, entry):
        path = entry.get("path", "")
        cache = self._images.get(path)
        if cache is None or cache.isNull():
            cache = QImage(path)
            self._images[path] = cache
        return cache

    def forget(self, path):
        self._images.pop(path, None)

    # ---------------------------------------------------------------- paint
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(getattr(QPainter, "RenderHint", QPainter).Antialiasing, True)
        painter.fillRect(self.rect(), QColor(18, 19, 22))
        entries = self.board.entries()
        if not entries:
            painter.setPen(QColor("#8d949d"))
            painter.drawText(self.rect(), _ALIGN.AlignCenter,
                             "No references yet.\nUse Add to open an image.")
            return
        for index, entry in enumerate(entries):
            image = self.image_for(entry)
            if image.isNull():
                continue
            painter.save()
            painter.setOpacity(max(0.0, min(1.0, entry["opacity"] / 100.0)))
            transform = QTransform()
            transform.translate(self.width() / 2.0 + entry["x"],
                                self.height() / 2.0 + entry["y"])
            transform.rotate(entry["rotation"])
            transform.scale(entry["zoom"] * (-1 if entry["flip_h"] else 1),
                            entry["zoom"] * (-1 if entry["flip_v"] else 1))
            painter.setTransform(transform, False)
            painter.drawImage(QPointF(-image.width() / 2.0, -image.height() / 2.0),
                              image)
            painter.restore()
            if index == self.board.selected():
                painter.setPen(QPen(QColor(ACCENT), 1.0,
                                    getattr(Qt, "PenStyle", Qt).DashLine))
                painter.setBrush(QBrush(getattr(Qt, "BrushStyle",
                                                Qt).NoBrush))
                painter.drawPolygon(
                    QPolygonF(self._outline_points(entry, image)))

    def _outline_points(self, entry, image):
        """The selected image's outline, following rotation and flips."""
        transform = QTransform()
        transform.translate(self.width() / 2.0 + entry["x"],
                            self.height() / 2.0 + entry["y"])
        transform.rotate(entry["rotation"])
        transform.scale(entry["zoom"] * (-1 if entry["flip_h"] else 1),
                        entry["zoom"] * (-1 if entry["flip_v"] else 1))
        half_w = image.width() / 2.0
        half_h = image.height() / 2.0
        return [transform.map(QPointF(sx * half_w, sy * half_h))
                for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]

    # ---------------------------------------------------------------- input
    def mousePressEvent(self, event):
        entry = self.board.current_entry()
        if entry is None:
            return
        if event.button() == _BUTTONS.LeftButton and not self.board.workspace_locked:
            if entry.get("locked"):
                return
            self._drag = (event.position() if hasattr(event, "position")
                          else QPointF(event.pos())) - QPointF(entry["x"], entry["y"])
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag is not None:
            point = (event.position() if hasattr(event, "position")
                     else QPointF(event.pos())) - self._drag
            entry = self.board.current_entry()
            if entry is not None:
                entry["x"], entry["y"] = point.x(), point.y()
                self.board.dirty()
                self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag is not None:
            self._drag = None
            self.board.save()
        super().mouseReleaseEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.board._place_focus_button()

    def wheelEvent(self, event):
        entry = self.board.current_entry()
        if entry is None or self.board.workspace_locked or entry.get("locked"):
            return
        step = event.angleDelta().y() / 120.0
        entry["zoom"] = max(0.05, min(16.0, entry["zoom"] * (1.12 ** step)))
        self.board.dirty()
        self.board.sync_controls()
        self.update()


class ReferenceBoard(FloatingSurface):
    """The floating reference workspace itself."""

    kind = "reference"
    movable = True
    collides = False

    def __init__(self, parent):
        super().__init__(parent, horizontal=False)
        self.setStyleSheet(STYLE)
        self.body_layout.setContentsMargins(8, 4, 8, 8)
        self.collections = []
        self._collection = 0
        self._selected = 0
        self.workspace_locked = False
        self._pinned = True
        self.setMinimumSize(420, 320)
        self._build()
        self._load()
        self.setWindowTitle("Reference Images")

    # -------------------------------------------------------------- building
    def _build(self):
        self._focus = False
        column = QVBoxLayout()
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)
        # Every settings group lives in its own widget so focus mode can take
        # all of them off screen at once and leave only the reference.
        self.header_widget = QWidget()
        header = QHBoxLayout(self.header_widget)
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(3)
        title = QLabel("References")
        title.setStyleSheet("font-weight: 600; font-size: 11px;")
        header.addWidget(title)
        header.addSpacing(6)
        self.collection_box = QComboBox()
        self.collection_box.setMinimumWidth(110)
        self.collection_box.activated.connect(self._pick_collection)
        header.addWidget(self.collection_box)
        self.new_collection = self._small("+ Set", "New collection",
                                          self._new_collection)
        header.addWidget(self.new_collection)
        header.addStretch(1)
        self.pin_button = self._small("On top", "Keep the board above other windows",
                                      self._toggle_pin, checkable=True)
        self.pin_button.setChecked(True)
        header.addWidget(self.pin_button)
        self.lock_button = self._small("Lock", "Lock the whole workspace",
                                       self._toggle_workspace_lock, checkable=True)
        header.addWidget(self.lock_button)
        header.addWidget(self._small("—", "Minimise", self.showMinimized))
        header.addWidget(self._small("✕", "Close the reference board", self.close))
        column.addWidget(self.header_widget)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(4)
        self.side_widget = QWidget()
        side = QVBoxLayout(self.side_widget)
        side.setContentsMargins(0, 0, 0, 0)
        side.setSpacing(2)
        self.list = QListWidget()
        self.list.setFixedWidth(126)
        self.list.currentRowChanged.connect(self._pick_row)
        side.addWidget(self.list, 1)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(2)
        for index, (label, tip, slot) in enumerate((
                ("Add", "Add reference images", self.add_images),
                ("Swap", "Replace the selected image", self.replace_image),
                ("Del", "Remove the selected image", self.remove_image),
                ("↑", "Move up in the stack", lambda: self._move(-1)),
                ("↓", "Move down in the stack", lambda: self._move(1)),
                ("Lock", "Lock just this image", self._toggle_image_lock))):
            button = self._small(label, tip, slot)
            grid.addWidget(button, index // 2, index % 2)
            if label == "Lock":
                self.image_lock_button = button
        side.addLayout(grid)
        body.addWidget(self.side_widget)
        self.view = ReferenceView(self)
        body.addWidget(self.view, 1)
        column.addLayout(body, 1)

        self.controls_widget = QWidget()
        controls = QGridLayout(self.controls_widget)
        controls.setContentsMargins(0, 0, 0, 0)
        controls.setHorizontalSpacing(6)
        controls.setVerticalSpacing(2)
        self.zoom = self._slider(5, 800, 100, self._zoom_changed)
        self.rotate = self._slider(-180, 180, 0, self._rotate_changed)
        self.opacity = self._slider(5, 100, 100, self._opacity_changed)
        for row, (label, widget) in enumerate((("Zoom", self.zoom),
                                               ("Rotate", self.rotate),
                                               ("Opacity", self.opacity))):
            controls.addWidget(QLabel(label), row, 0)
            controls.addWidget(widget, row, 1)
        buttons = QVBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(2)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        row.addWidget(self._small("Fit", "Fit to the board", self.fit))
        row.addWidget(self._small("100%", "Original size", self.original_size))
        row.addWidget(self._small("Reset", "Reset this image's transform",
                                  self.reset_transform))
        buttons.addLayout(row)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        row.addWidget(self._small("Flip H", "Mirror horizontally",
                                  lambda: self._flip("flip_h")))
        row.addWidget(self._small("Flip V", "Mirror vertically",
                                  lambda: self._flip("flip_v")))
        self.sample_button = self._small("Sample", "Click the image to take its "
                                          "colour as Krita's foreground",
                                          self._toggle_sampling, checkable=True)
        row.addWidget(self.sample_button)
        buttons.addLayout(row)
        controls.addLayout(buttons, 0, 2, 3, 1)
        column.addWidget(self.controls_widget)
        self.grip_widget = QWidget()
        grip_row = QHBoxLayout(self.grip_widget)
        grip_row.setContentsMargins(0, 0, 0, 0)
        self.status = QLabel("")
        self.status.setObjectName("csLabel")
        grip_row.addWidget(self.status, 1)
        grip_row.addWidget(QSizeGrip(self))
        column.addWidget(self.grip_widget)
        self.body_layout.addLayout(column)
        # The focus toggle only shows while the pointer is on the board: it
        # hides every setting and leaves the reference alone.
        self.focus_button = QToolButton(self.view)
        self.focus_button.setText("Focus")
        self.focus_button.setObjectName("csFocusToggle")
        self.focus_button.setAutoRaise(True)
        self.focus_button.setToolTip("Show only the reference")
        self.focus_button.clicked.connect(lambda _checked=False: self.toggle_focus())
        self.focus_button.hide()
        self.setMouseTracking(True)
        self._sync_pin()

    def _small(self, text, tip, slot, checkable=False):
        button = QToolButton()
        button.setText(text)
        button.setToolTip(tip)
        button.setCheckable(checkable)
        button.clicked.connect(lambda _checked=False: slot())
        return button

    def _slider(self, minimum, maximum, value, slot):
        slider = QSlider(_ORIENT.Horizontal)
        slider.setRange(minimum, maximum)
        slider.setValue(value)
        slider.valueChanged.connect(slot)
        return slider

    # ------------------------------------------------------------ focus mode
    def toggle_focus(self):
        self.set_focus(not self._focus)

    def set_focus(self, on):
        """Take every setting away and leave the reference alone."""
        self._focus = bool(on)
        for widget in (self.header_widget, self.side_widget,
                       self.controls_widget, self.grip_widget):
            widget.setVisible(not self._focus)
        self.focus_button.setText("Exit" if self._focus else "Focus")
        self.focus_button.setToolTip("Bring the settings back" if self._focus
                                     else "Show only the reference")
        self.body_layout.setContentsMargins(*(0, 0, 0, 0) if self._focus
                                            else (8, 4, 8, 8))
        self.body_layout.setSpacing(0 if self._focus else 4)
        self.body_layout.invalidate()
        self._place_focus_button()
        self.view.update()

    def _place_focus_button(self):
        button = getattr(self, "focus_button", None)
        view = getattr(self, "view", None)
        if button is None or view is None:
            return
        button.adjustSize()
        button.move(QPoint(max(4, view.width() - button.width() - 8), 8))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_focus_button()

    def enterEvent(self, event):
        button = getattr(self, "focus_button", None)
        if button is not None:
            self._place_focus_button()
            button.show()
            button.raise_()
        super().enterEvent(event)

    def leaveEvent(self, event):
        # Hide the hover toggle at once when the pointer is really outside.
        self._hide_focus_if_away()
        super().leaveEvent(event)

    def _hide_focus_if_away(self):
        button = getattr(self, "focus_button", None)
        if button is None:
            return
        try:
            pos = QCursor.pos()
        except Exception:
            button.hide()
            return
        if self.frameGeometry().contains(pos):
            return
        try:
            if button.rect().contains(button.mapFromGlobal(pos)):
                return
        except Exception:
            pass
        button.hide()

    def keyPressEvent(self, event):
        keys = getattr(Qt, "Key", Qt)
        if event.key() == getattr(keys, "Key_Escape") and self._focus:
            self.set_focus(False)
            return
        super().keyPressEvent(event)

    # ----------------------------------------------------------- collections
    def _collection_data(self):
        if not self.collections:
            self.collections = [{"name": "Collection 1", "images": []}]
        self._collection = max(0, min(self._collection, len(self.collections) - 1))
        return self.collections[self._collection]

    def entries(self):
        return self._collection_data()["images"]

    def current_entry(self):
        images = self.entries()
        if not images:
            return None
        self._selected = max(0, min(self._selected, len(images) - 1))
        return images[self._selected]

    def selected(self):
        return self._selected

    def _pick_collection(self, index):
        self._collection = index
        self._selected = 0
        self._refresh_list()
        self.save()

    def _new_collection(self):
        name = "Collection %d" % (len(self.collections) + 1)
        self.collections.append({"name": name, "images": []})
        self._collection = len(self.collections) - 1
        self._selected = 0
        self._refresh_list()
        self.save()

    def _refresh_list(self):
        self.list.blockSignals(True)
        self.list.clear()
        for entry in self.entries():
            name = os.path.basename(entry["path"]) or "Image"
            item = QListWidgetItem(("🔒 " if entry.get("locked") else "") + name)
            item.setToolTip(entry["path"])
            self.list.addItem(item)
        if self.entries():
            self.list.setCurrentRow(max(0, min(self._selected, self.list.count() - 1)))
        self.list.blockSignals(False)
        self.collection_box.blockSignals(True)
        self.collection_box.clear()
        for collection in self.collections:
            self.collection_box.addItem(collection["name"])
        self.collection_box.setCurrentIndex(self._collection)
        self.collection_box.blockSignals(False)
        self.view.update()

    def _pick_row(self, row):
        if row >= 0:
            self._selected = row
        self.sync_controls()
        self.view.update()

    # --------------------------------------------------------------- actions
    def add_images(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Add reference images", "",
                                                _FORMATS)
        for path in paths:
            entry = _default_image(path)
            self.entries().append(entry)
        if paths:
            self._selected = len(self.entries()) - 1
            self._refresh_list()
            self.fit()
            self.save()

    def replace_image(self):
        entry = self.current_entry()
        if entry is None:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Replace reference", "",
                                              _FORMATS)
        if not path:
            return
        self.view.forget(entry["path"])
        entry["path"] = path
        self._refresh_list()
        self.fit()
        self.save()

    def remove_image(self):
        images = self.entries()
        if not images:
            return
        entry = images.pop(self._selected)
        self.view.forget(entry["path"])
        self._selected = max(0, self._selected - 1)
        self._refresh_list()
        self.save()

    def _move(self, delta):
        images = self.entries()
        target = self._selected + delta
        if not (0 <= self._selected < len(images) and 0 <= target < len(images)):
            return
        images[self._selected], images[target] = images[target], images[self._selected]
        self._selected = target
        self._refresh_list()
        self.save()

    def _toggle_image_lock(self):
        entry = self.current_entry()
        if entry is None:
            return
        entry["locked"] = not entry.get("locked")
        if hasattr(self, "image_lock_button"):
            self.image_lock_button.setText("Unlock" if entry["locked"] else "Lock")
        self._refresh_list()
        self.save()

    def _toggle_workspace_lock(self):
        self.workspace_locked = not self.workspace_locked
        # The button is a toggle: keep it showing the state it represents
        # when the lock is flipped from anywhere else.
        self.lock_button.blockSignals(True)
        self.lock_button.setChecked(self.workspace_locked)
        self.lock_button.blockSignals(False)
        self._set_controls_enabled()

    def _toggle_pin(self):
        self._pinned = not self._pinned
        self._sync_pin()

    def _sync_pin(self):
        flags = self.windowFlags()
        top = getattr(_TYPES, "WindowStaysOnTopHint")
        if self._pinned:
            flags |= top
        else:
            flags &= ~top
        self.setWindowFlags(flags)
        if hasattr(self, "pin_button"):
            self.pin_button.blockSignals(True)
            self.pin_button.setChecked(self._pinned)
            self.pin_button.blockSignals(False)
        if self.isVisible():
            self.show()

    def _flip(self, key):
        entry = self.current_entry()
        if entry is None or entry.get("locked"):
            return
        entry[key] = not entry[key]
        self.view.update()
        self.save()

    def fit(self):
        entry = self.current_entry()
        if entry is None:
            return
        image = self.view.image_for(entry)
        if image.isNull():
            return
        scale = min(self.view.width() / max(1, image.width()),
                    self.view.height() / max(1, image.height())) * 0.92
        entry["zoom"] = max(0.05, scale)
        entry["x"] = entry["y"] = 0.0
        self.dirty()
        self.sync_controls()
        self.save()

    def original_size(self):
        entry = self.current_entry()
        if entry is None:
            return
        entry["zoom"] = 1.0
        entry["x"] = entry["y"] = 0.0
        self.dirty()
        self.sync_controls()
        self.save()

    def reset_transform(self):
        entry = self.current_entry()
        if entry is None:
            return
        for key, value in (("zoom", 1.0), ("rotation", 0.0), ("flip_h", False),
                           ("flip_v", False), ("opacity", 100), ("x", 0.0),
                           ("y", 0.0)):
            entry[key] = value
        self.dirty()
        self.sync_controls()
        self.save()

    # --------------------------------------------------------------- sliders
    def _zoom_changed(self, value):
        entry = self.current_entry()
        if entry is None or self.workspace_locked:
            return
        entry["zoom"] = max(0.05, value / 100.0)
        self.dirty()

    def _rotate_changed(self, value):
        entry = self.current_entry()
        if entry is None or self.workspace_locked:
            return
        entry["rotation"] = float(value)
        self.dirty()

    def _opacity_changed(self, value):
        entry = self.current_entry()
        if entry is None:
            return
        entry["opacity"] = int(value)
        self.dirty()

    def dirty(self):
        self.view.update()

    def sync_controls(self):
        entry = self.current_entry()
        enabled = entry is not None and not self.workspace_locked
        for widget in (self.zoom, self.rotate, self.opacity):
            widget.blockSignals(True)
            widget.setEnabled(enabled)
        if entry is not None:
            self.zoom.setValue(int(round(entry["zoom"] * 100)))
            self.rotate.setValue(int(entry["rotation"]))
            self.opacity.setValue(int(entry["opacity"]))
            self.image_lock_button.setText("Unlock" if entry.get("locked")
                                           else "Lock")
            self.status.setText("%s" % (os.path.basename(entry["path"]) or ""))
        for widget in (self.zoom, self.rotate, self.opacity):
            widget.blockSignals(False)

    def _set_controls_enabled(self):
        self.sync_controls()

    def _toggle_sampling(self):
        sampling = self.sample_button.isChecked()
        if sampling:
            self.view.installEventFilter(self)
        else:
            self.view.removeEventFilter(self)
        self.status.setText("Click a reference to take its colour" if sampling
                            else "")

    def eventFilter(self, obj, event):
        if obj is getattr(self, "view", None) and self.sample_button.isChecked():
            if event.type() == QEvent.Type.MouseButtonPress:
                self._sample(event)
                return True
        return super().eventFilter(obj, event)

    def _sample(self, event):
        entry = self.current_entry()
        if entry is None:
            return
        image = self.view.image_for(entry)
        if image.isNull():
            return
        point = (event.position() if hasattr(event, "position")
                 else QPointF(event.pos()))
        # Undo the entry's transform to find the pixel under the pointer.
        transform = QTransform()
        transform.translate(self.view.width() / 2.0 + entry["x"],
                            self.view.height() / 2.0 + entry["y"])
        transform.rotate(entry["rotation"])
        transform.scale(entry["zoom"] * (-1 if entry["flip_h"] else 1),
                        entry["zoom"] * (-1 if entry["flip_v"] else 1))
        inverted, ok = transform.inverted()
        if not ok:
            return
        local = inverted.map(point)
        x = int(local.x() + image.width() / 2.0)
        y = int(local.y() + image.height() / 2.0)
        if not (0 <= x < image.width() and 0 <= y < image.height()):
            return
        color = QColor(image.pixel(x, y))
        if not color.isValid():
            return
        self._set_foreground(color)
        self.status.setText("Foreground: %s" % color.name())

    @staticmethod
    def _set_foreground(color):
        view = bridge.view()
        if view is None:
            return False
        try:
            managed = ManagedColor.fromQColor(color, view.canvas())
            view.setForeGroundColor(managed)
            return True
        except Exception as error:
            log("reference sampling failed: %r" % (error,))
            return False

    # ------------------------------------------------------------ persistence
    def _load(self):
        raw = bridge.read_setting("reference.data", "")
        if raw:
            try:
                data = json.loads(raw)
                if not isinstance(data, dict):
                    raise ValueError("reference data is not an object")
                self.collections = _sanitize_collections(data.get("collections"))
                self._collection = int(data.get("collection", 0))
                self._selected = int(data.get("selected", 0))
                self.workspace_locked = bool(data.get("locked", False))
                self._pinned = bool(data.get("pinned", True))
            except Exception:
                log("reference data could not be read")
        self._collection = max(0, min(self._collection,
                                     max(0, len(self.collections) - 1)))
        self._selected = max(0, self._selected)
        self.lock_button.blockSignals(True)
        self.lock_button.setChecked(self.workspace_locked)
        self.lock_button.blockSignals(False)
        self._sync_pin()
        self._refresh_list()
        self.sync_controls()

    def save(self):
        data = {"collections": self.collections, "collection": self._collection,
                "selected": self._selected, "locked": self.workspace_locked,
                "pinned": self._pinned}
        try:
            bridge.write_setting("reference.data", json.dumps(data))
        except Exception:
            pass

    def present(self):
        super().present()
        if self.width() < 200 or self.height() < 160:
            self.resize(520, 420)
        self._sync_pin()
        self.sync_controls()

    def sizeHint(self):
        return QSize(520, 420)

    def closeEvent(self, event):
        if self.sample_button.isChecked():
            self.sample_button.setChecked(False)
            self.view.removeEventFilter(self)
        self.save()
        super().closeEvent(event)

    def hideEvent(self, event):
        # Hiding the board (last document closed) must also stop sampling so
        # no event filter stays on the hidden view.
        if self.sample_button.isChecked():
            self.sample_button.setChecked(False)
            try:
                self.view.removeEventFilter(self)
            except Exception:
                pass
        super().hideEvent(event)
