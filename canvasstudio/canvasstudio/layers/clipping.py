"""Advanced layer clipping, inside Krita's own Layers docker.

Krita's alpha inheritance *is* clipping: a layer with inheritance on is clipped
to the alpha of the layer below it in the same group. This module drives that
real property — it never fakes the appearance of a clipping mask — and adds
the relationship view, rebasing, grouping and merging that alpha inheritance
alone leaves to the user. Because it is the native property, the relationships
are saved in the .kra and survive closing and reopening.
"""

try:
    from PyQt6.QtCore import Qt, QSize, QPoint, QTimer, QEvent
    from PyQt6.QtGui import QAction
    from PyQt6.QtWidgets import (QToolButton, QMenu, QSizePolicy, QAbstractButton)
except ImportError:  # Krita 5
    from PyQt5.QtCore import Qt, QSize, QPoint, QTimer, QEvent
    from PyQt5.QtWidgets import (QToolButton, QMenu, QAction, QSizePolicy,
                                 QAbstractButton)

# Krita's own buttons in the bottom row of the Layers docker, left to right.
ROW_NAMES = ("bnAdd", "bnDuplicate", "bnLower", "bnRaise",
             "bnProperties", "bnDelete")

from ..core import bridge, icons
from ..core.log import log

_ALIGN = getattr(Qt, "AlignmentFlag", Qt)


def _name(node):
    try:
        return node.name()
    except Exception:
        return "?"


def _active(doc=None):
    doc = doc or bridge.app().activeDocument()
    if doc is None:
        return None
    try:
        return doc.activeNode()
    except Exception:
        return None


def _parent(node, doc):
    try:
        parent = node.parentNode()
    except Exception:
        parent = None
    return parent if parent is not None else doc.rootNode()


def _siblings(node, doc):
    """The node and its siblings, bottom-most first (Krita's own order)."""
    try:
        return list(_parent(node, doc).childNodes())
    except Exception:
        return []


def _index_of(nodes, node):
    for index, candidate in enumerate(nodes):
        if candidate is node:
            return index
    name = _name(node)
    for index, candidate in enumerate(nodes):
        if _name(candidate) == name:
            return index
    return -1


def below(node, doc=None):
    """The layer directly under ``node``: the layer it can clip to."""
    doc = doc or bridge.app().activeDocument()
    if doc is None or node is None:
        return None
    nodes = _siblings(node, doc)
    index = _index_of(nodes, node)
    if index <= 0:
        return None
    return nodes[index - 1]


def above(node, doc=None):
    doc = doc or bridge.app().activeDocument()
    if doc is None or node is None:
        return None
    nodes = _siblings(node, doc)
    index = _index_of(nodes, node)
    if index < 0 or index + 1 >= len(nodes):
        return None
    return nodes[index + 1]


def is_clipped(node):
    try:
        return bool(node.inheritAlpha())
    except Exception:
        return False


def clip(node, doc=None):
    """Clip ``node`` to the alpha of the layer under it."""
    base = below(node, doc)
    if base is None:
        return False
    try:
        node.setInheritAlpha(True)
        return True
    except Exception:
        log("clipping failed for %r" % _name(node))
        return False


def release(node):
    try:
        node.setInheritAlpha(False)
        return True
    except Exception:
        return False


def reassign(node, base, doc=None):
    """Move ``node`` directly above ``base`` so it clips to it instead."""
    doc = doc or bridge.app().activeDocument()
    if doc is None or node is None or base is None:
        return False
    if node is base:
        return False
    try:
        parent = _parent(node, doc)
        target_parent = _parent(base, doc)
        if parent is not target_parent:
            # Clipping only follows a sibling; move it into the base's group.
            node.remove()
            target_parent.addChildNode(node, base)
        else:
            node.remove()
            target_parent.addChildNode(node, base)
        node.setInheritAlpha(True)
        return True
    except Exception as error:
        log("clipping rebase failed: %r" % (error,))
        return False


def clipped_children(base, doc=None):
    """Every layer directly above ``base`` that clips to it."""
    doc = doc or bridge.app().activeDocument()
    if doc is None or base is None:
        return []
    nodes = _siblings(base, doc)
    index = _index_of(nodes, base)
    if index < 0:
        return []
    found = []
    for candidate in nodes[index + 1:]:
        if is_clipped(candidate):
            found.append(candidate)
        else:
            break
    return found


def group(base, doc=None):
    """Wrap ``base`` and its clipped layers in one group layer."""
    doc = doc or bridge.app().activeDocument()
    if doc is None or base is None:
        return None
    parent = _parent(base, doc)
    nodes = [base] + clipped_children(base, doc)   # bottom-most first
    if len(nodes) < 2:
        return None
    try:
        group_node = doc.createGroupLayer("Clipped %s" % _name(base))
        top = nodes[-1]
        parent.addChildNode(group_node, top)
        anchor = None
        for node in nodes:
            node.remove()
            group_node.addChildNode(node, anchor)
            anchor = node
        return group_node
    except Exception as error:
        log("clipping group failed: %r" % (error,))
        return None


def relationships(doc=None):
    """[(base name, [clipped names])] for the whole active document."""
    doc = doc or bridge.app().activeDocument()
    if doc is None:
        return []
    out = []

    def walk(node, depth=0):
        try:
            children = list(node.childNodes())
        except Exception:
            return
        for child in children:
            if is_clipped(child):
                continue
            kids = [c for c in clipped_children(child, doc)]
            out.append((child, kids, depth))
            walk(child, depth + 1)

    walk(doc.rootNode())
    return out


class ClippingBar(QToolButton):
    """One compact button inside the real Layers docker.

    The old strip added a separate row under the layer list for Clip,
    Release, Base, Group and Merge. Those actions now live in the menu of one
    24 px button that sits inside the Layers docker itself. The tooltip shows
    the one-line relationship and the full clipping tree.
    """

    def __init__(self, panel, layer_dockers):
        super().__init__()
        self.panel = panel
        self.layer_dockers = list(layer_dockers)
        self._host = None
        self._moved = {}
        self._menu = QMenu(self)
        self._menu.aboutToShow.connect(self._build_menu)
        self.setObjectName("csClippingButton")
        self.setFixedSize(QSize(24, 24))
        self.setIconSize(QSize(16, 16))
        self.setAutoRaise(True)
        icon, source = icons.resolve(
            names=("insert-link", "link", "krita_layers", "draw-layer"))
        if icon is not None and not icon.isNull():
            self.setIcon(icon)
        else:
            self.setText("Clip")
        self.setProperty("iconSource", source)
        self.clicked.connect(self._popup)
        self.refresh()
        self._timer = QTimer(self)
        self._timer.setInterval(900)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()
        # Krita lays its own row buttons out again in its resize/show
        # handlers. Re-apply the even spacing until the host is detached.
        self._layout_timer = QTimer(self)
        self._layout_timer.setInterval(150)
        self._layout_timer.timeout.connect(self.place)
        self._layout_timer.start()

    # ------------------------------------------------------------- placement
    def attach(self, host):
        """Live inside the docker widget, in the gap of its bottom button row."""
        if host is None:
            return
        self._host = host
        self.setParent(host)
        host.installEventFilter(self)
        self.place()
        self.show()
        self.raise_()

    def _row_buttons(self, host):
        """Krita's bottom-row buttons in this docker, left to right."""
        found = []
        for name in ROW_NAMES:
            button = host.findChild(QAbstractButton, name)
            if button is not None and button is not self:
                found.append(button)
        if len(found) < len(ROW_NAMES) and host.height() > 0:
            # A Krita build with other button names still has them at the
            # bottom of the docker, below the layer list.
            for button in host.findChildren(QAbstractButton):
                if button is self or button in found or not button.isVisible():
                    continue
                if button.objectName() in ("bnLayerFilters",
                                           "configureLayerDockerToolbar"):
                    continue
                if button.geometry().top() >= host.height() // 2:
                    found.append(button)
        found.sort(key=lambda button: (button.geometry().x(),
                                       button.geometry().y()))
        return found

    def place(self):
        """Space the whole bottom row evenly, with this button in it.

        Place the button in the gap between Properties and Delete and spread
        all seven buttons over the docker width with equal gaps. The original
        geometries are kept so detaching the docker puts Krita's buttons back.
        """
        host = self._host
        if (host is None or host.width() <= 0 or host.height() <= 0
                or not host.isVisible()):
            return
        row = self._row_buttons(host)
        buttons = list(row)
        if buttons:
            buttons.insert(len(buttons) - 1, self)   # before Delete
        else:
            buttons = [self]
        heights = [button.height() for button in buttons]
        total = sum(button.width() for button in buttons)
        gap = (host.width() - total) / float(len(buttons) + 1)
        if gap < 2.0:
            gap = 2.0
        # Keep the row anchored to the bottom of the docker, like Krita does.
        centre = host.height() - 17.0
        x = gap
        for button in buttons:
            if button is not self and button not in self._moved:
                self._moved[button] = button.geometry()
            left = int(round(x))
            top = int(round(centre - button.height() / 2.0))
            button.move(max(0, left), max(0, top))
            x += button.width() + gap
        self.show()
        self.raise_()

    def restore(self):
        """Put Krita's bottom-row buttons back where they were."""
        try:
            self._layout_timer.stop()
        except Exception:
            pass
        for button, geometry in list(self._moved.items()):
            try:
                button.move(geometry.topLeft())
            except Exception:
                pass
        self._moved = {}

    def eventFilter(self, obj, event):
        if obj is self._host and event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            self.place()
            # Krita lays its own buttons out in its resize handler; apply the
            # even spacing after that handler has run.
            QTimer.singleShot(0, self.place)
        return super().eventFilter(obj, event)

    # ------------------------------------------------------------------ state
    def _doc(self):
        return bridge.app().activeDocument()

    def _summary(self, node, doc):
        """One line: what this layer clips to, or what clips to it."""
        if node is not None and is_clipped(node):
            base = below(node, doc)
            if base is not None:
                return "%s \u25c8 %s" % (_name(node), _name(base))
            return "%s (clipped)" % _name(node)
        kids = clipped_children(node, doc) if node is not None else []
        if kids:
            return "%s \u00b7 %d clipped" % (_name(node), len(kids))
        return ""

    def _tree_text(self):
        lines = []
        doc = self._doc()
        for base, kids, depth in relationships(doc):
            mark = "\u2022 " if depth == 0 else "  \u2022 "
            lines.append("%s%s%s" % (mark, _name(base),
                                     "  (clipped)" if is_clipped(base) else ""))
            for kid in kids:
                lines.append("    \u2514 %s (clipped)" % _name(kid))
        return "\n".join(lines[:12])

    def refresh(self):
        try:
            doc = self._doc()
            if doc is None:
                self.setToolTip("Clipping: no document")
                return
            node = _active(doc)
            summary = self._summary(node, doc)
            tree = self._tree_text()
            lines = ["Clipping"]
            if summary:
                lines.append(summary)
            if tree:
                lines.append(tree)
            self.setToolTip("\n".join(lines))
        except Exception:
            log("clipping refresh failed")

    # ------------------------------------------------------------------- menu
    def _popup(self):
        self._menu.exec(self.mapToGlobal(QPoint(0, self.height())))

    def _add_action(self, menu, label, role, enabled=True, checkable=False,
                    checked=False):
        action = QAction(label, menu)
        action.setEnabled(bool(enabled))
        if checkable:
            action.setCheckable(True)
            action.setChecked(bool(checked))
        action.triggered.connect(lambda _checked=False, key=role: self.run(key))
        menu.addAction(action)
        return action

    def _build_menu(self):
        self._menu.clear()
        doc = self._doc()
        node = _active(doc)
        if doc is None or node is None:
            action = self._menu.addAction("No active layer")
            action.setEnabled(False)
            return
        summary = self._summary(node, doc)
        if summary:
            head = self._menu.addAction(summary)
            head.setEnabled(False)
            self._menu.addSeparator()
        clipped = is_clipped(node)
        self._add_action(self._menu, "Clip to layer below", "clip",
                         enabled=True, checkable=True, checked=clipped)
        self._add_action(self._menu, "Release clipping", "release",
                         enabled=clipped)
        base_menu = self._menu.addMenu("Base")
        base_menu.setEnabled(True)
        nodes = _siblings(node, doc)
        others = [candidate for candidate in nodes if candidate is not node]
        if not others:
            empty = base_menu.addAction("No other layer")
            empty.setEnabled(False)
        for candidate in others:
            action = base_menu.addAction(_name(candidate))
            action.triggered.connect(
                lambda _checked=False, target=candidate: self._rebase(node, target, doc))
        base_menu.addSeparator()
        below_action = base_menu.addAction("Clip to layer below")
        below_action.triggered.connect(lambda _checked=False: self._clip_to_below(node, doc))
        has_group = bool(clipped_children(node, doc)
                         or clipped_children(below(node, doc) or node, doc))
        self._add_action(self._menu, "Group clipped layers", "group", enabled=has_group)
        self._add_action(self._menu, "Merge down", "merge", enabled=True)

    # ---------------------------------------------------------------- actions
    def run(self, role):
        """Run one clipping action for the active layer."""
        self._clicked(role)

    def _clicked(self, role):
        doc = self._doc()
        node = _active(doc)
        if node is None:
            return
        done = False
        if role == "clip":
            if node.inheritAlpha() if hasattr(node, "inheritAlpha") else False:
                done = release(node)
            else:
                done = clip(node, doc)
        elif role == "release":
            done = release(node)
        elif role == "group":
            base = node
            if not clipped_children(node, doc):
                base = below(node, doc) or node
            done = group(base, doc) is not None
        elif role == "merge":
            try:
                done = node.mergeDown()
            except Exception as error:
                log("merge failed: %r" % (error,))
                done = False
        else:
            return
        if done:
            self._touch(doc)
        self.refresh()

    def _rebase(self, node, base, doc):
        if reassign(node, base, doc):
            self._touch(doc)
        self.refresh()

    def _clip_to_below(self, node, doc):
        if clip(node, doc):
            self._touch(doc)
        self.refresh()

    @staticmethod
    def _touch(doc):
        try:
            doc.refreshProjection()
        except Exception:
            pass
        try:
            doc.setModified(True)
        except Exception:
            pass
