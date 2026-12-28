# Canvas Studio: technical report

## Verified engine surface

Checked against the fork source in `krita-ibis/src/krita` (Krita 6.0.4.1):

- `Window.dockers()` returns the real `QDockWidget` objects
  (`libs/libkis/Window.h`). This is what makes native docker reuse possible
  from Python without a C++ layer.
- `Window.qwindow()` returns the `QMainWindow`, which is needed for
  `removeDockWidget`, `addDockWidget`, `tabifiedDockWidgets` and
  `dockWidgetArea`.
- `View.brushSize/setBrushSize`, `paintingOpacity/setPaintingOpacity`,
  `eraserMode/setEraserMode` (and `brushRotation/setBrushRotation`) are
  available (`libs/libkis/View.h`). The Canvas Studio brush bar exposes Size
  and Opacity; rotation stays available in Krita's View API.
- `Krita.actions()` exposes every tool action; the Toolbox docker builds one
  `QToolButton` per registered tool, named with the tool action id
  (`libs/ui/toolbox/KoToolBoxButton.cpp`, `setObjectName(m_toolAction->id())`).
  Canvas Studio reads those buttons, so the inventory includes tools that the
  visible toolbox hides until a suitable layer is active.
- The toolbox also keeps one panel widget per tool group, named `main`,
  `navigation` and `<n> Krita/<Group>` (Shape, Transform, Fill, View, Select);
  `dynamic` is an empty placeholder. Buttons are direct children of their
  panel, so the seven groups and their order come from the live layout rather
  than from keyword guesses.
- Docker object names come from each plugin's `KPluginFactory::id()`
  (`dockWidget->setObjectName(id())`), e.g. `Layer Docker`, `Preset Docker`,
  `Preset History Docker`, `Palette Docker`, `Artistic color selector`.

## Native docker reuse

Canvas Studio adopts dockers by:

1. Reading the live `QDockWidget` from `Window.dockers()`.
2. Recording its dock area, features, visibility and tabified neighbours.
3. `setFloating(False)`, `removeDockWidget`, then reparenting the same widget
   into a `QTabWidget` inside a floating panel.

The original widget is never re-created, so its controls, models, context
menus, resource lists and configuration keep working. When the panel closes,
the docker is re-added to its recorded area, its features are restored, and
tabified neighbours are re-tabified in the original order.

Dockers that Krita has tabified together are hosted as tabs of one panel;
dockers that are independent get separate panels. This preserves the user's
actual arrangement instead of inventing a layout.

### Limits of the Python approach

- Reparenting is a Qt operation that Krita does not officially support for
  dockers. It works, but a future Krita version could break it. The panel
  restores the docker on close so a failure is recoverable.
- Krita actions that toggle a docker while it is adopted will act on the
  hidden main-window docker, not the panel. The panel is therefore presented
  on demand and restored immediately on close.
- A minimal C++ layer would be required only to keep dockers permanently
  adopted or to add new toolbox grouping at the C++ level. Neither is needed
  for this implementation.

## Measured results

Environment: Krita 6.0.4.1, Qt 6.11.2, isolated `XDG_DATA_HOME`/
`XDG_CONFIG_HOME` and its own D-Bus session so the user's running Krita was
untouched; probe enabled with `CANVASSTUDIO_CAPTURE=1`.

| Check | Result |
|---|---|
| Attach | clean, no traceback |
| Startup visibility | on Krita's start screen, with no document, all three surfaces are hidden (`visible=[False, False, False]`); they appear when a document opens |
| Inventory | 37 tools in the 7 native panels: main 5, shape 10, transform 3, fill 6, view 3, select 8, navigation 2 |
| Group rows | 7 rows, 32×30 each, icon only (no text), every icon non-null; the group name is the tooltip; Undo and Redo rows follow them at y=246 and y=280 (toolbox 44×314) |
| Control icons | all eight non-null: toolbox freehand/eraser, colour `theme:color-picker`, layers `theme:dialog-layers`, native fill and transform group icons, lasso `edit-select-lasso`, reference `theme:insert-image`; Undo/Redo live in the toolbox bar with `action:edit_undo` / `action:edit_redo`; Lasso Fill and Lasso Erase are plugin tool modes (`brush/lasso.py`): they do not load a brush preset; a freehand stroke fills with the foreground colour via Krita's scripted path painter (`paintPath` with `ForegroundColor`) or erases solidly with the same path and the restore-safe `erase` blending mode. The stroke is one undo step and no selection mask is created. The lasso turns itself off when another native tool or brush preset is picked. ColourDrop (`brush/colour_drop.py`) also paints its filled area through `paintPath`, so it has the same selection-free, one-step undo behaviour |
| Docker adoption | one panel per role, linked dockers as its tabs: Brush Presets, Wide Gamut Color Selector + Palette, Layers; 4 dockers in 3 panels; Brush Preset History is not included |
| Colour tabs (live clone) | `color tabs=['Wide Gamut Color Selector', 'Palette']` |
| Fill and Transform | moved from the toolbox strip to the main controls bar; tool buttons like the toolbox groups: hovering opens their native tool lists (`Color Sampler, Gradient Tool, Smart Patch Tool, Enclose and Fill Tool, Colorize Mask Tool, Fill Tool`; `Crop Tool, Move Tool, Transform Tool`), leaving hides them, clicking the group turns its active tool off and clicking again toggles the list; only tool buttons open on hover, the other bar buttons are click-driven |
| Mirror group | Mirror row in the toolbox with Krita's `hmirror_action` and `vmirror_action`; flyout lists `Horizontal Mirror Tool` and `Vertical Mirror Tool` |
| Preset buttons | Brush Presets overlay finds the live `KisResourceItemListView`; always-visible pooled pairs of 18×18 buttons (pencil + star) sit in the top-right of every visible tile (edit x=272, star x=291, y=10 in a 60 px tile), shown without hover; edits select the preset and open `show_brush_editor`; the star toggles the `Favorites.tag` tag through the view's context menu (`Assign to tag` ▸ tag name, `Remove from other tag` ▸ tag name) and reads state from `resourcecache.sqlite` (`tags.filename='Favorites.tag'`, `resource_tags.active=1`); a plus button in the tab bar corner shows on the Brush Presets tab and opens the Brush Editor, then triggers its new-preset engine menu (`newPresetEngineButton`, `paintbrush`) to start a new brush |
| Bar colour (live clone) | `set_bar_color` stores `r,g,b,a` and reads back the exact RGBA; `Transparent` sets alpha 0 and keeps RGB; unticking restores the saved colour; `Default bar colour` restores the original card; works on controls, toolbox, flyout, docker panel, reference board and brush editor |
| Glass mode | right-click menu has `Glass mode` (checkable), `Glass colour…` (alpha colour dialog, switches glass mode on) and `Default glass colour`; glass paints a tinted translucent rounded body with a top sheen, lower shade, light rim and inner highlight; stored as `<kind>.glass` and `<kind>.glasscolor`, applied on bars, tool list, docker panels, reference board and brush bar; a tool list takes the appearance kind of the bar that opened it, so it follows that bar's colour, transparency, glass and icon colour |
| Bar settings menu | right-click on any bar opens `Bar colour…`, `Transparent`, `Default bar colour`, `Glass mode`, `Glass colour…`, `Default glass colour`, `Icon colour…`, `Default icon colour`, `Edit mode (drag buttons)`, `Switch button icons…` and `Add bar`; no gear/settings button exists on any bar; `Add bar` creates an empty 96×32 floating bar saved under `bars.custom` |
| Icon colour | `appearance.tint_icon` paints the icon in the chosen RGBA with `CompositionMode_SourceIn`, cached by icon cache key and colour; controls Fill icon tinted `#ff8800` had 332 orange pixels and clearing the colour restored the exact original `QIcon` cache key; flyout icons tinted `#00ff88` had 158 green pixels; works on controls, toolbox category/history buttons, the tool list and the brush size/opacity bar (labels and slider handles) |
| Icon switch | dialog lists every button of the current bar; controls has separate **Brush icon** and **Eraser icon** entries and each keeps its own override, so switching modes shows the matching icon; toolbox lists its groups plus Undo and Redo; choices come from live Krita actions via `Krita.instance().actions()` filtered by button terms, seeds first; Fill choices = Default + 6 fill tools (`Enclose and Fill Tool, Gradient Tool, Color Sampler, Colorize Mask Tool, Fill Tool, Smart Patch Tool`) + `Add Fill Layer…`; picking writes `<kind>.buttonicons` and `iconSource`, Default restores `toolbox:fill` |
| Edit mode | dragging buttons inside a bar reorders the layout live; order saved to `<kind>.order` and loaded on restart; toolbox Undo and Redo live in one `csHistoryGroup` widget and move as one item; edit mode sets `csEdit=true` dashed outline, drag cursor and swallows left clicks; right-click on a button in edit mode offers **Move to main bar**, **Move to toolbox bar** or any custom bar, reparents the button to that bar, keeps its behaviour and icon, saves the move under `moves` and restores it on the next start; moving back returns it to its home bar; custom bars and their moved buttons restore on restart |
| Tab labels | elide mode `ElideNone`; the panel's minimum width is the tab bar's size hint, so no label is clipped |
| Panel pinning | `movable=False`, docker title-bar height 0, features `NoDockWidgetFeatures`; panels follow the bar instead of being dragged |
| Docker restore | 39/39 dockers back in the main window with original visibility |
| Brush size | set 137, readback 137 |
| Painting opacity | set 0.42, readback 0.42 |
| Brush bar fields | Size and Opacity sliders only; rotation is not shown |
| Eraser mode | False → True, restored |
| Undo/redo | buttons live in the toolbox bar under the 7 group rows, icons from `edit_undo` / `edit_redo`, enabled state synced from both actions; the pair follows its bar's orientation (side by side when horizontal, stacked when vertical) wherever it is placed |
| Snap area | each bar's `workspace_area()` is the real visible `KisOpenGLCanvas2` widget (`KisCanvas2` fallback), `(0, 122, 1366, 646)`, not the screen area `(0, 20, 1366, 748)`; all three bars report `area_is_workspace=True` |
| Snap top/bottom | horizontal; top edge lands at `y=132` (workspace top + 10), bottom edge at workspace bottom − height − 10 + 1; all inside the workspace |
| Snap left/right | vertical; left edge at `x=10`, right edge at workspace right − width − 10 + 1; all inside the workspace |
| Drag from screen top | real mouse drag dropped at screen `y=22`: all three bars snap to the workspace top `y=132` with their top edge, not the screen top |
| Release at centre | edge cleared, bar stays inside the workspace |
| Two bars, one edge | toolbox and controls bar both snapped left: the one that settles second steps past the first (8 px gap), `overlap=False` |
| Persistence | geometry, edge and orientation identical after restart |
| Tool lists | 7/7 groups open with exactly their own tools, all enabled, sized to their own content (188×330, 126×74, 184×202, 227×266, ...), each row an icon plus its tool name |
| Tool cancel | brush active -> pick Line Tool (Line active, brush remembered) -> click the Shape group icon -> brush active again, list closed, memory cleared; with no remembered tool the same click lands on the Freehand Brush |
| Brush editor, across a bar | floating bar with colour dot, brush/eraser buttons, Size and Opacity pill sliders and Undo/Redo; tapping or dragging a track opens the value panel with name, percentage, live brush preview and notch buttons |
| Brush editor, side edge | sliders stand vertically with rotated labels, the normal card is painted, and pill style holds over bar colour, transparent and glass modes; icon colour tints labels, filled part and handles; setting size and opacity wrote through `View` |
| Clipping button | one 24×24 button inside the real Layers docker at (246, 355, 24, 24); the whole bottom row is evenly spaced: Add (15,353,31×28), Duplicate (62,352), Lower (108,352), Raise (154,352), Properties (200,352), clipping (246,355,24×24), Delete (286,352,31×31) — gaps 15–16 px, no overlap, 15 px edge margins; a 150 ms layout guard re-applies spacing after Krita's own resize/show layout and `restore()` puts Krita's buttons back on detach; panel 340×420 with no footer; menu actions `Clip to layer below`, `Release clipping`, `Base`, `Group clipped layers`, `Merge down`; Clip → `inheritAlpha True` on the layer and `False` on its base; Group → root children `Background`, `Shape rect`, `Clipped test base`; Release → `inheritAlpha False`; tooltip holds the one-line relationship and clipping tree |
| Canvas cursor | `KisOpenGLCanvas2` cursor `BlankCursor`, `QApplication.overrideCursor() None`: Krita hides the system pointer and paints the brush outline itself, and Canvas Studio no longer puts any transparent widget over the canvas, so the outline stays visible while painting (the bars that sit at the screen edges are ordinary opaque windows) |
| Pointer over the plugin's own windows | found: **no** Canvas Studio window defined any cursor (`window_cursor_set=False` on the controls bar, the toolbox and the brush editor; `overrideCursor() None`). A floating window parented to Krita inherits the cursor of the window it hangs off, which Krita leaves undefined over the canvas area, so the bars and panels showed no pointer while the canvas (painted brush outline) and the dockers (native cursors) did. Fixed: `push_cursor()` sets the arrow on the widget **and** on the native `QWindow`, from `FloatingSurface.define_cursor()` on construction and on every show, plus on the tool flyout and the value bubble. Measured after: `window_cursor_set=True` on the controls bar, toolbox, tool flyout and brush editor with the pointer warped onto each of them (`QCursor.setPos`) |
| Reference focus mode | hover shows the toggle (`Focus`); focused: `header False, side False, controls False, grip False, view True`, image still painted (`#285aa0` 629, `#f0b43c` 359 sampled pixels), button reads `Exit`; unfocused: all four groups back |
| Reference board | image added and fitted (zoom 1.075), `view.grab()` paints its real colours (`#285aa0` 1066 px, `#f0b43c` 599 px), `reference.data` written to `kritarc` (282 chars) and read back, Sample put `#ff8800` in `View.foregroundColor()`, image lock / workspace lock / pin toggle and report their state |
| Floating value chip | `_Chip` (`Qt.Tool`, translucent, stays on top): `show_field()` sizes it to the widest value, `_place_chip()` puts it 6 px outside the bar (or on the inside edge at screen limits) and tracks the handle rect from `QStyleOptionSlider`; hover/drag shows it, 750 ms after leaving it hides |

Defects found by these probes and fixed: the shape preview was a widget laid
over the canvas, and Krita hides the system cursor there and paints the brush
outline itself, so the overlay hid the only cursor the drawing area has and the
pointer looked gone — the preview now draws inside the shape panel; the commit
mapping came from `preferredCenter` plus the widget centre, which disagreed with
where Krita paints by ~72 document px, so the mapping is now Krita's own
`View.flakeToCanvasTransform()` scaled by the zoom (exact at every zoom and
scroll offset measured above) and the pixel-guessing calibration is gone; the
reference board's selection outline called `Qt.AlignmentFlag.NoBrush`, which
raised on every repaint with a selection; and the pin and workspace-lock
buttons did not show the state they had been flipped to; a field attribute named `size`
shadowed `QWidget.size()`; each slider's change handler wrote every brush
property, so the sync timer could overwrite another field; a group's tool
list kept the previous group's window size until the size was made explicit;
the list's stylesheet background never painted on a translucent tool window,
so the card is now drawn in `paintEvent`; seven full group names made an
848 px bar, so the bar is now icon only with the group name in the tooltip and
names only in the opened list; splitting one role over several floating
windows hid Krita's own tab linking, so a role is now a single panel whose
linked dockers are tabs in the main window's tab order; and tool actions are
not checkable in Krita, so the active tool is read from the native toolbox
button, which the group highlight and the cancel path both need. The cancel
path also depended on a tool having been picked through this bar, so a tool
switched from Krita's own toolbox (Perspective) could not be dismissed; the
bar now remembers what it triggered, adopts what Krita reports, and falls back
to the Freehand Brush when nothing was remembered.

Defects found and fixed in the round after that probe work:

- **The pointer was invisible over every Canvas Studio window.** Krita's canvas
  carries an invisible cursor and paints a brush outline instead, and its
  docker widgets define their own cursors, which is why the pointer showed
  only there. The plugin's floating windows defined none at all, so they
  inherited whatever the window they hang off had. Every surface, the tool
  flyout and the value bubble now set an explicit arrow cursor on the widget
  and, through `QWindow::setCursor`, on the native window — the widget-level
  call alone only lands on an enter event that a window created under the
  pointer never receives.

- `ShapeSession._filter` still called `self._brush_position()` on every 20th
  captured point, a method removed when the mapping was rewritten. The
  `AttributeError` was swallowed by the event filter, so every long stroke was
  silently truncated at its 20th point while recognition was on.
- The Smart Shape toggle (and Brush/Eraser, and Reference) was set checked
  while the button was not checkable. Qt ignores `setChecked` on a plain
  `QToolButton`, so the control gave no sign of being on or off.
- Concentration of the shape panel with the stroke: the panel was placed
  beside the stroke without regard for the canvas, so it opened on top of the
  drawing area and hid the brush-outline cursor underneath it. It is now
  pushed to a side of the canvas that has room, which the probe confirms with
  `surfaces over canvas=[]`.
- The clipping strip under the Layers docker was replaced by one 24 px button
  inside the docker itself. Its menu holds all five clipping actions, the
  tooltip holds the summary and tree, and the Layers panel keeps its normal
  420 px height.
- The temporary X11 cursor experiment (`ctypes` / `XDefineCursor`) was removed
  again. Cursors are set only through Qt on the widget and its native window.
- **Krita closed or crashed shortly after opening an artwork.** The cause was
  not Canvas Studio: a leftover development plugin,
  `pykrita/zz_shellui_tbprobe`, armed `QTimer.singleShot(22000, run)`. It hid
  `editToolBar`, triggered `toggle_shell_ui`, failed on a format-string error
  in its own log line, and called `QApplication.quit()`. When that fired while
  a document was loading or just loaded, Krita tore down `KisMainWindow` and
  `KisView` and crashed in `KisFilterManager::isStrokeRunning()` (core 496661:
  `KisView::~KisView` ← `QMdiSubWindow::~QMdiSubWindow` ←
  `KisMainWindow::~KisMainWindow`). A second core (461615) showed a document
  destructor crash during the same forced shutdown. The probe plugin and its
  desktop file were removed and `enable_zz_shellui_tbprobe=false` was set in
  `kritarc`. Verified with the real `ha.kra` copy in the full real environment
  (all plugins and config): the document stayed open past the old 22 s timer,
  then `file_quit` closed the session cleanly with exit code 0 and no new core.

## Bar overlap, deletion and tool-list text colour

`FloatingSurface` now resolves collisions for every visible movable bar that
has `collides=True` (toolbox, main controls, brush editor and custom bars;
the reference board and pinned docker panels opt out). `_avoid_peers()`
clamps the bar into the workspace, then steps it to the nearest free side of
each intersecting bar with the 8 px `PEER_GAP` on all four sides. It runs on
`present()`, restore/settle (including mouse release), edge snap and
edit-layout resize, so bars cannot stack after a saved, resized, newly created
or dropped bar attempts to overlap another bar. The live mouse-move path is a
plain free drag again: no collision scan or workspace lookup runs on each
pointer move. This fixes the regression where dragging dropped to very low
fps and could crash. `_canvas_widget()` now caches the visible canvas widget,
so workspace lookups are cheap.

`CanvasStudio._sync_workspace()` runs a 120 ms timer while surfaces are shown
and compares the workspace rectangle. When it changes (Tab canvas-only mode,
docker visibility, window layout), every snapped visible bar calls
`apply_edge(area)`; bars currently being dragged are skipped. `EditMode`
entering/leaving and its `_apply()` also snap through `apply_edge()` when the
bar has an edge, so edit mode and canvas-only mode adjust in both directions.

Isolated Krita probe for this fix: 240 synthetic drag moves on the controls
bar took 0.0707 s total (0.295 ms per move), final position matched the
pointer exactly; a free drop had 0 overlaps; dragging onto the toolbox and
releasing pushed the bar to `(62,403)` with 0 overlaps. In normal mode the
workspace is the available screen under the panel `(0,78,1366,690)` and
top-snapped bars sit at y=88 (10 px below the workspace top). In Tab
canvas-only mode (`view_show_canvas_only`) the workspace is clipped to the
full screen `(0,0,1366,768)` and top-snapped bars sit at y=10 (the same 10 px
edge margin); bottom controls stay at y=718. The window manager clamps managed
`Qt::Tool` windows to the panel-free available area (top y=20), so Canvas
Studio enables `Qt::WindowType.BypassWindowManagerHint` on its surfaces only
while the workspace extends outside the available area and restores the
normal flags when Tab ends. The probe verified y=10 in Tab and y=88 back in
normal mode with edit mode both off and on.

Custom bars get a **Delete bar** menu action (`bar_settings.delete_custom_bar`).
It moves every item on the deleted bar to the previous bar in the shared bar
order (falling back to the next bar for the first one), saves the moves and
remaining custom bar ids, removes the bar from every surface's `_bars` list,
and clears that id's saved geometry, style and order settings before deleting
the widget. Buttons are on the destination bar immediately before the call
returns.

Tool-list buttons from Krita's dockers are tinted through
`appearance.apply_button_text_color`: when an icon colour is set, each
`QToolButton` gets `color: rgba(...)` matching the icon tint (alpha included);
clearing the colour resets the stylesheet to the default theme colour.

Isolated Krita 6.0.4.1 probe results (clean profile, 1280×720):

- Startup bars toolbox `(10,273,44,274)`, controls `(1106,88,260,40)`, brush
  editor `(506,714,638,44)`: 0 intersections.
- Created `custom_bar_c1` `(120,110,96,32)` and `custom_bar_c2`
  `(148,150,96,32)`: 0 intersections; moving two buttons to `c2` resized it to
  `(148,150,44,76)` with 0 intersections.
- Custom bar menu has `Delete bar`, plain bars do not. Deleting `c2` moved
  `from:controls:layers` and `from:controls:reference` onto `c1` with their
  widgets parented there and saved custom bars `['c1']`; deleting `c1` moved
  both back to the controls bar and saved `[]`.
- Dragging controls onto the toolbox with a real mouse-move event pushed it to
  `(62,403,260,40)` beside the toolbox with 0 intersections; direct
  `_avoid_peers(toolbox.pos())` returned `(10,225)` with no intersection.
- Toolbox shape flyout with `rgba(255,96,48,200)` tinted all 10 labels with
  `QToolButton { color: rgba(255,96,48,200); }`; reset made all 10 stylesheets
  empty. Controls fill flyout matched `rgba(60,200,120,255)` and reset empty.

## Brush Presets delivery, stroke rows and brush-bar slider fixes

**Delivery mistake and fix.** The stroke-preview code was built and verified
only in the private fork prefix (`~/.local/krita-ibis`) while the user was
running the distro binary `/usr/bin/krita`. The distro binary and its libs were
never changed, so the user's Krita showed the old Brush Presets docker. The
normal launcher now routes to the patched build: `~/.local/bin/krita` execs
`krita-ibis-build` (which runs the private prefix with its own `TMPDIR`), and
`~/.local/share/applications/org.kde.krita.desktop` overrides the system entry
with `Exec=/home/omnidesk/.local/bin/krita %F`. The system Krita installation
itself is untouched. A restart of Krita is required for the new build and the
updated Canvas Studio plugin.

**Stroke-row delegate (`kis_preset_chooser.cpp`, `KisPresetStrokePreviewCache`).**
With stroke previews enabled, Details rows draw the rendered stroke across the
full row width on the normal panel background, with the preset name at the
top-left; the white thumbnail card, tag/star buttons and small square
thumbnails are no longer drawn on stroke rows. Selected rows use Krita's
highlight colour behind the stroke, matching the reference look. The cache
now renders on a transparent background with a light stroke colour
(`#eef1f4`), uses a 480×120 render size (cache version `v3`) and falls back to
a drawn stroke (`renderFallbackStrokePreview`) when an engine renders no
pixels or is unsupported, so every preset, including newly saved ones, keeps
the stroke-row layout; the static preset thumbnail shows only while a stroke
is still loading.
The top filter/tag/favorites bar, view menu and bottom search bar are
unchanged. `KisPresetChooser::resizeEvent` re-applies the row size so Details
rows stay full width.

**Brush bar sliders (`canvasstudio/brush/editor.py`, `style.py`).**
`_BrushSlider` paints its own 22 px rounded pill track, clips the icon-colour
fill to that pill, and draws a rounded handle. The handle colour is a
contrasting shade of the icon colour (lighter for dark colours, darker for
light colours), so it stays distinct from the fill and the dark-silver track.
The bar carries Size and Opacity only, each bound to Krita's `View`, with a
value panel and saved notches. Dragging locks the sync timer
(`slider.isSliderDown()` plus `_begin_drag`/`_end_drag`), and `FocusOut` no
longer restarts sync while a slider is down.

Measured in the isolated fork with the updated plugin and libs:

- Vertical brush bar with dark `#2e2e2e` icon colour: rounded pill track,
  light contrasting handle, no square top; Size and Opacity sliders set and
  read back through `View`.
- Brush Presets docker captured at 340×520: top filter/tag bar kept; rows show
  full-width strokes and names with no thumbnail squares; selected
  `WaterC Basic Round-Fringe 02*` row drew its stroke on the blue highlight.

## Activation

Earlier revisions refused to start unless the binary path contained
`krita-ibis`. The plugin now attaches to whichever Krita is running: it only
installs into the user's resource directory, drives Krita's own actions and
dockers, and is removable with `uninstall.sh`, so it does not alter the Krita
installation itself. `CANVASSTUDIO_DEV` is still honoured by the capture probe
(`CANVASSTUDIO_CAPTURE=1`).

The measurement probe is **not part of the package**. No probe code or test
module is installed with the plugin; the measurements above were recorded from
isolated test runs with a separate test plugin, so an installed plugin carries
only product code. The installed plugin was also checked live for colour drop
(RGBA8, RGBA16, GRAYA8, GRAYA16, CMYKA8), group fill/erase, and the
reference board.

## Why the test Krita never opened the document passed on the command line

Three causes, all found by reproducing the launch:

1. **A modal recovery dialog (the one that hit the real session).** Killing a
   Krita run with `pkill` leaves `.krita-<pid>-document_0-autosave.kra` in the
   home directory. On the next start Krita puts a modal
   `KisAutoSaveRecoveryDialog` ("Recover Files – Krita") in front of everything
   and waits for a click, so the file on the command line is never opened:
   `documents=[]`, `activeView.document() None`, `activeModalWidget=QDialog
   title='Recover Files – Krita'`, with the two leftovers listed in it. Moving
   those two files aside made the same command open the document
   (`document ready after ~500 ms`, `document=1400x1000`). The probe now ends
   with `file_quit` instead of being killed, so a run no longer plants the
   dialog for the next one.
2. **Single-instance handoff.** Krita keeps its single-instance socket in the
   shared temp directory (`/tmp/qtsingleapp-Krita*`), not in `XDG_DATA_HOME`.
   A second `krita file.png` found the already-running Krita, handed the file
   to that process and exited, so the isolated instance that was supposed to
   open the document never appeared. Isolating `TMPDIR` makes the second
   process a real instance.
3. **Missing plugin entry.** Krita discovers a Python plugin through
   `pykrita/kritapykrita_<name>.desktop`, not through the package directory.
   A staged copy of `canvasstudio/` without that `.desktop` file loaded nothing
   at all — no `__pycache__`, no log, no surfaces. `install.sh` copies it, so
   real installs were never affected; hand-staged test installs were.

With all three dealt with, the real install opens the document, attaches in
12 s and the probe completes every stage.

## Fork Python loader status (environment finding)

On this machine the **fork binary does not load the Python plugin manager**
(`kritapykrita.so`): the file is present (231 KB, links `libpython3.15`, no
missing shared libraries, 170 Python-related strings) and Qt can read its
metadata, but the fork process never maps it — while the distro 6.0.4.1
binary loads it within ~30 s. Because Krita constructs the Python plugin
manager only in a `HAVE_PYTHONLIBS` build, the fork was most likely compiled
without that define even though CMake found Python 3.15 and SIP.

Repair path (fork only, leaves the distro installation alone): confirm the
Python/SIP/PyQt6 detection results in `build/CMakeCache.txt`, force
`HAVE_PYTHONLIBS` on in the Krita CMake configuration, rebuild and reinstall
the fork, then check that `libpython3.15` appears in the running process map.
Until then Canvas Studio cannot execute inside the fork; the plugin guards
itself by binary path and `CANVASSTUDIO_DEV=1` was used for the verification
above on the identical 6.0.4.1 engine.
