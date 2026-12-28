# ibisPaint X UI spec (as implemented in the prototype)

Sources: ibis official manual, *How to use ibisPaint* —
[03. Toolbar and Tool Selection](https://ibispaint.com/lecture/index.jsp?lang=en&no=04),
[10. Colour window](https://ibispaint.com/lecture/index.jsp?lang=en&no=11),
[188. Layer Window Details](https://ibispaint.com/lecture/index.jsp?lang=en&no=156),
[187. View Menu details](https://ibispaint.com/lecture/index.jsp?lang=en&no=168),
[184. Settings window](https://ibispaint.com/lecture/index.jsp?lang=en&no=81),
[Floating Layer Window](https://ibispaint.com/newFeature.jsp).

## Screen anatomy, top to bottom

1. **Top bar** — back chevron, document name, then six icon buttons on the right:
   View menu · Selection area · Stabilizer · Shape · Ruler · Material.
2. **Canvas** — the drawing surface, with a configurable background (white / transparent
   light / transparent dark / paper).
3. **Quick access strip** — left edge, icon-sized buttons (colour swatch, brush size,
   opacity, eyedropper). Configurable in ibis Settings.
4. **Main Toolbar** — 9 slots, fixed order, **left to right**:
   `Brush/Eraser toggle · Tool Selector · Properties · Colour · Fullscreen View · Undo ·
   Redo · Layer · Back`.
   Confirmed by the manual's own cross-reference: the Colour button is "4th from the right".
5. **Sheets** — Tool Select, Properties, Colour and Layer open **over** the canvas and close
   with `✕` / `↓`.
6. **View menu** — grid (+ grid settings), reference window, manga manuscript, and
   zoom-interpolation (smooth ↔ pixelated).

## Tool Select — 15 slots, top to bottom

Transform · Magic Wand · Lasso · Filter · Brush · Eraser · Smudge · Blur · Special Pen ·
Bucket · Vector · Text · Frame Divider · Eyedropper · Canvas.

Shown as a popup grid of **1, 2 or 3 columns** (user setting), each cell = icon above/beside
a label. The Brush tool is selected by default when a canvas opens.

## Properties window

Per-tool. For Brush: brush strip (preset thumbnails, selectable), **Thickness** slider,
**Opacity** slider, then the tool's parameter list (stabilizer, pattern, texture…).
Brush size and opacity are also reachable from the Main Toolbar's third slot.

## Colour window

* Current colour (large square) + previous colour (small square).
* Colour circle / HSB box (saturation × brightness square).
* Hex field.
* Three sliders H / S / B.
* Opacity slider.
* `HSB ⇄ Palette` toggle and `HSB ⇄ RGB` toggle.
* Palette tab: saved palette grid + **Colour History**, up to 100 entries, most recent left.

## Layer window

* Top row of commands: clear layer · invert colour · move layer · flip H · flip V ·
  merge down · delete · `…` (save as transparent PNG, rename, rasterize…).
* Layer rows: **eye** (show/hide) · **reorder handle** (drag left side) · **thumbnail** ·
  name · row height setting · folder indentation.
* Per-layer switches: **Clipping**, **Alpha Lock**, **Opacity slider**, **Blend mode list**
  including Screentone; plus an adjustment-layer edit entry.
* **Selection Layer** row at the very top, tinted pink, when present.
* **Background row** at the bottom: colour, transparent (light), transparent (dark), paper.
* Bottom-left: `+` add, duplicate, add-from-canvas.
* **Floating window**: `⧉` button or drag the move bar → panel detaches, drag to move,
  resize from the bottom-right corner, `✕` to close. (Tablet + Windows/macOS only.)

## Colours / typography (measured against the shipped screenshots)

* Window chrome `#3a3a3a`, panels `#3f3f3f`, wells `#2e2e2e`, hairline `#1e1e1e`.
* Text `#e8e8e8`, secondary `#a8a8a8`.
* Accent / selected `#4fa3e3` (the ibis blue), selection fill ≈ `#3f5f78`.
* Corner radius 7–12 px, spacing on an 8 px grid, hit targets ≥ 38 px.
* Icons: single-weight outline glyphs, 22 px, stroke ≈ 1.7.

## Function flow (painting session)

```
open canvas
  └─ Brush selected, size/opacity above canvas
     ├─ tap Brush/Eraser  → swap the same tool's mode
     ├─ tap Tools         → popup grid → pick tool → popup closes
     ├─ tap Properties    → size / opacity / stabilizer / pattern
     ├─ tap Colour        → HSB square → palette / history
     ├─ tap Layer         → rows, opacity, blend, clip, alpha-lock
     ├─ two-finger tap → undo      (three-finger → redo)
     ├─ pinch / two-finger drag → zoom / pan, twist → rotate
     └─ Back → gallery (artwork autosaved)
```

The important *flow* facts: every panel is one tap away, one tap to dismiss, and the canvas
is never resized or pushed aside by a panel opening.
