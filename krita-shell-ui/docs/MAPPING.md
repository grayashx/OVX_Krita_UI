# MAPPING.md

Shell element -> existing Krita object -> required changes -> confidence.

Discovery source: `docs/discovery-log.txt` (full run inside Krita) and `docs/discovery-dockers.md`.
The shell spec is `docs/SHELL_SPEC.md`.

## 0. Verified Krita facts

Machine: Krita **6.0.4.1**, Qt **6.11.2**, PyQt **6.11.0**, Python **3.15.2**, Linux, Wayland session.
The Krita binary `/usr/bin/krita` is a normal Krita 6 build.

- Main window class: `KisMainWindow`, objectName `MainWindow#1`.
- Central widget: `QStackedWidget` -> `QMdiArea` (canvas) + `KisWelcomePageWidget`.
- Toolbars found: `mainToolBar`, `editToolBar`, `BrushesAndStuff`, `customToolBar1`, `customToolBar2`.
  All are in `TopToolBarArea`; all are hidden in the measured window. Icon size 22x22.
- Menus found: File, Edit, View, Image, Layer, Select, Filter, Window, Tools, Settings, Help.
- `QStatusBar` exists, objectName empty, visible `False` (config `showStatusBar=false`).
- `QMainWindow` settings: `dockNestingEnabled=True`, tab shape `Rounded`, tab position `North` for all areas.
- Style: `breeze`, application stylesheet empty (length 0), palette dark (`Window #474747`, `Base #383838`, `Highlight #53728e`), font `Noto Sans` 10 pt.
- `Krita.instance().dockers()` returns **39** dockers. Every one was hidden in the measured window.
  The current workspace is `Big_Paint_2`; live config has `showDockers=true`, `showStatusBar=false`, `CanvasOnlyActive=false`.
  The window measured was a fresh Krita instance with a document, using the same config. The user's already-open Krita window was not inspected directly because Krita is single-instance; the plugin will snapshot each window at toggle time.
- Notifier signals present: `windowCreated`, `windowIsBeingCreated`, `viewCreated`, `imageCreated`, `viewClosed`, `imageClosed`, `configurationChanged`, `applicationClosing`.
  Not present: `activeWindowChanged`, `windowClosed`.
- `Krita.instance().windows()` exists. `Window.qwindow()` exists and returns the `QMainWindow`.
- `Window.createAction(id, text='', menuLocation='')` exists. Krita's own tests use `tools/scripts` as the script menu path. Placement in Tools > Scripts must be verified in Phase 4.
- Settings API: `Krita.instance().readSetting(group, name, default)` and `writeSetting(group, name, value)`.
  There is no `Application` class in the Python API; the prompt's `Application.readSetting/writeSetting` maps to these methods.
- Actions verified in the installed app include:
  `edit_undo`, `edit_redo`, `file_save`, `file_save_as`, `file_export_file`, `file_close`,
  `view_zoom_in`, `view_zoom_out`, `zoom_to_fit`, `zoom_to_100pct`,
  `erase_action` (checkable), `show_brush_presets`, `show_brush_editor` (checkable),
  `chooseForegroundColor`, `options_configure`, `theme_menu`,
  `view_toggledockers`, `view_toggledockertitlebars`, `showStatusBar`,
  `view_show_canvas_only`, `view_ruler`, `view_grid`, `view_pixel_grid`, `view_show_guides`,
  `wrap_around_mode`, `view_toggle_reference_images`, `mirrorImageHorizontal`, `mirrorImageVertical`.

Confidence scale: **High** = same object and close content; **Medium** = existing object, content differs; **Low** = existing object, weak match; **Unmappable** = no existing object.

---

## 1. Shell regions

| Shell element | Krita object (objectName + class) | Required changes | Confidence |
|---|---|---|---|
| App bar 38 px (brand + menus + right buttons) | Native OS title bar + `QMenuBar` (objectName `''`) | Keep native title bar. Restyle `QMenuBar` to shell colours/font. Do not merge the OS title bar and menu bar. | Low (structure differs) |
| Brand `OmniPaint` + accent dot | None | Do not create. | Unmappable |
| Menu bar File/Edit/View/Image/Layer/Select/Filter/Tools/Window/Help | `QMenuBar` existing menus | Restyle only. Keep existing menus and items. Krita also has a `Settings` menu. Krita's `Tools` menu is scripts, not the shell tool list. | Medium |
| Theme toggle (sun/moon) | `theme_menu` action; no button | No existing toolbar button. Action/menu exists. Do not create a button. | Unmappable as button |
| Keyboard shortcuts button | Krita shortcuts live in Configure Krita; no button | No existing button/action equivalent. | Unmappable |
| Window minimise / maximise / close | Native OS title bar | Keep native. QSS cannot style OS window buttons. | Unmappable (native) |
| Left tool rail 66 px | `ToolBox` `KoToolBoxDocker` (`QDockWidget`) | Move to `LeftDockWidgetArea`, width 66 px, retitle `Tools`, restyle background/border/button size/hover/selected. | Medium (region yes, tools differ) |
| Rail tool list (15 tools) | Krita `ToolBox` tool buttons | Keep Krita's tool buttons. Krita's tool set is different and larger. Do not add/remove/reorder tools. Map broad categories only: Brush, Eraser mode/action, Smudge, Transform, selection tools, Fill, Text, shape tools, Color Sampler, Pan. | Low |
| Special Pen popup (Liquify, Copy Pen, Lasso Fill, Lasso Eraser) | None in Krita's ToolBox | Do not create a popup. Krita has different tools (Multibrush, Dynamic, etc.). | Unmappable |
| Rail `Brush` properties button (settings icon) | No ToolBox button; `show_brush_editor` action opens the Brush Editor dialog | Do not create a rail button. Action exists; dialog is not a docker. | Unmappable as rail button |
| Canvas stage / grey surround | `QMdiArea` / Krita canvas view | QSS can set the `QMdiArea` background; Krita paints the canvas surface/checker itself. Cannot restyle the canvas itself. | Low |
| Canvas doc-name chip | Window title + status bar labels | No floating chip. Krita window title shows document name; status bar has labels. | Low |
| Canvas status chip (zoom, brush, sRGB) | `QStatusBar` children: `KoZoomWidget`, `KoZoomInput`, `statsBarStatusLabel`, `statsBarProfileLabel`, `memoryReportBox` | Show status bar (`showStatusBar`); content is different (zoom, memory, angle, progress, profile). | Medium |
| Top-right round cluster (container) | No single Krita widget | Individual actions exist. The cluster cannot be reproduced without new buttons/widgets. | Unmappable as container |
| Cluster: Undo / Redo | `editToolBar` -> actions `edit_undo`, `edit_redo` | Show `editToolBar`; float it at top-right if floating toolbars are acceptable; style round buttons. | Medium |
| Cluster: Quick Adjust button | `BrushHudDocker` toggle action (`toggleViewAction()`) | Float `BrushHudDocker` at the Quick Adjust slot (see panel table). | Medium |
| Cluster: Canvas operations popup | Image menu actions (`canvassize`, `imagesize`, etc.) | No popup widget. Actions exist in the Image menu. | Unmappable as popup |
| Cluster: Settings gear | `options_configure` action (Configure Krita dialog) | No existing toolbar button. Action exists. Do not create a button. | Unmappable as button |
| Cluster: More tools popup | View/Clipboard/helpers actions | No popup widget. Actions exist (`view_ruler`, `view_grid`, `view_toggle_reference_images`, `mirrorImageHorizontal`, `mirrorImageVertical`, clipboard actions, etc.). | Unmappable as popup |
| Quick bar (size/opacity above bottom dock) | `BrushHudDocker` `BrushHudDock` (On-Canvas Brush Editor) | Float at 480, 432, 316, 96; retitle `Quick Adjust`; show. It is a HUD with brush properties, not a transparent 2-slider bar. | Low / Medium |
| Bottom dock 58 px (container) | No Krita bottom docker with these buttons. Closest bottom object: `QStatusBar`. | Option A (strict): show/style `QStatusBar` for zoom/status only; bottom-dock buttons are unmappable. Option B (needs approval): add existing actions to existing `customToolBar1`/`customToolBar2` and place at bottom. | Unmappable (strict) |
| Bottom dock: Back | `file_close` action | Action exists; no bottom button. | Unmappable as button |
| Bottom dock: Brush presets | `show_brush_presets` action / `PresetDocker` | Action exists; panel mapping below. No bottom button. | Unmappable as button |
| Bottom dock: Brush/Eraser toggle | `erase_action` (checkable, Set eraser mode) | Action exists; no bottom button. | Unmappable as button |
| Bottom dock: Colour swatch | `chooseForegroundColor` action / `ColorSelectorNg` | Action/docker exists; no bottom swatch button. | Unmappable as button |
| Bottom dock: Zoom out / value / in / fit | `QStatusBar` `KoZoomWidget`/`KoZoomInput` + `view_zoom_out`, `view_zoom_in`, `zoom_to_fit`, `zoom_to_100pct` | Show status bar. Zoom exists; layout differs. | Medium |
| Bottom dock: Layers + count badge | `KisLayerBox` toggle; count badge none | Show Layers docker. The dynamic count badge cannot be added to a non-existent button. | Low (badge unmappable) |
| Bottom dock: Save | `file_save` action | Action exists; no bottom button. | Unmappable as button |
| Bottom dock: Export | `file_export_file` action | Action exists; no bottom button. | Unmappable as button |

---

## 2. Shell panels

| Shell panel / element | Krita object (objectName + class) | Required changes | Confidence |
|---|---|---|---|
| **Brush presets** `Brush (count)` at 78, 46, 296, 420 | `PresetDocker` `PresetDockerDock` (title `Brush Presets`) | Float at 78, 46, 296, 420; retitle `Brush`; style dark ibis; show. | Medium |
| Brush presets live preview / brush name / Basic-Custom-Online tabs | None exact. `PresetDocker` has search/tags, no preview header, no Basic/Custom/Online tabs. | Do not create widgets. Keep Krita's preset docker content. | Unmappable for exact tabs/preview |
| **Brush Properties** `Brush (count)` at 386, 46, 336, 500 (7 tabs) | No docker equivalent. Krita Brush Editor is a dialog (`show_brush_editor`, F5), not a docker. `BrushHudDocker` is closest but is assigned to Quick Adjust. | Do not create a docker. Action `show_brush_editor` remains. The 7-tab layout is unmappable. | Unmappable as docker |
| **Color** `Color` at 78, 58, 300, 520 | `ColorSelectorNg` `KisColorSelectorNgDock` (title `Advanced Color Selector`) | Float at 78, 58, 300, 520; retitle `Color`; style dark ibis; show. | Medium |
| Color page Palette | `PaletteDocker` `PaletteDockerDock` | Tabify with `ColorSelectorNg`; retitle `Palette`; show. | Medium |
| Color page HSV | `ColorSelectorNg` itself (its selector modes include HSV/HSL/HSM) | Leave the selector mode to Krita; cannot guarantee it defaults to HSV without poking internal widgets. | Low |
| Color page RGB | `SpecificColorSelector` `SpecificColorSelectorDock` | Tabify with `ColorSelectorNg`; retitle `RGB`; show. | Medium |
| Color opacity slider | No exact docker. Krita brush opacity lives in `BrushHudDocker` / brush editor. | Do not create. Use Krita's brush opacity controls. | Unmappable as colour alpha |
| Color foreground/background header | `BrushesAndStuff` toolbar `dual` action; `chooseForegroundColor`, `chooseBackgroundColor`, `toggle_fg_bg` | No header widget. Actions exist. | Low / Unmappable |
| **Layers** `Layers (count)` at 700, 46, 312, 460 | `KisLayerBox` `LayerBox` (title `Layers`) | Float at 700, 46, 312, 460; retitle `Layers` (static, no count); show. | High (docker), Medium (count) |
| Layers add/move/blend/opacity/alpha/clipping | `KisLayerBox` existing controls | Keep Krita controls; do not add shell controls. | High |
| **Reference** `Reference` at 78, 58, 320, 380 | No reference docker in Krita 6.0.4.1. Reference images: `ToolReferenceImages` tool + `view_toggle_reference_images` action. | Do not create a panel. Action/tool exists. | Unmappable as docker |
| **Materials** `Materials` at 78, 58, 336, 420 | `PatternDocker` `PatternDockerDock` (title `Patterns`) | Float at 78, 58, 336, 420; retitle `Materials`; style dark; show. Tabify `SvgSymbolCollectionDocker` as second tab. | Medium |
| Materials second tab (symbols) | `SvgSymbolCollectionDocker` `SvgSymbolCollectionDocker` (title `Symbol Libraries`) | Tabify with `PatternDocker`; retitle `Symbols`; show. | Medium |
| **Selection Area** at 340, 46, 292, 340 | No separate docker. Krita selection tools in `ToolBox` + `sharedtooldocker` + Select menu. | Do not create a panel. | Unmappable as docker |
| **Transform** at 340, 46, 300, 360 | No separate docker. `sharedtooldocker` shows transform options when Transform tool is active. | Do not create a panel. | Unmappable as docker |
| **Text** `Text` at 340, 46, 310, 380 | `TextProperties` `TextPropertiesDock` (title `Text Properties`) | Float at 340, 46, 310, 380; retitle `Text`; show. Content is Krita's text properties, not the shell's Add Text panel. | Medium |
| **Vector** at 340, 46, 280, 330 | No separate docker. Krita vector/shape tools use `sharedtooldocker`. | Do not create a panel. | Unmappable as docker |
| **Frame Divider** at 340, 46, 300, 360 | No direct docker. `comics_project_manager_docker` (Comics Manager) is closest but different purpose. | Do not map/relabel Comics Manager as Frame Divider. Hide and restore on off. | Unmappable |
| **Filters** (title `Filters` or active filter) at 400, 46, 430, 460 | No docker. Krita Filter menu + `filter_manager` action (Filter Manager dialog). | Do not create a panel. | Unmappable as docker |
| **Rulers** at 340, 46, 310, 380 | No docker. `view_ruler` action toggles canvas rulers. | Do not create a panel. | Unmappable as docker |
| **Grid Settings** at 340, 46, 286, 330 | `GridDocker` `GridDockerDock` (title `Grid and Guides`) | Float at 340, 46, 286, 330; retitle `Grid Settings`; show. | High (content close) |
| **Quick Adjust** `{brush} — Quick Adjust` at 480, 432, 316, 96 | `BrushHudDocker` `BrushHudDock` (title `On-Canvas Brush Editor`) | Float at 480, 432, 316, 96; retitle `Quick Adjust`; show. HUD layout may have a minimum size and clipping. | Low / Medium |
| **Tool Options** `Tool Options` at 400, 222, 240, 280 | `sharedtooldocker` `KoToolDocker` (title `Tool Options`) | Float at 400, 222, 240, 280 (or dock left); retitle `Tool Options`; show. Content follows the active Krita tool, not the shell's Special Pen/rail layout. | High (docker), Medium (content) |

---

## 3. Krita dockers with no shell slot

Proposal: hide every docker in this section while the shell UI is ON and restore its original state on OFF.
Alternative tabs are noted where a logical group exists, but hiding gives the closest shell layout.
`hide` means `dock.hide()` and remember `isVisible`; `restore` means restore the snapshot.

| # | objectName | Title | Class | Proposed handling |
|---|---|---|---|---|
| 1 | `ToolBox` | Toolbox | `KoToolBoxDocker` | **Mapped** to left rail. |
| 2 | `sharedtooldocker` | Tool Options | `KoToolDocker` | **Mapped** to Tool Options. |
| 3 | `KisLayerBox` | Layers | `LayerBox` | **Mapped** to Layers. |
| 4 | `PresetDocker` | Brush Presets | `PresetDockerDock` | **Mapped** to Brush presets. |
| 5 | `BrushHudDocker` | On-Canvas Brush Editor | `BrushHudDock` | **Mapped** to Quick Adjust. |
| 6 | `ColorSelectorNg` | Advanced Color Selector | `KisColorSelectorNgDock` | **Mapped** to Color. |
| 7 | `PaletteDocker` | Palette | `PaletteDockerDock` | **Mapped** to Color > Palette tab. |
| 8 | `SpecificColorSelector` | Specific Color Selector | `SpecificColorSelectorDock` | **Mapped** to Color > RGB tab. |
| 9 | `PatternDocker` | Patterns | `PatternDockerDock` | **Mapped** to Materials. |
| 10 | `SvgSymbolCollectionDocker` | Symbol Libraries | `SvgSymbolCollectionDocker` | **Mapped** to Materials > Symbols tab. |
| 11 | `TextProperties` | Text Properties | `TextPropertiesDock` | **Mapped** to Text. |
| 12 | `GridDocker` | Grid and Guides | `GridDockerDock` | **Mapped** to Grid Settings. |
| 13 | `quick_settings_docker` | Quick Settings Docker | `QuickSettingsDocker` | **Hide + restore** (discrete size/opacity/flow grids; alternative: tab with Quick Adjust). |
| 14 | `PresetHistory` | Brush Preset History | `PresetHistoryDock` | **Hide + restore** (alternative: tab with Brush presets). |
| 15 | `History` | Undo History | `HistoryDock` | **Hide + restore** (alternative: tab with Layers). |
| 16 | `ChannelDocker` | Channels | `ChannelDockerDock` | **Hide + restore** (alternative: tab with Layers). |
| 17 | `OverviewDocker` | Overview | `OverviewDockerDock` | **Hide + restore**. |
| 18 | `ArrangeDocker` | Arrange | `ArrangeDockerDock` | **Hide + restore** (alternative: tab with Layers). |
| 19 | `CompositionDocker` | Compositions | `CompositionDockerDock` | **Hide + restore** (alternative: tab with Layers). |
| 20 | `Snapshot` | Snapshot Docker | `SnapshotDocker` | **Hide + restore**. |
| 21 | `HistogramDocker` | Histogram | `QDockWidget` | **Hide + restore** (alternative: tab with Color). |
| 22 | `SmallColorSelector` | Small Color Selector | `SmallColorSelectorDock` | **Hide + restore**. |
| 23 | `WideGamutColorSelector` | Wide Gamut Color Selector | `WGColorSelectorDock` | **Hide + restore**. |
| 24 | `ArtisticColorSelector` | Artistic Color Selector | `ArtisticColorSelectorDock` | **Hide + restore**. |
| 25 | `DigitalMixer` | Digital Colors Mixer | `DigitalMixerDock` | **Hide + restore**. |
| 26 | `GamutMask` | Gamut Masks | `GamutMaskDock` | **Hide + restore**. |
| 27 | `AnimationCurvesDocker` | Animation Curves | `KisAnimCurvesDocker` | **Hide + restore**. |
| 28 | `TimelineDocker` | Animation Timeline | `KisAnimTimelineDocker` | **Hide + restore**. |
| 29 | `OnionSkinsDocker` | Onion Skins | `KisOnionSkinsDocker` | **Hide + restore**. |
| 30 | `StoryboardDocker` | Storyboard | `StoryboardDockerDock` | **Hide + restore**. |
| 31 | `TasksetDocker` | Task Sets | `TasksetDockerDock` | **Hide + restore**. |
| 32 | `LogDocker` | Log Viewer | `LogDockerDock` | **Hide + restore**. |
| 33 | `LutDocker` | LUT Management | `LutDockerDock` | **Hide + restore**. |
| 34 | `RecorderDocker` | Recorder | `RecorderDockerDock` | **Hide + restore**. |
| 35 | `TouchDocker` | Touch Docker | `TouchDockerDock` | **Hide + restore**. |
| 36 | `mutatorDocker` | Mutator | `MutatorDocker` | **Hide + restore**. |
| 37 | `lastdocumentsdocker` | Last Documents Docker | `LastDocumentsDocker` | **Hide + restore**. |
| 38 | `comics_project_manager_docker` | Comics Manager | `comics_project_manager_docker` | **Hide + restore** (do not relabel as Frame Divider). |
| 39 | `pykrita_workflow_buttons` | Workflow Buttons | `WorkflowButtons` | **Hide + restore**. |

Krita may add more dockers from other Python plugins. The implementation must snapshot and hide only known extras and tolerate unknown dockers by leaving them alone (or hiding with restore). The safest default: leave unknown dockers untouched; only hide the 39 known extras that have no shell slot.

---

## 4. Toolbars and status bar

| Krita object | Current state | Shell equivalent | Proposed handling |
|---|---|---|---|
| `mainToolBar` `KisToolBar` (File) | Hidden, Top, 0 actions | None | Hide + restore. |
| `editToolBar` `KisToolBar` (Edit: Undo, Redo) | Hidden, Top | Top-right cluster Undo/Redo | Show, float at top-right, style round buttons (if floating toolbar is acceptable). |
| `BrushesAndStuff` `KisToolBar` (Gradients, Patterns, Color, Painter's Tools, Mirror, Brush composite) | Hidden, Top | No single shell slot; some actions map to Materials/colour/mirror | Hide + restore, or show at top? Default: hide + restore. |
| `customToolBar1` `KisToolBar` (one action: `import_layer_as_paint_layer`) | Hidden, Top | None | Hide + restore. Option B: may hold existing actions for bottom bar. |
| `customToolBar2` `KisToolBar` (empty) | Hidden, Top | None | Hide + restore. Option B: may hold existing actions for bottom bar. |
| `QStatusBar` (empty objectName) | Hidden by config, 1366×39 | Bottom dock / zoom / status | Show and style as bottom strip. Content differs (zoom, memory, angle, progress). |

---

## 5. Unmappable shell items (summary)

- App brand logo and text.
- Theme toggle button, keyboard shortcuts button; there are no matching toolbar buttons.
- Bottom dock container and its round buttons (Back, Brush presets, Eraser toggle, Colour swatch, Layers, Save, Export). The actions and dockers exist, but no existing Krita bottom docker holds these buttons.
- Top-right cluster container and its popups (Canvas operations, More tools), Settings button.
- Rail Special Pen popup (Liquify, Copy Pen, Lasso Fill, Lasso Eraser) and rail Brush Properties button.
- Brush presets live preview, brush count in title, Basic/Custom/Online tabs.
- Brush Properties 7-tab window and its tab layout. Krita's Brush Editor is a dialog.
- Colour window's exact Palette/HSV/RGB internal tabs and colour alpha slider; Krita's dockers are separate and its selector content differs.
- Reference panel (no docker in Krita 6.0.4.1).
- Selection Area, Transform, Vector, Frame Divider, Filters, Rulers panels (no separate dockers in Krita 6.0.4.1).
- Canvas doc-name chip, status chip, canvas shadow/checker.
- Artworks gallery, artwork cards, storage/trash/import-as-artwork, New Artwork popover.
- Shell modal dialogs (Settings, Shortcuts, About, Export, Canvas Operations).
- Panel drag/resize visual style (rounded translucent cards, backdrop blur, custom shadow) cannot be fully reproduced by QSS on QDockWidget.

---

## 6. QSS limits (what QSS cannot reach)

1. **OS title bar**: Krita's native window frame and title bar stay. The shell's custom frameless app bar and window buttons cannot be reproduced.
2. **Translucent/blurred panels**: QSS cannot apply `backdrop-filter`, rounded window corners, or custom drop shadows to floating QDockWidgets. We can style the dock title and content backgrounds, not the native window frame.
3. **Canvas surface**: Krita paints the canvas, checkerboard and transparency itself. QSS can set the surrounding `QMdiArea` background, not the canvas pixels.
4. **Custom-painted Krita widgets**: Krita's colour selector, brush preset thumbnails, layer thumbnails, timeline, etc. paint with QPainter and may ignore QSS colours. Only widget palette/QSS-aware parts will change.
5. **Overlay positioning**: The top-right cluster and quick bar float over the canvas in the shell. Krita toolbars/dockers occupy layout space or float as separate windows; QSS cannot make a normal toolbar transparent and pointer-events-none over the canvas.
6. **Dynamic titles/counts**: `Brush (170)` and `Layers (2)` counts are shell state. Krita docker titles are static; retitle to `Brush` / `Layers` without counts.
7. **Fonts**: the shell CSS names Instrument Sans, Alata, Red Hat Mono, but the shell ships no `@font-face`; those fonts are not installed on this machine. Both shell and Krita fall back to Noto Sans / Noto Sans Mono. QSS will use the installed fallback.
8. **ToolBox tools**: Krita's ToolBox owns its tool buttons. We cannot add, remove or reorder them without modifying Krita or creating buttons; extra tools remain.

---

## 7. Reversibility snapshot plan (for Phase 3)

Per `KisMainWindow`:

1. `qwin.saveState()` and `qwin.saveGeometry()`.
2. `qwin.styleSheet()` plus the application stylesheet if we set one.
3. Every `QDockWidget` child (all 39 + any future):
   objectName, windowTitle, features, dock area, floating state, visible/hidden state, geometry, minimum/maximum size, allowed areas, tabified siblings, toggleViewAction checked state, titleBarWidget (if any).
4. Every `QToolBar`: visible, area, floating, geometry, allowed areas, iconSize, toolButtonStyle, actions.
5. Status bar: visible state, `showStatusBar` action checked, `view_toggledockers` action checked, `view_toggledockertitlebars` action checked, `view_show_canvas_only` action checked.
6. `QMainWindow` dock nesting, tab position/shape, window state.
7. Krita settings changed by the plugin (if any) saved and restored: `shellui` group keys and any action toggles.

Restore order:
- Remove applied QSS.
- Restore action checked states (showStatusBar, view_toggledockers, view_toggledockertitlebars, view_show_canvas_only).
- Restore dock titles, features, floating states, geometries, visibility, tabified groups, and toolbar states.
- `qwin.restoreState(snapshot_state)` and `qwin.restoreGeometry(snapshot_geometry)`.
- Re-apply per-dock geometry/visibility as a final correction.
- Verify `restoreState` returns true; log if false.
- On any exception during ON: call restore immediately, log, and show a non-blocking log only (do not crash Krita).

Persistence:
- Toggle state stored via `Krita.instance().writeSetting("shellui", "enabled", "true"/"false")`, read via `readSetting`.
- On startup, connect `Notifier.windowCreated` (verified) and use a QTimer fallback to find existing windows via `Krita.instance().windows()`. Reapply if enabled.
- Maintain a dict keyed by `id(qwin)` / qwin object; each window has its own snapshot. Remove entries when the qwin is destroyed (connect `destroyed`; `windowClosed` signal does not exist).

---

## 8. Ambiguities to resolve before Phase 3

1. **Toolbars / bottom bar (Option A vs B)**:
   - Option A (strict): do not add any actions to toolbars. The top-right cluster and bottom dock are unmappable as containers; only `editToolBar` (Undo/Redo) and `QStatusBar` (zoom/status) are shown/styled. This follows "do not create buttons" literally.
   - Option B: populate Krita's existing `customToolBar1`/`customToolBar2` with existing actions (no new actions or functionality) to recreate the top-right cluster and bottom bar, and float/place those toolbars. `QToolBar.addAction` creates QToolButton widgets internally, which may count as "creating buttons".
   - Recommendation: Option A first, then add Option B only with your approval.
2. **Brush Properties**: no docker equivalent. Accept "unmappable as docker; `show_brush_editor` action remains", or map the closest `BrushHudDocker` to Brush Properties and leave Quick Adjust unmappable? Current proposal maps `BrushHudDocker` to Quick Adjust (closer function) and leaves Brush Properties unmappable. Confirm.
3. **Current live layout**: discovery found all dockers hidden in the test window. The user's running window may differ. The plugin snapshots at toggle time, so this affects Phase 4 verification only. We need a moment where Krita can be restarted with the plugin enabled to verify ON/OFF and restoration on the real window.
4. **Scripts menu location**: `createAction(id, text, menuLocation)` exists; we plan `menuLocation="tools/scripts"`. If it does not show under Tools > Scripts, we will verify a fallback (e.g., `menuLocation="tools"` or Krita's automatic plugin menu) in Phase 4.
5. **`Application` vs `Krita.instance()` settings**: no `Application` class in Python. We will use `Krita.instance().readSetting/writeSetting`.
6. **Dockers that load late / other Python plugins**: `Krita.instance().dockers()` returned all 39 at startup. Unknown future dockers will be left untouched, not hidden, to avoid breaking other plugins.

---

## 9. As implemented (final)

- `Color`, `Palette`, `RGB`, `MATERIALS`, `SYMBOLS` are one tabbed **docked** left group (300 px, headers hidden) next to the 66 px `ToolBox` rail. They are not a floating window: Qt can only tabify docked `QDockWidget`s.
- `editToolBar` is shown docked in the top toolbar area as a full-width strip, not floated at top-right (PyQt6 `QToolBar` has no `setFloating()`). In the captured ON image the Undo/Redo buttons do not show; this is a known visual limitation to check in the live app.
- `BrushHudDocker` (`QUICK ADJUST`) has a 161 px minimum height, so it is taller than 96 px.
- 6 floating dockers open at shell workspace positions: `PresetDocker` (78,46,296,420), `KisLayerBox` (700,46,312,460), `TextProperties` (340,46,310,380), `GridDocker` (340,46,286,330), `sharedtooldocker` (400,222,240,280), `BrushHudDocker` (480,432,316,96 requested). Workspace y starts below the menu bar and top toolbar.
- The 27 other known dockers are hidden on ON and restored from the snapshot. On OFF, all visible state, titles, areas, floating flags, styles, actions and window geometry match the baseline. Two hidden dockers (`AnimationCurvesDocker`, `TimelineDocker`) get a different stored geometry (1359×480 / 961×480 instead of 640×480) while remaining hidden.
- Startup persistence: if `[shellui] enabled=true`, the controller waits until the window is visible, a view is active and the dockers exist, then waits 4 s for Krita's workspace restore before applying ON. If the state is reverted after that, it re-applies ON and logs a warning.
- QSS limits confirmed in test: the canvas surround stays black, the canvas surface white, and the native title bar is unchanged.
