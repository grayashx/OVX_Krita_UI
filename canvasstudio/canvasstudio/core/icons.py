"""Resolve real Krita icons: tool action, docker, theme name, theme SVG file.

Nothing here draws an icon. Every result is either Krita's own tool button
icon, the icon Krita assigned to a docker, or an SVG that ships in the icon
theme Krita is currently using. The catalog and related-icon lookup read
Krita's live actions, so the icon switch list is Krita's own icon set.
"""

import glob
import os
import re

try:
    from PyQt6.QtGui import QIcon
except ImportError:  # Krita 5
    from PyQt5.QtGui import QIcon

from . import bridge

_CATALOG = None
_STOP = {
    "krita", "tool", "action", "the", "and", "for", "with", "dialog", "view",
    "docker", "edit", "kis", "kistool", "show", "toggle", "canvas", "image",
}


def _valid(icon):
    return icon is not None and not icon.isNull()


def theme_svg(name):
    """The active theme's own SVG file for ``name``, if it exists on disk."""
    theme = QIcon.themeName() or ""
    candidates = []
    for root in QIcon.themeSearchPaths():
        bases = [root]
        if theme:
            bases.insert(0, os.path.join(root, theme))
        for base in bases:
            for kind in ("actions", "apps", "places", "devices", "mimetypes"):
                candidates.extend(sorted(glob.glob(
                    os.path.join(base, kind, "*", name + ".svg"))))
    for path in candidates:
        icon = QIcon(path)
        if _valid(icon):
            return icon
    return QIcon()


def resolve(action_id=None, docker_role=None, names=()):
    """First real icon available, with the source it came from."""
    if action_id:
        icon = bridge.action_icon(action_id)
        if _valid(icon):
            return icon, "action:" + action_id
    if docker_role:
        from . import dockers
        for docker in dockers.find(docker_role):
            try:
                icon = docker.windowIcon()
            except Exception:
                icon = None
            if _valid(icon):
                return icon, "docker:" + docker_role
    for name in names:
        icon = QIcon.fromTheme(name)
        if _valid(icon):
            return icon, "theme:" + name
    for name in names:
        icon = theme_svg(name)
        if _valid(icon):
            return icon, "svg:" + name
    return QIcon(), "none"


# --------------------------------------------------------------- icon switch
def resolve_key(key):
    """Resolve a saved icon key (``action:<id>`` or ``svg:<name>``)."""
    if not key:
        return QIcon()
    if key.startswith("action:"):
        icon = bridge.action_icon(key[len("action:"):])
        if _valid(icon):
            return icon
        return QIcon()
    if key.startswith("svg:"):
        return theme_svg(key[len("svg:"):])
    return QIcon()


def action_catalog():
    """Every real icon Krita exposes through its actions, cached per run."""
    global _CATALOG
    if _CATALOG is not None:
        return _CATALOG
    catalog = {}
    try:
        actions = bridge.app().actions()
    except Exception:
        actions = []
    for action in actions or []:
        try:
            action_id = action.objectName()
        except Exception:
            action_id = ""
        if not action_id:
            continue
        try:
            icon = action.icon()
        except Exception:
            icon = None
        if _valid(icon):
            catalog[action_id] = icon
    _CATALOG = catalog
    return catalog


def refresh_catalog():
    global _CATALOG
    _CATALOG = None
    return action_catalog()


def tokens_for(text):
    """Split an action id or label into meaningful lowercase terms."""
    raw = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text or "")
    parts = re.split(r"[^A-Za-z0-9]+", raw.lower())
    return [part for part in parts if len(part) >= 3 and part not in _STOP]


def _fingerprint(icon):
    try:
        image = icon.pixmap(24, 24).toImage()
        return (image.width(), image.height(), bytes(image.constBits()))
    except Exception:
        return icon.cacheKey()


def related_icons(tokens, seed_ids=(), limit=90):
    """Krita icons related to one button: seeds first, then term matches."""
    terms = []
    for token in tokens or []:
        token = (token or "").lower().strip()
        if token and token not in terms:
            terms.append(token)
    catalog = action_catalog()
    seen = set()
    scored = []

    def add(action_id, icon, label, bonus=0):
        if not _valid(icon):
            return
        mark = _fingerprint(icon)
        if mark in seen:
            return
        seen.add(mark)
        haystack = ("%s %s" % (action_id, label)).lower()
        score = sum(1 for term in terms if term in haystack)
        if not score and not bonus:
            return
        scored.append((-(score * 10 + bonus), label.lower(), action_id,
                       label, icon))

    for action_id in seed_ids or ():
        icon = catalog.get(action_id) or bridge.action_icon(action_id)
        label = bridge.action_text(action_id, action_id)
        add(action_id, icon, label, bonus=100)
    for action_id, icon in catalog.items():
        label = bridge.action_text(action_id, action_id)
        add(action_id, icon, label)
    scored.sort(key=lambda item: (item[0], item[1]))
    return [("action:" + action_id, label, icon)
            for _score, _sort, action_id, label, icon in scored[:limit]]
