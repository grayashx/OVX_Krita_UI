"""Find and host Krita's real docker widgets; never imitate their contents."""

try:
    from PyQt6.QtCore import Qt, QSize, QPoint, QTimer
    from PyQt6.QtWidgets import QDockWidget, QWidget, QTabWidget, QTabBar
except ImportError:  # Krita 5
    from PyQt5.QtCore import Qt, QSize, QPoint, QTimer
    from PyQt5.QtWidgets import QDockWidget, QWidget, QTabWidget, QTabBar

from . import bridge
from .log import log
from .surface import FloatingSurface
from ..style import STYLE

# role -> (object-name tokens, title tokens)
ROLES = {
    "presets": (("preset docker", "presetdocker"), ("brush presets",)),
    "preset_history": (("preset history", "presethistory"), ("brush preset history",)),
    "palette": (("palette docker", "palettedocker", "palette_docker"), ("palette",)),
    "artistic": (("artistic color selector", "artisticcolorselector"), ("artistic",)),
    "wide_gamut": (("widegamutcolorselector", "wide gamut color selector"),
                   ("wide gamut",)),
    "layers": (("layer docker", "layerdocker", "layersbox"), ("layers",)),
}


# Dockers that must never enter a hover panel. They are separate engines
# (ChromaCraft, OmniColor, other palette engines), not Krita's own colour
# dockers. They only open from their own button/window.
_REJECTED = ("chromacraft", "harmony", "omnicolor", "color engine",
             "material palette engine", "palette engine")


def _matches(docker, role):
    names, titles = ROLES[role]
    try:
        name = (docker.objectName() or "").lower()
        title = (docker.windowTitle() or "").replace("&", "").strip().lower()
    except Exception:
        return False
    if any(token in name or token in title for token in _REJECTED):
        return False
    if role == "palette":
        # Only Krita's own Palette docker. A substring match on "palette"
        # also caught OmniColor's "Material Palette Engine" docker.
        return any(token in name for token in names) or title == "palette"
    return any(token in name for token in names) or any(t in title for t in titles)


def find(role, main=None):
    win = (bridge.window_for_qwindow(main) if main is not None
           else bridge.window())
    if win is None:
        return []
    try:
        dockers = win.dockers()
    except Exception:
        return []
    return [docker for docker in dockers if _matches(docker, role)]


def tab_order(group, main=None):
    """The order Krita's own tab bar shows these dockers in.

    The main window keeps its dock tabs in a QTabBar whose labels are the
    docker titles, so the panel can reproduce the tab order the user already
    has instead of inventing one.
    """
    if len(group) < 2:
        return list(group)
    if main is None:
        main = bridge.qwindow()
    if main is None:
        return list(group)
    titles = {}
    for docker in group:
        try:
            titles[docker] = docker.windowTitle().replace("&", "")
        except Exception:
            return list(group)
    try:
        bars = main.findChildren(QTabBar)
    except Exception:
        return list(group)
    for bar in bars:
        labels = [bar.tabText(index).replace("&", "")
                  for index in range(bar.count())]
        if len(labels) != len(group):
            continue
        if sorted(labels) != sorted(titles.values()):
            continue
        return sorted(group, key=lambda docker: labels.index(titles[docker]))
    return list(group)


class DockerPanel(FloatingSurface):
    """Hover panel that hosts the original QDockWidget(s)."""

    def __init__(self, parent, role, dockers):
        super().__init__(parent, horizontal=False)
        self.kind = "docker_" + role
        self.role = role
        self._main = parent
        self.dockers = list(dockers)
        self._saved = []
        self._closing = False
        self.extra = []
        self.setStyleSheet(STYLE)
        self.body_layout.setContentsMargins(4, 4, 4, 4)
        # Pinned to its control bar: it is opened and closed by the bar's own
        # button, so it never wanders off on its own.
        self.movable = False
        self.dead = False
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.currentChanged.connect(self._tab_changed)
        self.body_layout.addWidget(self.tabs)
        self._attach_dockers()
        # Stroke preview rows need room beside the tag sidebar.
        if role == "brush":
            self.resize(600, 520)
        else:
            self.resize(340, 420)

    def _attach_dockers(self):
        main = self._main or bridge.qwindow()
        if main is None:
            return
        for docker in self.dockers:
            try:
                self._saved.append({
                    "docker": docker,
                    "area": main.dockWidgetArea(docker),
                    "features": docker.features(),
                    "visible": docker.isVisible(),
                    "tabified": list(main.tabifiedDockWidgets(docker)),
                    "titlebar": docker.titleBarWidget(),
                })
                docker.setFloating(False)
                main.removeDockWidget(docker)
                docker.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
                # No nested title bar: the docker cannot be grabbed or moved
                # inside the panel, and the panel is the only frame.
                bar = QWidget()
                bar.setFixedHeight(0)
                docker.setTitleBarWidget(bar)
                title = docker.windowTitle()
                index = self.tabs.addTab(docker, title)
                # Only the current page may be on screen. Showing every
                # adopted docker painted the second one over the first until
                # a tab switch re-stacked them.
                docker.setVisible(index == self.tabs.currentIndex())
            except Exception:
                log("could not adopt docker %r" % getattr(docker, "objectName", lambda: "?"))
        self._settle_tabs()
        self.adjustSize()
        self._fit_tabs()

    def _settle_tabs(self):
        """Make the tab stack the only thing deciding which page is visible."""
        current = self.tabs.currentIndex()
        for index in range(self.tabs.count()):
            page = self.tabs.widget(index)
            if page is not None:
                page.setVisible(index == current)
        self.tabs.updateGeometry()
        self._fit_page()

    def _fit_page(self):
        """Lay the visible docker out.

        A docker that was hidden in Krita's main window has never had a layout
        pass, so its children keep stale geometry and paint over each other
        until something resizes it.
        """
        page = self.tabs.currentWidget()
        if page is None:
            return
        widgets = [page]
        inner = page.widget() if hasattr(page, "widget") else None
        if inner is not None:
            widgets.append(inner)
        if self.role == "brush":
            # Krita's preset chooser UI is declared with a fixed size policy;
            # let it fill the wider hover panel so stroke rows get full width.
            try:
                from PyQt6.QtWidgets import QSizePolicy
                policy = QSizePolicy.Policy.Expanding
                limit = 16777215
            except ImportError:
                from PyQt5.QtWidgets import QSizePolicy
                policy = QSizePolicy.Expanding
                limit = 16777215
            targets = list(widgets)
            if inner is not None:
                for child in inner.findChildren(QWidget):
                    try:
                        if child.metaObject().className() in (
                                "KisPaintOpPresetsChooserPopup",
                                "KisPresetChooser"):
                            targets.append(child)
                    except Exception:
                        continue
            for widget in targets:
                try:
                    widget.setSizePolicy(policy, policy)
                    widget.setMinimumSize(0, 0)
                    widget.setMaximumSize(limit, limit)
                except Exception:
                    continue
        for widget in widgets:
            layout = widget.layout()
            if layout is not None:
                layout.invalidate()
                layout.activate()
            widget.updateGeometry()
            widget.update()

    def _tab_changed(self, _index):
        self._settle_tabs()

    def add_footer(self, widget):
        """Pin a compact strip under the dockers, inside this one panel."""
        self.extra.append(widget)
        self.body_layout.addWidget(widget)
        height = 420 + sum(max(0, item.sizeHint().height()) for item in self.extra)
        self.setMinimumHeight(height)
        if self.isVisible() and self.height() < height:
            self.resize(self.width(), height)
        self.updateGeometry()

    def _fit_tabs(self):
        """Widen the panel until every tab label fits in full.

        Qt elides a tab label that does not fit the bar, which shortened
        "Wide Gamut Color Selector" to an ellipsis. The bar's own size hint is
        the width the labels need, so the panel takes it as a minimum.
        """
        bar = self.tabs.tabBar()
        elide = getattr(Qt, "TextElideMode", Qt)
        bar.setElideMode(getattr(elide, "ElideNone"))
        bar.setUsesScrollButtons(False)
        width = bar.sizeHint().width() + 2 * self.body_layout.contentsMargins().left() + 8
        if width > self.minimumWidth():
            self.setMinimumWidth(width)
            self.resize(width, max(self.height(), 420))
        self.adjustSize()

    def detach(self):
        """Put every docker back where Krita had it."""
        main = self._main or bridge.qwindow()
        if main is None or not self._saved:
            return
        anchors = {}
        for saved in self._saved:
            docker = saved["docker"]
            try:
                index = self.tabs.indexOf(docker)
                if index >= 0:
                    self.tabs.removeTab(index)
                docker.setParent(main)
                docker.setTitleBarWidget(saved["titlebar"])
                docker.setFeatures(saved["features"])
                main.addDockWidget(saved["area"], docker)
                docker.setVisible(saved["visible"])
                if saved["tabified"]:
                    anchor = saved["tabified"][0]
                    if anchor not in anchors:
                        for other in self.dockers:
                            if other.objectName() == anchor:
                                anchors[anchor] = other
                    if anchor in anchors:
                        main.tabifyDockWidget(anchors[anchor], docker)
            except Exception:
                log("could not restore docker")
        self._saved = []

    def showEvent(self, event):
        super().showEvent(event)
        self._settle_tabs()
        QTimer.singleShot(0, self._settle_tabs)

    def closeEvent(self, event):
        if not self._closing:
            self._closing = True
            for extra in self.extra:
                try:
                    restore = getattr(extra, "restore", None)
                    if restore is not None:
                        restore()
                except Exception:
                    pass
            for extra in self.extra:
                try:
                    extra.hide()
                except Exception:
                    pass
            self.detach()
            for extra in self.extra:
                try:
                    extra.deleteLater()
                except Exception:
                    pass
            self.extra = []
            self.dead = True
        super().closeEvent(event)

    def default_position(self):
        area = self.screen_area()
        return QPoint(area.right() - self.width() - 20, area.top() + 120)

    def _base_size(self):
        if self.role == "brush":
            return QSize(600, 520)
        return QSize(340, 420)

    def sizeHint(self):
        base = self._base_size()
        height = max(base.height(), self.minimumHeight())
        return QSize(max(base.width(), self.minimumWidth()), height)

    def present(self):
        super().present()
        base = self._base_size()
        if self.width() < 80 or self.height() < 80:
            self.resize(base.width(), max(base.height(), self.minimumHeight()))
