"""Small JSON persistence layer for ChromaCraft.

The HTML reference uses localStorage. The plugin stores the same two records
in a plugin-local JSON file under the Krita user data directory. Tests can
point CHROMACRAFT_DATA_DIR at a temporary directory.

Write errors are reported to the caller, and a corrupt file is never silently
replaced: the old file is copied to ``state.json.corrupt`` before new data is
written.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import typing
from pathlib import Path

SAVED_KEY = "chromacraft_saved_palettes_v1"
PROPORTION_KEY = "chromacraft_palette_style_proportions_v2"


def krita_data_dir() -> Path:
    """Krita's per-user data folder on every platform."""
    try:
        from krita import Krita

        location = str(Krita.getAppDataLocation() or "")
        if location:
            return Path(location)
    except Exception:
        pass
    env = os.environ
    if os.name == "nt":
        base = env.get("LOCALAPPDATA") or env.get("APPDATA")
        if base:
            return Path(base) / "krita"
    elif sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "krita"
    xdg = env.get("XDG_DATA_HOME")
    if xdg:
        return Path(xdg) / "krita"
    return Path.home() / ".local" / "share" / "krita"


def default_data_dir() -> Path:
    override = os.environ.get("CHROMACRAFT_DATA_DIR")
    if override:
        return Path(override)
    return krita_data_dir() / "chromacraft"


class PaletteStorage:
    def __init__(self, data_dir: typing.Optional[typing.Union[str, Path]] = None) -> None:
        self.data_dir = Path(data_dir) if data_dir else default_data_dir()
        self.path = self.data_dir / "state.json"
        self._data: typing.Dict[str, typing.Any] = {SAVED_KEY: [], PROPORTION_KEY: {}}
        self.last_error: typing.Optional[str] = None
        self.load_failed = False
        self.load()

    def load(self) -> None:
        self.last_error = None
        self.load_failed = False
        try:
            with self.path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                self._data = data
            else:
                self.load_failed = True
                self.last_error = "The state file does not hold a JSON object."
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as exc:
            self.load_failed = True
            self.last_error = str(exc)
            self._data = {SAVED_KEY: [], PROPORTION_KEY: {}}
        if not isinstance(self._data.get(SAVED_KEY), list):
            self._data[SAVED_KEY] = []
        if not isinstance(self._data.get(PROPORTION_KEY), dict):
            self._data[PROPORTION_KEY] = {}

    def _write(self) -> bool:
        self.last_error = None
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            if self.load_failed and self.path.exists():
                backup = self.path.with_name(self.path.name + ".corrupt")
                try:
                    if not backup.exists():
                        shutil.copy2(str(self.path), str(backup))
                except OSError:
                    pass
            fd, temp_name = tempfile.mkstemp(prefix="state-", suffix=".json",
                                             dir=str(self.data_dir))
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump(self._data, handle, ensure_ascii=False, indent=2)
                os.replace(temp_name, self.path)
            except Exception:
                try:
                    os.unlink(temp_name)
                except OSError:
                    pass
                raise
            self.load_failed = False
            return True
        except OSError as exc:
            self.last_error = str(exc)
            return False

    @staticmethod
    def _valid_item(item: typing.Any) -> bool:
        if not isinstance(item, dict):
            return False
        colors = item.get("colors")
        if not isinstance(colors, list):
            return False
        if not all(isinstance(value, str) and value.startswith("#")
                   and len(value) in (7, 9) for value in colors):
            return False
        return True

    def load_saved_palettes(self) -> typing.List[typing.Dict[str, typing.Any]]:
        items = self._data.get(SAVED_KEY, [])
        if not isinstance(items, list):
            return []
        return [item for item in items if self._valid_item(item)]

    def save_saved_palettes(self, items: typing.Sequence[typing.Mapping[str, typing.Any]]) -> bool:
        self._data[SAVED_KEY] = [dict(item) for item in items][:20]
        return self._write()

    def load_proportion_settings(self) -> typing.Dict[str, typing.Any]:
        settings = self._data.get(PROPORTION_KEY, {})
        return dict(settings) if isinstance(settings, dict) else {}

    def save_proportion_settings(self, style_key: str, proportions: typing.Sequence[int]) -> bool:
        self._data[PROPORTION_KEY] = {
            "style": style_key,
            "proportions": [int(value) for value in proportions],
        }
        return self._write()
