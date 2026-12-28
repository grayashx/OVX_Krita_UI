"""Always-visible edit and favorite buttons on each brush preset tile.

Every visible brush preset in Krita's Brush Presets docker gets two small
buttons in its top-right corner: a pencil that opens Krita's own Brush Editor
for that preset, and a star that toggles Krita's built-in Favorites tag.
The buttons sit in the tiles so they show all the time, not only on hover.
"""

import os
import sqlite3
from urllib.parse import quote

try:
    from PyQt6.QtCore import Qt, QPoint, QSize, QObject, QEvent, QTimer, QPersistentModelIndex
    from PyQt6.QtWidgets import (QToolButton, QAbstractItemView, QApplication,
                                 QMenu, QWidget)
    from PyQt6.QtGui import QIcon, QPainter, QPixmap, QColor, QPen, QPolygonF
except ImportError:  # Krita 5
    from PyQt5.QtCore import Qt, QPoint, QSize, QObject, QEvent, QTimer, QPersistentModelIndex
    from PyQt5.QtWidgets import (QToolButton, QAbstractItemView, QApplication,
                                 QMenu, QWidget)
    from PyQt5.QtGui import QIcon, QPainter, QPixmap, QColor, QPen, QPolygonF

from krita import Krita

from . import bridge, icons
from .surface import arrow_cursor

NAME_ROLE = 258
FILENAME_ROLE = 259
BUTTON = 18
GAP = 1
FAVORITES_FILE = "Favorites.tag"

BUTTON_STYLE = """
QToolButton {
    background: rgba(24, 26, 30, 214);
    border: 1px solid rgba(255, 255, 255, 70);
    border-radius: 4px;
    padding: 0px;
}
QToolButton:hover {
    background: rgba(79, 143, 216, 230);
    border-color: rgba(150, 196, 245, 255);
}
"""


def _star_icon(filled):
    """Draw a five-point star: gold when the preset is a favorite."""
    size = 14
    pixmap = QPixmap(size, size)
    pixmap.fill(getattr(Qt, "GlobalColor", Qt).transparent)
    painter = QPainter(pixmap)
    hint = getattr(QPainter, "RenderHint", QPainter).Antialiasing
    painter.setRenderHint(hint, True)
    painter.setRenderHint(getattr(QPainter, "RenderHint", QPainter).TextAntialiasing, True)
    cx, cy, outer, inner = size / 2.0, size / 2.0 + 0.4, 6.0, 2.6
    import math
    points = []
    for i in range(10):
        radius = outer if i % 2 == 0 else inner
        angle = -math.pi / 2 + i * math.pi / 5
        points.append((cx + radius * math.cos(angle),
                       cy + radius * math.sin(angle)))
    poly = QPolygonF([_pt(x, y) for x, y in points])
    if filled:
        painter.setPen(QPen(QColor("#b8860b"), 1.0))
        painter.setBrush(QColor("#ffcc33"))
    else:
        painter.setPen(QPen(QColor("#eef1f4"), 1.2))
        painter.setBrush(QColor(0, 0, 0, 0))
    painter.drawPolygon(poly)
    painter.end()
    return QIcon(pixmap)


def _pt(x, y):
    try:
        from PyQt6.QtCore import QPointF
    except ImportError:
        from PyQt5.QtCore import QPointF
    return QPointF(x, y)


class PresetEditOverlay(QObject):
    """Pool of edit + favorite button pairs, one pair per visible preset."""

    def __init__(self, docker):
        super().__init__(docker)
        self.docker = docker
        self.view = None
        self.viewport = None
        self.pairs = []            # active buttons on screen
        self.pool = []             # idle buttons kept for reuse
        self._edit_icon = None
        self._star_on = None
        self._star_off = None
        self._favorites = set()
        self._favorites_stamp = None
        self._tag_name = "\u2605 My Favorites"
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self.refresh)
        self._poll = QTimer(self)
        self._poll.setInterval(1000)
        self._poll.timeout.connect(self._poll_tick)
        self._reload_favorites()
        self._build_icons()

    # -------------------------------------------------------------- icons
    def _build_icons(self):
        icon, _source = icons.resolve(
            action_id="show_brush_editor",
            names=("configure", "settings-configure", "document-edit",
                   "edit", "preferences-system"))
        if icon is None or icon.isNull():
            icon = QIcon()
        self._edit_icon = icon
        self._star_on = _star_icon(True)
        self._star_off = _star_icon(False)

    # --------------------------------------------------------- favorites db
    @staticmethod
    def _db_paths():
        paths = []
        data_home = os.environ.get("XDG_DATA_HOME")
        if data_home:
            paths.append(os.path.join(data_home, "krita", "resourcecache.sqlite"))
        home = os.path.expanduser("~")
        paths.append(os.path.join(home, ".local", "share", "krita",
                                  "resourcecache.sqlite"))
        try:
            from PyQt6.QtCore import QStandardPaths
        except ImportError:
            from PyQt5.QtCore import QStandardPaths
        base = QStandardPaths.writableLocation(
            getattr(QStandardPaths, "StandardLocation",
                    QStandardPaths).AppDataLocation)
        if base:
            candidate = os.path.join(base, "resourcecache.sqlite")
            if candidate not in paths:
                paths.append(candidate)
            candidate = os.path.join(base, "krita", "resourcecache.sqlite")
            if candidate not in paths:
                paths.append(candidate)
        return paths

    def _favorites_db_stamp(self):
        """Cheap change marker for the resource cache database."""
        stamp = []
        for path in self._db_paths():
            for candidate in (path, path + "-wal", path + "-journal"):
                try:
                    info = os.stat(candidate)
                except OSError:
                    continue
                stamp.append((candidate, info.st_mtime_ns, info.st_size))
        return tuple(stamp) or None

    def _reload_favorites(self, force=False):
        stamp = self._favorites_db_stamp()
        if not force and stamp is not None and stamp == self._favorites_stamp:
            return
        files = set()
        tag_name = self._tag_name
        read_ok = stamp is None
        for path in self._db_paths():
            if not os.path.exists(path):
                continue
            try:
                uri = "file:%s?mode=ro" % quote(path)
                conn = sqlite3.connect(uri, uri=True, timeout=0.2)
            except Exception:
                continue
            try:
                row = conn.execute(
                    "SELECT name FROM tags WHERE resource_type_id=7 "
                    "AND filename=? AND active=1", (FAVORITES_FILE,)).fetchone()
                if row and row[0]:
                    tag_name = row[0]
                rows = conn.execute(
                    "SELECT r.filename FROM resources r "
                    "JOIN resource_tags rt ON rt.resource_id=r.id "
                    "JOIN tags t ON t.id=rt.tag_id "
                    "WHERE t.resource_type_id=7 AND t.filename=? "
                    "AND rt.active=1 AND r.status=1", (FAVORITES_FILE,)).fetchall()
                files = set(row[0] for row in rows if row and row[0])
                read_ok = True
                break
            except Exception:
                files = set()
            finally:
                try:
                    conn.close()
                except Exception:
                    pass
        self._favorites = files
        self._tag_name = tag_name
        if read_ok:
            self._favorites_stamp = stamp

    # -------------------------------------------------------------- attach
    def attach(self):
        view = self._find_view(self.docker)
        if view is None:
            return False
        self.view = view
        self.viewport = view.viewport()
        self.viewport.installEventFilter(self)
        try:
            view.installEventFilter(self)
        except Exception:
            pass
        for bar_name in ("verticalScrollBar", "horizontalScrollBar"):
            try:
                bar = getattr(view, bar_name)()
                if bar is not None:
                    bar.valueChanged.connect(self._schedule)
            except Exception:
                pass
        try:
            model = view.model()
            if model is not None:
                for signal_name in ("modelReset", "layoutChanged", "rowsInserted",
                                    "rowsRemoved", "dataChanged", "modelAboutToBeReset"):
                    signal = getattr(model, signal_name, None)
                    if signal is not None:
                        signal.connect(self._schedule)
        except Exception:
            pass
        self._reload_favorites(force=True)
        self._poll.start()
        self.refresh()
        return True

    @staticmethod
    def _find_view(docker):
        try:
            views = docker.findChildren(QAbstractItemView)
        except Exception:
            return None
        for view in views:
            try:
                name = (view.objectName() or "").lower()
                klass = view.metaObject().className().lower()
            except Exception:
                continue
            if "resourceitem" in name or "resourceitem" in klass:
                return view
        return None

    def restore(self):
        self._poll.stop()
        if self.viewport is not None:
            try:
                self.viewport.removeEventFilter(self)
            except Exception:
                pass
        if self.view is not None:
            try:
                self.view.removeEventFilter(self)
            except Exception:
                pass
        for pair in self.pairs + self.pool:
            self._destroy(pair)
        self.pairs = []
        self.pool = []
        self.view = None
        self.viewport = None

    # ------------------------------------------------------------- buttons
    def _make_pair(self):
        edit = QToolButton(self.viewport)
        edit.setFixedSize(BUTTON, BUTTON)
        edit.setIconSize(QSize(12, 12))
        edit.setToolTip("Edit this brush in Krita's Brush Editor")
        edit.setCursor(arrow_cursor())
        edit.setStyleSheet(BUTTON_STYLE)
        if self._edit_icon is not None and not self._edit_icon.isNull():
            edit.setIcon(self._edit_icon)
        else:
            edit.setText("...")
        edit.clicked.connect(lambda _c=False, b=edit: self._open_editor(b))
        star = QToolButton(self.viewport)
        star.setFixedSize(BUTTON, BUTTON)
        star.setIconSize(QSize(14, 14))
        star.setCursor(arrow_cursor())
        star.setStyleSheet(BUTTON_STYLE)
        star.setIcon(self._star_off)
        star.clicked.connect(lambda _c=False, b=star: self._toggle_favorite(b))
        pair = {"edit": edit, "star": star, "index": QPersistentModelIndex(),
                "filename": ""}
        edit.hide()
        star.hide()
        return pair

    @staticmethod
    def _destroy(pair):
        for widget in (pair["edit"], pair["star"]):
            try:
                widget.hide()
                widget.deleteLater()
            except Exception:
                pass

    def _schedule(self, *_args):
        if not self._timer.isActive():
            self._timer.start()

    def _poll_tick(self):
        if self.view is None or self.viewport is None:
            return
        if not self.view.isVisible():
            return
        if QApplication.activePopupWidget() is not None:
            return
        self.refresh()

    def refresh(self):
        self._reload_favorites()
        if self.view is None or self.viewport is None:
            return
        if not self.view.isVisible():
            self._hide_all()
            return
        model = self.view.model()
        if model is None:
            self._hide_all()
            return
        visible = []
        try:
            rows = model.rowCount()
        except Exception:
            rows = 0
        area = self.viewport.rect()
        for row in range(rows):
            try:
                index = model.index(row, 0)
                if not index.isValid():
                    continue
                rect = self.view.visualRect(index)
            except Exception:
                continue
            if rect.width() <= 0 or rect.height() <= 0:
                continue
            clipped = rect.intersected(area)
            if clipped.width() < BUTTON * 2 + GAP or clipped.height() < BUTTON:
                continue
            try:
                filename = model.data(index, FILENAME_ROLE) or ""
                name = model.data(index, NAME_ROLE) or ""
            except Exception:
                filename, name = "", ""
            visible.append((row, index, rect, clipped, filename, name))
        pairs = []
        reuse = list(self.pairs)
        self.pairs = []
        for row, index, rect, clipped, filename, name in visible:
            pair = None
            for existing in reuse:
                if ((filename and existing["filename"] == filename)
                        or (not filename and existing["name"] == name
                            and existing.get("row") == row)):
                    pair = existing
                    reuse.remove(existing)
                    break
            if pair is None:
                pair = self._take_pair()
            pair["index"] = QPersistentModelIndex(index)
            pair["filename"] = filename
            pair["name"] = name
            pair["row"] = row
            favorite = bool(filename and filename in self._favorites)
            star = pair["star"]
            star.setIcon(self._star_on if favorite else self._star_off)
            star.setToolTip("Remove from Favorites" if favorite
                            else "Add to Favorites")
            edit, star = pair["edit"], pair["star"]
            x = clipped.right() - BUTTON * 2 - GAP + 1
            x = max(clipped.left(), min(x, area.right() - BUTTON * 2 - GAP + 1))
            y = clipped.top() + 1
            if y + BUTTON > clipped.bottom() + 1:
                y = clipped.bottom() - BUTTON + 1
            if y < area.top() or y + BUTTON > area.bottom() + 1:
                self._release_pair(pair)
                continue
            edit.move(x, y)
            star.move(x + BUTTON + GAP, y)
            edit.show()
            star.show()
            edit.raise_()
            star.raise_()
            pairs.append(pair)
        for pair in reuse:
            self._release_pair(pair)
        self.pairs = pairs

    def _take_pair(self):
        if self.pool:
            return self.pool.pop()
        return self._make_pair()

    def _release_pair(self, pair):
        pair["edit"].hide()
        pair["star"].hide()
        pair["index"] = QPersistentModelIndex()
        pair["filename"] = ""
        self.pool.append(pair)

    def _hide_all(self):
        for pair in self.pairs:
            self._release_pair(pair)
        self.pairs = []

    # ------------------------------------------------------------- events
    def eventFilter(self, obj, event):
        kind = event.type()
        if obj is self.viewport or obj is self.view:
            if kind in (QEvent.Type.Resize, QEvent.Type.Show,
                        QEvent.Type.Wheel):
                self._schedule()
            elif kind == QEvent.Type.Hide:
                self._hide_all()
        return super().eventFilter(obj, event)

    # ----------------------------------------------------------- actions
    def _pair_of(self, button):
        for pair in self.pairs:
            if pair["edit"] is button or pair["star"] is button:
                return pair
        return None

    def _current_index(self, pair):
        model = self.view.model() if self.view is not None else None
        if model is None or not pair["index"].isValid():
            return None
        try:
            return model.index(pair["index"].row(), pair["index"].column())
        except Exception:
            return None

    def _open_editor(self, button):
        pair = self._pair_of(button)
        if pair is None:
            return
        index = self._current_index(pair)
        if index is None:
            return
        try:
            name = self.view.model().data(index, NAME_ROLE)
            filename = self.view.model().data(index, FILENAME_ROLE)
        except Exception:
            return
        resource = self._resource(name, filename)
        if resource is None:
            return
        view = bridge.view()
        if view is None:
            return
        try:
            view.setCurrentBrushPreset(resource)
        except Exception:
            return
        _show_brush_editor()

    def _toggle_favorite(self, button):
        pair = self._pair_of(button)
        if pair is None or self.view is None:
            return
        index = self._current_index(pair)
        if index is None:
            return
        filename = pair.get("filename") or ""
        want_remove = bool(filename and filename in self._favorites)
        try:
            self.view.setCurrentIndex(index)
        except Exception:
            return
        if not hasattr(self.view, "contextMenuRequested"):
            return
        pos = button.mapToGlobal(QPoint(BUTTON // 2, BUTTON // 2))
        # Krita runs the context menu with a blocking exec() inside the
        # signal slot, so the timer that picks the tag must start first.
        QTimer.singleShot(80, lambda: self._pick_tag_action(
            want_remove, 0, filename))
        try:
            self.view.contextMenuRequested.emit(pos)
        except Exception:
            return

    def _pick_tag_action(self, want_remove, attempt, filename):
        menu = QApplication.activePopupWidget()
        if not isinstance(menu, QMenu):
            if attempt < 4:
                QTimer.singleShot(60, lambda: self._pick_tag_action(
                    want_remove, attempt + 1, filename))
                return
            self._schedule()
            return
        action = self._find_tag_action(menu, want_remove, [])
        if action is not None:
            try:
                action.trigger()
            except Exception:
                pass
        try:
            menu.close()
        except Exception:
            pass
        QTimer.singleShot(200, self._after_toggle)

    def _after_toggle(self):
        self._reload_favorites(force=True)
        self.refresh()
        QTimer.singleShot(700, self.refresh)

    def _find_tag_action(self, menu, want_remove, path):
        """Find the tag action in Krita's preset context menu, recursively."""
        want = self._clean(self._tag_name)
        if not want:
            want = self._clean("\u2605 My Favorites")
        candidates = []
        for act in menu.actions():
            if act.isSeparator():
                continue
            text = self._clean(act.text())
            sub = act.menu()
            if sub is not None:
                found = self._find_tag_action(sub, want_remove, path + [text])
                if found is not None:
                    return found
                continue
            if text == want or (want and want in text):
                candidates.append((act, path))
            elif text and want and text in want:
                candidates.append((act, path))
        if not candidates:
            return None
        preferred = "remove" if want_remove else "assign"
        for act, path in candidates:
            joined = " ".join(path).lower()
            if preferred in joined:
                return act
        # A direct "remove from this tag" sits at the top level.
        for act, path in candidates:
            joined = " ".join(path).lower()
            if not want_remove and "remove" in joined:
                continue
            if want_remove and "assign" in joined:
                continue
            return act
        return None

    @staticmethod
    def _clean(text):
        return (text or "").replace("&", "").replace("...", "").strip()

    @staticmethod
    def _resource(name, filename):
        try:
            resources = Krita.instance().resources("preset")
        except Exception:
            return None
        items = list(resources.values()) if hasattr(resources, "values") else list(resources)
        named = None
        for item in items:
            try:
                if filename and item.filename() == filename:
                    return item
                if name and item.name() == name and named is None:
                    named = item
            except Exception:
                continue
        return named


def _brush_editor_visible():
    """True when Krita's Brush Editor docker or dialog is on screen."""
    main = bridge.qwindow()
    candidates = []
    if main is not None:
        try:
            candidates.extend(main.findChildren(QWidget))
        except Exception:
            pass
    try:
        candidates.extend(QApplication.topLevelWidgets())
    except Exception:
        pass
    for widget in candidates:
        try:
            if not widget.isVisible():
                continue
            title = (widget.windowTitle() or "").strip().lower()
            name = (widget.objectName() or "").strip().lower()
        except Exception:
            continue
        if ("brush editor" in title
                or name in ("brusheditor", "brush_editor", "brush editor")):
            return True
    return False


def _show_brush_editor():
    """Open Krita's Brush Editor again even if its action stayed checked."""
    action = bridge.action("show_brush_editor")
    if action is None:
        return False
    # The editor is a popup frame. Closing it on its own can leave Krita's
    # toggle out of sync, so check what is on screen rather than the action
    # state. One trigger then both refreshes the toggle and shows the editor.
    for _attempt in range(2):
        try:
            if _brush_editor_visible():
                return True
        except Exception:
            return False
        try:
            if not action.isEnabled():
                return _brush_editor_visible()
            action.trigger()
        except Exception:
            return False
    try:
        return _brush_editor_visible()
    except Exception:
        return False


def _new_preset_engine_button():
    """Krita's plus button in the Brush Editor that starts a new brush."""
    main = bridge.qwindow()
    if main is None:
        return None
    try:
        widgets = main.findChildren(QToolButton)
    except Exception:
        return None
    for widget in widgets:
        try:
            if widget.objectName() == "newPresetEngineButton":
                return widget
        except Exception:
            continue
    return None


def _create_new_preset(attempt=0):
    """Pick a brush engine from the editor's new-preset menu."""
    button = _new_preset_engine_button()
    actions = []
    if button is not None:
        try:
            menu = button.menu()
        except Exception:
            menu = None
        if menu is not None:
            try:
                actions = [act for act in menu.actions()
                           if not act.isSeparator()]
            except Exception:
                actions = []
    if button is None or not actions:
        # The editor docker may recreate its controls just after it opens.
        if attempt < 6:
            QTimer.singleShot(
                120, lambda: _create_new_preset(attempt + 1))
            return False
        if button is None:
            return False
        try:
            button.showMenu()
        except Exception:
            pass
        return False
    chosen = None
    for action in actions:
        try:
            if action.objectName() == "paintbrush":
                chosen = action
                break
        except Exception:
            continue
    if chosen is None:
        chosen = actions[0]
    try:
        chosen.trigger()
    except Exception:
        return False
    return True


def open_new_brush_editor():
    """Open Krita's Brush Editor on a freshly created brush."""
    _show_brush_editor()
    QTimer.singleShot(160, _create_new_preset)
