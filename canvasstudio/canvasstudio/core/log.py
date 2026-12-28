"""Small file logger: Krita swallows plugin stderr on this build.

The log lives in the user's Krita data folder, is readable only by the
user, and is rotated at 512 KiB so it cannot grow without limit.
"""

import os
import sys
import time
from pathlib import Path

MAX_BYTES = 512 * 1024


def _default_path() -> str:
    try:
        from krita import Krita

        location = str(Krita.getAppDataLocation() or "")
        if location:
            return str(Path(location) / "canvasstudio" / "canvasstudio.log")
    except Exception:
        pass
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        if base:
            return str(Path(base) / "krita" / "canvasstudio" / "canvasstudio.log")
    elif sys.platform == "darwin":
        return str(Path.home() / "Library" / "Application Support"
                   / "krita" / "canvasstudio" / "canvasstudio.log")
    data_home = os.environ.get("XDG_DATA_HOME")
    base = Path(data_home) if data_home else Path.home() / ".local" / "share"
    return str(base / "krita" / "canvasstudio" / "canvasstudio.log")


PATH = os.environ.get("CANVASSTUDIO_LOG") or _default_path()


def _prepare(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass
    try:
        if path.exists() and path.stat().st_size > MAX_BYTES:
            rotated = path.with_name(path.name + ".1")
            os.replace(str(path), str(rotated))
    except OSError:
        pass


def log(message):
    try:
        path = Path(PATH)
        _prepare(path)
        with open(path, "a", encoding="utf-8", errors="replace") as handle:
            handle.write("%s %s\n" % (time.strftime("%H:%M:%S"), message))
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    except Exception:
        pass
