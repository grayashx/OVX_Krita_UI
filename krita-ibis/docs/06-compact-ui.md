# Compact floating workspace (Canvas Studio port)

The plugin in `krita-ibis/plugin/pykrita/ibisui/` now builds the compact
ibisPaint-style workspace from the attached prototype, on top of the real Krita
engine. No WebView, no parallel drawing code: every control calls a verified
Krita action or the public Python API.

## Layout

| Region | Contents |
|---|---|
| Menu bar | Krita's own menu bar (unchanged) |
| Top strip | Undo · Redo │ Quick Settings · Selection · Stabilizer · Shape · Ruler · Reference Image, then the active tool · brush name on the right |
| Canvas | the real Krita view, no permanent toolbox or docker column |
| Bottom strip | Tool Switcher · Brush · brush/eraser switch (its icon follows the mode) · colour chip · move down · Layers (count badge) · Back · zoom −/%/+, one evenly spaced group centred in the strip |
| Above the bottom strip | Brush Size / Opacity card: permanent, untitled, one horizontal row; drag it and it snaps to the nearest corner, turning into a narrow two-row stack in a left or right corner |
| Floating panels | Brush, Brush Customization, Brush Size / Opacity, Colour, Layers, Tool Switcher, Quick Settings, Grid, Manga Manuscript, Selection, Stabilizer, Shape, Ruler, Reference Image |

## Floating window behaviour

`ibisui/floating.py` → `FloatingPanel`

* frameless tool window parented to the Krita main window (always above the
  canvas, never in the taskbar);
* dragged **only** by its header, so dragging a slider or a list never moves
  the window;
* resizable through a bottom-right size grip (`resizable = False` for the
  Quick Adjustment bar);
* geometry stored per panel id in `kritarc` under `[ibisui]` as
  `<panel>.geometry="x,y,w,h,rev"`; `rev` is `GEOMETRY_REVISION` in
  `floating.py` and is bumped whenever a default size or place changes, so
  geometry written by an older layout is dropped instead of reopening the
  panel at the old, oversized size;
* restored geometry is validated before use: width and height are clamped up
  to the panel minimum and down to the screen minus a 24 px margin, and the
  position is pulled back inside the screen, so a panel can never reopen
  off-screen or larger than the display;
* each panel has its own `anchor_spec` (left/centre/right, top/middle/bottom)
  and `anchor_offset`, so a fresh panel opens where it belongs rather than on
  top of every other panel;
* not `WindowStaysOnTopHint`: a tool window parented to Krita already floats
  over its canvas, and the global flag left the cards hovering over the desktop
  after Krita was minimised or closed. A window event filter hides every panel
  when Krita's window goes away and brings the size card back when it returns,
  and `QApplication.aboutToQuit` closes them;
* `snap_corners` panels (the size card) snap to the nearest corner when a drag
  ends and pick the form that fits that side;
* double-click the header (or call `reset_position()`) to return to the default
  spot; closing saves the geometry; `Esc` closes.

## Panel icons and default places

Every panel draws its own line icon in the header (`panel_icon`, rendered by
`icons.pixmap()`), and strip buttons use distinct glyphs instead of one shared
symbol: sliders for Quick Settings, a marquee for Selection, a wave for
Stabilizer, a diamond for Shape, a ruler, a picture for Reference, a book for
Manuscript, a grid for Grid, two-headed arrow for Brush Size / Opacity, canvas
and dropper and bucket and wand and lasso and funnel and A and frame and node
pen for the Tool Switcher tiles. The icons are drawn with QPainter strokes in
`icons.py` (no glyph fonts, no emoji, no artwork copied from ibisPaint).

| Panel | Default place | Size |
|---|---|---|
| Brush | left, under the top strip | 505×560 |
| Brush Customization | left, beside the Brush panel | 390×470 |
| Brush Size / Opacity | centred just above the bottom strip, or the corner it was dragged to | 520×74 (250×96 stacked in a side corner) |
| Colour | right, above the bottom strip | 360×356 |
| Layers | right, under the top strip | 485×580 |
| Tool Switcher | centre | 350×410 |
| Quick Settings, Grid, Manuscript, Selection, Stabilizer, Shape, Ruler, Reference | centred, under the top strip | 330–380 wide |

## Modules

| File | Contents |
|---|---|
| `__init__.py` | top/bottom strips, panel host, ibis-mode extension, chrome pruning, 250 ms refresh |
| `floating.py` | `FloatingPanel`, `PanelHost` (lazy, one instance per panel) |
| `kapi.py` | every Krita operation + runtime action verification + settings |
| `icons.py` | QPainter line-icon set (no glyphs, no emoji), cached |
| `style.py` | stylesheet and palette |
| `brush.py` | Brush window (category rail, rows, `+`, `>`, fixed footer) + Brush Customization |
| `quickbar.py` | Quick Adjustment Bar (Brush Size / Opacity) |
| `color.py` | Colour window: wheel, RGB, HSB, palette, recent, opacity |
| `layers.py` | Layers window over the real node tree; the blend chooser holds Normal blend modes and Screen Tone as two tabs |
| `tools.py` | Tool Switcher |
| `settings.py` | Quick Settings, Grid, Manuscript, Selection, Stabilizer, Shape, Ruler, Reference panels |

## UI → Krita map (verified at runtime)

Action ids are checked with `Krita.instance().action(id)`; a control whose
action is missing is created **disabled** with the reason in its tooltip.

| Control | Implementation |
|---|---|
| Undo / Redo (top strip, menu) | `edit_undo`, `edit_redo` |
| Brush ↔ Eraser | `View.eraserMode()` / `View.setEraserMode()` after `KritaShape/KisToolBrush` |
| Brush size, Opacity, Flow | `View.setBrushSize/setPaintingOpacity/setPaintingFlow` |
| Brush rotation, Pattern size | `View.setBrushRotation/setPatternSize` |
| Brush window rows | `Krita.instance().resources("preset")`, `View.setCurrentBrushPreset` |
| `+` (add to Custom) | persistent list in `[ibisui] customPresets` (no duplicates) |
| `>` (brush settings) | Brush Customization panel for that preset + `show_brush_editor` |
| Thickness/Opacity footer, Quick Adjustment | same two `View` setters as the quick bar |
| Colour swatches, wheel, RGB/HSB, hex, opacity | `View.foregroundColor()`, `ManagedColor.fromQColor`, `setForeGroundColor` |
| Recent colours | `[ibisui] recentColors` |
| Layer rows, add, duplicate, merge, delete, reorder | `Node.childNodes/setChildNodes/duplicate/mergeDown/remove`, `add_new_paint_layer` |
| Layer visibility / opacity / blend / clipping / alpha lock | `Node.setVisible/setOpacity/setBlendingMode/inheritAlpha/alphaLocked` |
| Layer flips, snapshot, FX, rename, lock, solo, rasterize, save | `mirrorNodeX`, `mirrorNodeY`, `create_snapshot`, `layer_style`, `RenameCurrentLayer`, `toggle_layer_lock`, `toggle_layer_soloing`, `convert_to_paint_layer`, `save_node_as_image` |
| Move down (bottom strip) | `move_layer_down` |
| Back | `file_close` |
| Selection panel | `deselect`, `invert_selection`, `clear`, `cut`, `copy`, `paste` |
| Stabilizer panel | `set_no_brush_smoothing`, `set_simple_brush_smoothing`, `set_weighted_brush_smoothing`, `set_stabilizer_brush_smoothing`, `set_pixel_perfect_smoothing`, `show_tool_options` |
| Shape panel | `KritaShape/KisToolRectangle|Ellipse|Line|Polygon|Polyline|Path|Measure`, `KritaShape/KisToolPath` |
| Ruler panel | `KisAssistantTool`, `toggle_assistant`, `mirrorNodeX` |
| Tool Switcher | `KisToolTransform`, `KisToolSelectContiguous`, `KisToolSelectOutline`, `KritaFilter/KisToolFilter`, `KritaShape/KisToolBrush`, `KritaSmudgeBrush/KisToolSmudge`, `KritaFill/KisToolFill`, `KritaShape/KisToolPath`, `KritaShape/KisToolText`, `KritaSelected/KisToolColorSampler` |
| Special Pen → Lasso Fill / gradation pens | `KisToolEncloseAndFill`, `KritaFill/KisToolGradient` (approximations) |
| Reference panel | `create_reference_image_from_visible_canvas`, `create_reference_image_from_active_layer` |
| Zoom −/+ | `view_zoom_in` / `view_zoom_out` when the build exposes them, otherwise disabled |

## Not implemented, and why

| Reference control | Reason |
|---|---|
| Grid intervals, colours, position | Krita 6.0.4.1 exposes no grid API or action to plugins; the Grid panel is read-only and says so. The grid toggle is wired to `view_show_grid` when present. |
| Manga manuscript guides | no guide/manuscript API in this build |
| Stabilizer amount, fade length/shape | not exposed by libkis; the panel sets the smoothing mode and links to the tool options |
| Layer "Circle" mask, background colour choices | no matching action/API without a dedicated C++ bridge |
| Screen Tone patterns | need Krita's Halftone filter, which is not part of this install; entries are disabled with that explanation |
| Copy Pen (Relative/Fixed/Move), Liquify Pen, Lasso Eraser | Krita has no equivalent tool; rows are present and marked as approximations/unavailable rather than pretending |
| Hexagon, arrow, S-curve, speech-bubble shapes | no Krita shape tools for them |
| On-canvas grid / manuscript overlay | would need a canvas decoration in C++ |

## Launch

```bash
# close any other Krita first: two instances cannot share the resource cache
~/.local/bin/krita-ibis-build
```

The launcher sets a private `TMPDIR` so Krita's single-instance socket does not
hand the launch over to a system Krita. If a system Krita is already running,
our instance blocks while the 42 MB `resourcecache.sqlite` is locked by the
other process (no window appears) — close it, then launch.

Enable/disable: the plugin is enabled with `[python] enable_ibisui=true` in
`~/.config/kritarc`. "Ibis Mode (ibisPaint layout)" in Settings ▸ Configure
Krita ▸ Keyboard Shortcuts turns the workspace off and restores Krita's chrome.

## Test report

Everything below was executed against the running ibis build
(`~/.local/krita-ibis/bin/krita`, Krita 6.0.4.1, Python plugin loaded), not
just inspected in source.

### Engine round-trip (logged from inside the running Krita)

```
mode: True  size: 40.0  layers: 1  preset: f) Bristles-2 Flat Rough
eraser before: False
eraser after flip: True
eraser after flip back: False
layer count start: 1
after duplicate: 2
after merge down: 1
opacity set: True  reads: 55
```

* the brush size/opacity read-outs come from the live view (`40.0` is the
  default `f) Bristles-2 Flat Rough` size);
* the eraser switch really toggles `View.eraserMode()`: off → on → off;
* layer duplicate and merge-down change the document (1 → 2 → 1);
* layer opacity writes and reads back through `Node.setOpacity`.

### Panels

All fourteen panels were opened through the plugin host, laid out and captured
(the captures are renders of each panel widget, so they show exactly what Qt
paints, independent of window stacking):

| Panel | Size (px) | Result |
|---|---|---|
| ![Brush](img/panel-brush.png) Brush | 505×560 | 144 presets, category rail, preview plate, `Basic`/`Custom`, Thickness/Opacity footer |
| ![Brush Customization](img/panel-brush_settings.png) Brush Customization | 390×470 | size/opacity/flow/rotation/pattern-size rows, all writing to the engine |
| ![Brush Size / Opacity](img/panel-quickbar.png) Brush Size / Opacity | 520×74 | both sliders in one horizontal row, live values, no caption (the sliders say what they are) |
| ![Brush Size / Opacity (corner)](img/panel-quickbar-vertical.png) Brush Size / Opacity, corner-snapped | 250×96 | the same two controls stacked, for a left or right corner |
| ![Color](img/panel-color.png) Color | 360×356 | 24-swatch palette that fills the card, HSB wheel that scales, Opacity, Palette/RGB/HSB pages |
| ![Layer](img/panel-layers.png) Layer | 485×580 | layer list, selection-layer header, tool rail, blend chooser (`Normal` / `Screen Tone`), opacity |
| ![Tool Switcher](img/panel-tools.png) Tool Switcher | 350×410 | 15 tiles with distinct icons; unavailable tools are disabled with a reason |
| ![Quick Settings](img/panel-quick.png) Quick Settings | 360×300 | smoothing toggles, zoom display, canvas background |
| ![Grid](img/panel-grid.png) Grid | 330×230 | explains Krita's grid limits |
| ![Manuscript](img/panel-manuscript.png) Manuscript | 330×210 | explains why guides are not mirrored |
| ![Selection](img/panel-selection.png) Selection | 380×250 | nine selection actions |
| ![Stabilizer](img/panel-stabilizer.png) Stabilizer | 380×300 | real Krita stabilizers |
| ![Shape](img/panel-shape.png) Shape | 380×300 | shape tools |
| ![Ruler](img/panel-ruler.png) Ruler | 380×300 | guide/snap/layout actions |
| ![Reference](img/panel-reference.png) Reference | 360×250 | reference-image actions |

### Fixed during this pass

* the preset list rendered empty on first open because the panel was built
  before Krita's resource library was ready — it now rebuilds until the rows
  exist;
* scroll areas painted an opaque white viewport over the dark card — viewport
  backgrounds are transparent now;
* the brush category rail raised a horizontal scrollbar whose handle painted a
  black block over the footer — the rail is 100 px, elides long names and never
  scrolls horizontally; scrollbars are styled to the panel colour;
* Quick Settings toggles showed no state — they are now ON/OFF pills;
* the Smooth/Pixelated zoom rows duplicated their own label — they are two
  tiles in one row;
* the Color panel had a large empty band — palette extends to 24 swatches and
  the panel is 360×300; the "Recent" row stays hidden until there is history;
* blend-mode discovery no longer creates a probe document (creating a document
  from Python blocks Krita in `addView`); modes are applied and read back
  instead, and a rejected id turns the control off instead of lying.
* panels kept reopening at an old stored size (the Brush panel at 505×640, the
  Colour panel at 360×600) — geometry now carries a layout revision, and a
  stale revision is discarded so the panel opens at its current default;
* restored sizes skipped the minimum and could exceed the screen — they are
  clamped to both now, and off-screen positions are pulled back;
* every panel used to open at the same spot (24, 116) — each panel now has its
  own anchor, and the size/opacity card is centred just above the bottom strip;
* the bottom strip carried a size disc that duplicated the size slider — the
  disc is gone and the sliders live in their own permanent panel, one
  horizontal row instead of two stacked rows;
* the brush/eraser switch always showed an eraser — it now shows the brush
  when the brush is active and the eraser when eraser mode is on;
* the Tool Switcher squeezed five rows of tiles into 330 px so rows overlapped,
  and Filter/Text/Bucket/Eyedropper/Blur/Smudge shared two glyphs — the panel
  is 410 px tall and every tile has its own icon;
* the action grids (Selection, Shape, Stabilizer, Ruler) had ragged button
  widths and Selection's "Clear Layer" had no icon — the columns now share the
  width evenly and the tile icons are fixed.

### Size card, blend chooser and the live eraser flip (this pass)

The eraser switch was exercised against a real document. `--new-image` and a
file argument both leave `Krita.instance().documents()` empty in this session
(the window is never mapped), so the harness created one through libkis:
`createDocument(600, 400, …)` then `activeWindow().addView(doc)` — both
returned, and the document is the one Krita logs as "probe canvas". Four
clicks on the bottom-strip switch:

```
flip #1 | eraserMode=True  flag=True  checked=True  icon_eraser=True  icon_brush=False
flip #2 | eraserMode=False flag=False checked=False icon_eraser=False icon_brush=True
flip #3 | eraserMode=True  flag=True  checked=True  icon_eraser=True  icon_brush=False
flip #4 | eraserMode=False flag=False checked=False icon_eraser=False icon_brush=True
```

Layout measurements from the same run (renders in the table above):

```
bar horizontal  520x74  title_visible=False  direction=LeftToRight
bar left corner 250x96  at (24, 78)  direction=TopToBottom
bar bottom     520x74  at (422, 628) direction=LeftToRight
colour panel   360x356  pages palette/RGB/HSB = 82/99/255
wheel geo (72, 0, 200, 137)  HSB.H y=143  overlaps_wheel=False
zoom label      no document   hidden=True
  setZoomLevel 2.0    label '200%'   (zoomLevel() 2.0)
  setZoomLevel 0.375  label '38%'    (zoomLevel() 0.375)
  setZoomLevel 1.0    label '100%'   (zoomLevel() 1.0)
  setZoomLevel 3.0    label '300%'   (zoomLevel() 3.0)
```

### Fixed in this pass

* the size card still carried the caption "Brush Size / Opacity" — the text and
  the header icon are gone; the two sliders name themselves;
* the size card could only be horizontal — a drag now ends in a corner snap,
  and a left or right corner stacks the two controls into a 250×96 card. The
  stacked form is remembered (a stored card much taller than it is wide reopens
  stacked);
* panels stayed on screen after Krita was minimised or closed — tool windows no
  longer ask to stay on top of every application, a window event filter hides
  them with the main window, and quitting closes them;
* the bottom strip's icons started at the left edge with the zoom cluster
  pushed to the right — one evenly spaced group is centred now, and the zoom
  percentage is the canvas' own (`zoomLevel()` is 1.0 at 100%), refreshed with
  the strips and hidden whenever there is no view to read;
* the Colour panel kept a wide empty band under the palette, and the HSB wheel
  overlapped its sliders — swatches and wheel expand to fill the card, the
  panel default is 360×356, and the wheel is capped at 200 px;
* Screen Tone was a second view tab of the Layer panel, beside the layer list —
  it belongs with the blend modes, so the chooser under the list now has
  `Normal` and `Screen Tone` tabs, and the layer panel has no separate view
  tabs;
* the brush/eraser switch read the view back before flipping, so with no
  document (where every tool reports False) every second click set eraser mode
  again — it now flips its own state, re-applies the mode until the view
  accepts it, and `kapi.eraser_mode()` returns `None` without a view so the
  250 ms refresh cannot undo the click.

### Not verified

* **On-screen compositor screenshots.** A full-screen grab still comes back
  blank (white frame), so verification used each panel's own render.
* **Opening an image from the command line in this session.** Neither
  `--new-image` nor a file argument produced a document (the window is never
  mapped here, so Krita defers the load); the eraser test used a document made
  through libkis instead, which is a real document with a real view.
* **The panels hiding when Krita is minimised.** The event filter is installed
  and panels stayed visible while Krita's window was visible (renders above),
  but minimising a window on this machine cannot be observed without driving
  the user's desktop, so only the code path is verified.
* **Clicking inside the panels.** Buttons were exercised through the same
  functions they call; pixel-level click tests were not run.
* Tool *clicks inside panels* were not driven one by one; engine calls were made
  through the same functions the buttons call (`_duplicate`, `_merge_down`,
  `set_node_opacity_percent`, `set_eraser_mode`).

### Rollback

```
rm -rf ~/.local/krita-ibis ~/.local/bin/krita-ibis-build \
       ~/.local/share/applications/krita-ibis-build.desktop
bash scripts/uninstall-overlay.sh
```

`rpm -V krita` stays clean — the distro package and `/usr` are untouched.
