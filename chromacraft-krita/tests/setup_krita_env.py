#!/usr/bin/env python3
"""Prepare an isolated Krita user profile for the ChromaCraft headless test."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEST_ROOT = Path("/tmp/chromacraft_test")
DATA_HOME = TEST_ROOT / "data"
CONFIG_HOME = TEST_ROOT / "config"
CACHE_HOME = TEST_ROOT / "cache"
RUNTIME_DIR = TEST_ROOT / "runtime"
KRITA_DATA = DATA_HOME / "krita"
PALETTES = KRITA_DATA / "palettes"
PYKRITA = KRITA_DATA / "pykrita"


def prepare():
    if TEST_ROOT.exists():
        shutil.rmtree(TEST_ROOT)
    for directory in (DATA_HOME, CONFIG_HOME, CACHE_HOME, RUNTIME_DIR, KRITA_DATA, PALETTES, PYKRITA):
        directory.mkdir(parents=True, exist_ok=True)

    # Minimal isolated config: enable only our two test plugins. This avoids
    # any saved session/window state from the user's live Krita instance.
    (CONFIG_HOME / "kritarc").write_text(
        "[python]\nenable_chromacraft=true\nenable_ccprobe=true\n", encoding="utf-8"
    )
    (CONFIG_HOME / "kritadisplayrc").write_text("", encoding="utf-8")

    # Install the plugin package into the isolated pykrita directory.
    plugin_dst = PYKRITA / "chromacraft"
    shutil.copytree(
        ROOT / "chromacraft",
        plugin_dst,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    shutil.copy2(ROOT / "chromacraft.desktop", PYKRITA / "chromacraft.desktop")
    probe_dst = PYKRITA / "ccprobe"
    shutil.copytree(
        ROOT / "tests" / "krita_probe",
        probe_dst,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    (PYKRITA / "ccprobe.desktop").write_text(
        "[Desktop Entry]\n"
        "Type=Service\n"
        "ServiceTypes=Krita/PythonPlugin\n"
        "X-KDE-Library=ccprobe\n"
        "X-Python-2-Compatible=false\n"
        "Name=ChromaCraft Test Probe\n"
        "Comment=Headless test probe for ChromaCraft\n",
        encoding="utf-8",
    )
    print(TEST_ROOT)


if __name__ == "__main__":
    prepare()
