# Shell UI plugin — install and final report

## 1. Install

The plugin is already copied to the Krita user folder on this machine:

- `~/.local/share/krita/pykrita/shellui/` (plugin code)
- `~/.local/share/krita/pykrita/shellui.desktop` (manifest)

To install it fresh (or on another machine):

```bash
mkdir -p ~/.local/share/krita/pykrita
cp -r krita-shell-ui/plugin/pykrita/shellui ~/.local/share/krita/pykrita/
cp krita-shell-ui/plugin/pykrita/shellui.desktop ~/.local/share/krita/pykrita/
```

Then:

1. Start Krita.
2. Open **Settings > Configure Krita > Python Plugin Manager**.
3. Tick **Shell UI** and click OK.
4. Restart Krita.
5. Use **Tools > Scripts > Toggle Shell UI** to switch the layout ON or OFF.

The plugin stores only one setting: `[shellui] enabled` in `kritarc`, written through
`Krita.instance().writeSetting()`. No Krita install files, resources or other config keys are changed.

To uninstall: untick the plugin in Python Plugin Manager, delete the two items above, and close Krita.

## 2. What the toggle does

Toggle ON:

- Saves a snapshot of the window: geometry/maximized state, stylesheets, every docker (title,
  features, area, floating/visible state, geometry, sizes, tab group), every toolbar, the status
  bar and the related actions.
- Applies one QSS sheet built from `SHELL_SPEC.md` tokens to the main window, mapped dockers and
  `editToolBar`.
- Shows `ToolBox` as a 66 px left rail titled `Tools`, and shows one tabbed left dock with
  `Color`, `Palette`, `RGB`, `MATERIALS`, `SYMBOLS`.
- Floats 6 dockers at the shell workspace positions: `Brush`, `LAYERS`, `TEXT`, `GRID SETTINGS`,
  `TOOL OPTIONS`, `QUICK ADJUST`.
- Hides the other 27 known dockers and the other 4 toolbars, shows `editToolBar` and the status bar.
- Temporarily caps the window height so showing the status bar does not grow the window.

Toggle OFF:

- Removes the QSS, restores all styles, titles, sizes, visibility, geometries and action states from
  the snapshot, calls `restoreState()` and `restoreGeometry()`, and returns the maximized window to
  its original size.

Errors during ON are logged and trigger an automatic restore. Log file: `~/.local/share/krita/shellui.log`.

On startup, if `[shellui] enabled=true`, the plugin waits for the first view and a settled window
(about 4 s), then applies ON. If Krita's workspace restore reverts part of the layout, it re-applies
ON and logs a warning.

## 3. Verification done (Krita 6.0.4.1, isolated test instance)

Artifacts are in `docs/screenshots/`.

| Check | Result |
|---|---|
| Action in menu | `Tools > Scripts > Toggle Shell UI` exists (`toggle-test.log` menu dump in `docs/discovery-log.txt`) |
| ON state | Checked, QSS length 12068, status bar visible, window 1366×720 maximized, 6 floating dockers at shell positions, rail 66 px, Color group 300 px (`shellui.log`, `on.png`) |
| ON → OFF → ON idempotence | ON2 vs ON diff = 0 lines (`on-vs-on2.diff`) |
| OFF restore vs baseline | Identical except stored geometry of 2 hidden dockers: `AnimationCurvesDocker` 1359×480 vs 640×480 and `TimelineDocker` 961×480 vs 640×480. Both stay hidden, all titles, areas, floating state, toolbars, window geometry, styles and actions match (`off-restored.diff`, `off-restored.png`) |
| Persistence on restart | With `enabled=true`, at 52 s after launch: QSS applied, action checked, status bar visible, 6 floating dockers, window 1366×720 (`persist.log`, `on-restart.png`) |
| Error log | 0 WARN/ERROR lines in the final toggle run |

Not tested in a live Krita session:

- Two Krita windows open at the same time (the code keeps a snapshot and action per window key).
- Closing a floating docker while ON, then toggling OFF.
- A forced exception inside ON (auto-restore path exists but was not triggered).
- The user's own Krita session; all runs used a separate test instance and temporary `kritarc` keys,
  which were restored afterwards.

## 4. Exact matches

- Toggle action in Tools > Scripts, checkable, per-window.
- Layout snapshot and restore (one known deviation below).
- Left tool rail width and position, tabbed Color/Palette/RGB/Materials/Symbols left dock.
- 6 floating dockers at shell coordinates (y offset by menu bar + top toolbar).
- Light shell QSS for menu bar, status bar, toolbar strip, rail, tabs, scrollbars, and dark/light
  panel bodies from the tokens.
- Toggle state persists across restarts.
- Tools > Scripts placement and Krita's existing dockers/toolbars/actions only; no new widgets.

## 5. Approximate matches

- `editToolBar` is docked as a full-width top row, not a floating top-right cluster. In the captured
  ON image the strip is light and empty; the Undo/Redo buttons were not visible in the capture.
  Check this in the live app.
- Quick Adjust (`BrushHudDocker`) has a minimum height of 161 px, so it is taller than the 96 px
  shell slot.
- Layer/brush count badges are not in titles (`Brush`, `LAYERS`, etc. are static).
- Canvas surround stays black and the canvas surface stays white; QSS cannot repaint Krita's canvas.
- Native OS title bar and window buttons stay.

## 6. Unmappable (no existing Krita object, not created)

- OmniPaint brand, top-right cluster container and its popups/buttons, bottom dock container and
  its buttons (Option A).
- Brush Properties as a docker (Krita's Brush Editor is a dialog), Reference panel, Selection
  Area, Transform, Vector, Frame Divider, Filters, Rulers panels.
- Rail Special Pen popup and Brush Properties button, theme/shortcut buttons, canvas chips.

## 7. Deviations from `MAPPING.md`

- Color + Materials are one docked tab group on the left (300 px, header hidden), not a floating
  window at 78,58. Qt can only tabify docked `QDockWidget`s.
- `editToolBar` is in the top toolbar area, not floated; PyQt6 `QToolBar` has no `setFloating()`.
- 27 extra dockers are hidden on ON. Two hidden animation dockers get a new stored geometry (not
  visible); all their visible state is restored exactly.
- Startup auto-ON waits for the first view plus 4 s so Krita's workspace restore does not overwrite it.

## 8. Files

- `plugin/pykrita/shellui/` — plugin (`__init__.py`, `shell.py`, `style.py`, `qt.py`)
- `plugin/pykrita/shellui.desktop` — manifest
- `docs/SHELL_SPEC.md` — shell tokens and layout spec
- `docs/MAPPING.md` — mapping and limitations
- `docs/discovery-log.txt`, `docs/discovery-dockers.md` — discovery data
- `docs/screenshots/` — test screenshots and logs
- `tests/pykrita/` — throwaway verification plugins (not needed for install)
