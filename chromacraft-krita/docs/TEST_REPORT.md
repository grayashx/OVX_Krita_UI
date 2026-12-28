# ChromaCraft Test Report

Date: 19-20 December 2026
Environment: Krita 6.0.4.1 (Qt 6.11.2), Linux, headless offscreen/minimal and
one xcb attempt on `DISPLAY=:0`.

## 1. Krita crash investigation

Finding: a test-only plugin was left installed and enabled in the user's real
Krita profile.

- `~/.local/share/krita/pykrita/ccprobe` and `ccprobe.desktop` existed.
- `~/.config/kritarc` had `enable_ccprobe=true` under `[python]`.
- `tests/krita_probe/__init__.py` starts a timer in `setup()` and runs the
  full UI test 5 seconds after plugin load. It creates a `ChromaCraft Test`
  document, opens and closes ChromaCraft, edits the Palette Docker, and in
  `finally` calls `QApplication.quit()`.
- `/tmp/chromacraft_test/results.json` (mtime 19 Dec 18:39) recorded
  `app_data_location: "/home/omnidesk/.local/share/krita"` and a test
  document `ChromaCraft Test`. This is the user's real profile, so the probe
  did run inside the user's Krita session.
- Result: Krita quit or crashed shortly after launch. Earlier sessions also
  showed `KRITA DID NOT CLOSE CORRECTLY`.

Action taken:

- Deleted `ccprobe` and `ccprobe.desktop` from the user's real pykrita folder.
- Removed `enable_ccprobe=true` (and temporary `enable_ccdbg=true`) from
  `~/.config/kritarc` and the test config.
- Checked installed `chromacraft` and `canvasstudio` against the project
  source with `diff -rq -x __pycache__`: no differences.
- Confirmed the real pykrita folder now has only:
  `canvasstudio`, `chromacraft`, `chromacraft.desktop`,
  `kritapykrita_canvasstudio.desktop`, `omnicolor`, `omnicolor.desktop`,
  `shellui`, `shellui.desktop`, `tela`, `tela.desktop`, `theme_creator`,
  `theme_creator.desktop`.

## 2. `+` button location

Change: the old `add_chromacraft_plus(bars)` call on the main controls bar is
removed. `canvasstudio/core/chromacraft_plus.py` now exposes
`attach_chromacraft_plus(panel)`. `MainControls.panel_for()` calls it for
`role == "color"`, i.e. the pinned panel with `Wide Gamut Color Selector` and
`Palette` tabs. The button is a native `QToolButton` placed with
`tabs.setCornerWidget(button, TopRightCorner)`.

Check: standalone PyQt6 offscreen test (system Python 3, Qt offscreen
platform, with `open_chromacraft` stubbed):

- Button objectName `chromacraftOpenButton`, text `+`, tooltip
  `Open ChromaCraft`, accessible name `Open ChromaCraft`.
- The button is the tab widget's top-right corner widget.
- Tab labels stayed `["Wide Gamut Color Selector", "Palette"]`.
- `button.click()` called `open_chromacraft` once.
- Calling `attach_chromacraft_plus` a second time returned the same button and
  added no duplicate.

Source check by reading: the button is not added to `MainControls.body_layout`
or any `FloatingSurface.body_layout`, and not to the Palette Docker widget.
`palette_docker_integration.py` is deleted.

## 3. ChromaCraft window behaviour

Source check by reading `chromacraft_window.py`:

- `ChromaCraftWindow` is a `QWidget` with `Qt.WindowType.Window` and no
  parent.
- `ChromaCraftController.open()` creates one window and raises it on later
  calls.
- `closeEvent` and `WA_DeleteOnClose` allow a new window after close.

Earlier probe run (19 Dec 13:30, before the `+` move) verified the ChromaCraft
window UI: 9 harmony modes, style controls, responsive flags, exports, saved
palettes, close/reopen window. Those results are kept in
`/tmp/chromacraft_test/out/results.json` from that run.

## 4. Import save flow

Source changes in `chromacraft/krita_bridge.py`:

- `_switch_palette_docker` now invokes the chooser slot
  `setCurrentResource(QString)` with the target palette filename, then the
  name, before falling back to row selection. The old `activate(QModelIndex)`
  call was wrong for `KisResourceItemChooser`.
- `_save_via_docker` clicks `bnSavePalette`; if the label still starts with
  `*`, it invokes the docker slot `slotSavePalette` and then tries save
  actions.
- `import_palette` sets `save_method = "palette docker"` only when that path
  reports success. Other paths report `libkis` or `direct file`.

Earlier probe run (pre-change) showed imports added the ChromaCraft group and
saved through the `direct file` fallback, but the Palette Docker switch
returned False, so `save_method` was not `palette docker`. The new code was
not live-verified in Krita in this session.

## 5. What was not verified

- Live Krita UI for the moved `+` button and the ChromaCraft window opening
  from it. Headless Krita runs (offscreen and minimal) kept the main window
  hidden with 0 dockers, and an xcb run on `DISPLAY=:0` timed out at 100 s
  under system load (load average about 8, low free memory).
- Palette Docker switching/saving after the `krita_bridge.py` change.
- Screenshots of the new Colour panel tab bar.

## 6. Syntax and sync checks

- `ast.parse` passed for `canvasstudio/__init__.py`,
  `canvasstudio/core/chromacraft_plus.py`,
  `canvasstudio/controls/toolbar.py`,
  `chromacraft/krita_bridge.py`, and `tests/krita_probe/__init__.py`.
- Installed copies in `~/.local/share/krita/pykrita/` match the source tree
  (`diff -rq -x __pycache__`, no output).
