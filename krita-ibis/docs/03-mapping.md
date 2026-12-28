# Control-by-control mapping: ibisPaint → Krita 6.0.4.1

Legend — **E** exact equivalent · **A** approximation (different engine/behaviour) ·
**M** missing, needs a plugin or is not reproducible.

## Main Toolbar (9 slots)

| # | ibis control | Krita backing | Status |
|---|---|---|---|
| 1 | Brush / Eraser toggle | `Freehand Brush Tool` / `Freehand Eraser Tool`, or one brush preset with `E` swap | E |
| 2 | Tool Selector | `Toolbox` docker (3 columns possible) | A — a dock, not an overlay popup |
| 3 | Properties | `Tool Options` docker | E |
| 4 | Colour | `Advanced Colour Selector` / `Color Selector` docker | A — no HSB-square + history sheet |
| 5 | Fullscreen View | Canvas-only mode (`Tab`), View ▸ Fullscreen (`F11`) | E |
| 6 | Undo | `edit_undo` | E |
| 7 | Redo | `edit_redo` | E |
| 8 | Layer | `Layers` docker | A — docker, not a sheet |
| 9 | Back (→ gallery) | *nothing*; closest is File ▸ Close + Krita's Welcome screen | M |

## Tool Select (15)

| ibis | Krita | Status |
|---|---|---|
| Transform | `Transform tool` (`KisToolTransform`) | E |
| Magic Wand | `Contiguous Selection` (`KisToolSelectContiguous`) | E |
| Lasso | `Outline Selection` (`KisToolSelectOutline`) | E |
| Filter | Filter menu / Filter brush | A |
| Brush | Freehand brush | E |
| Eraser | Freehand eraser | E |
| Smudge | `Colour Smudge` brush engine | A |
| Blur | `Filter` brush engine (blur) | A |
| Special Pen (liquify) | `Deform` brush engine / Liquify transform | A |
| Bucket | `Fill tool` (`KritaFill/KisToolFill`) | E |
| Vector | Vector layers + shape tools | A |
| Text | Text tool (`KritaShape/KisToolText`) | E |
| Frame Divider | Comic Manager / guides (no panel-splitting tool) | A |
| Eyedropper | `Colour Picker` (`KritaSelected/KisToolColorPicker`) | E |
| Canvas | Image ▸ Canvas Size / Resize / Crop | A |

## Top-right buttons

| ibis | Krita | Status |
|---|---|---|
| View menu (grid, manuscript, interpolation) | Grid docker, Guides, View menu | A |
| Selection area | Select menu, selection modes | E |
| Stabilizer | Tool Options ▸ Stabilizer (weighted smoothing) | E (better) |
| Shape tool | Rectangle / Ellipse / Polygon / Polyline / Bezier | E |
| Ruler (straight, circular, mirror, kaleidoscope…) | Assistants + Guides (parallel, ellipse, perspective, ruler) | A — no kaleidoscope/array |
| Material | Fill ▸ Patterns, resource libraries | A |

## Colour window

| ibis | Krita | Status |
|---|---|---|
| HSB square + H/S/B sliders | Advanced Colour Selector (HSV/HSL/RGB/CMYK) | E |
| Hex field | Colour dialog hex input | E |
| Opacity slider (colour alpha) | Brush opacity / alpha | E |
| Palette + 100-entry history | `Palette docker` + `Preset History` docker | A |
| Previous colour swatch | *nothing native* (plugin can hold it) | M |

## Layer window

| ibis | Krita | Status |
|---|---|---|
| Eye toggle | Layer visibility | E |
| Drag handle to reorder | Drag layer row | E |
| Clear / invert / flip H+V / merge down / delete | Same actions exist | E |
| Move layer | Transform tool / Move layer | E |
| Blending mode list | 30+ blend modes (superset) | E |
| Opacity slider | Layer opacity | E |
| Clipping | Clipping mask (inherit alpha) | E |
| Alpha lock | Alpha lock | E |
| Selection layer (pink) | Selection masks (`Local Selection`) | A |
| Background row (colour/transparent/paper) | Background layer / Fill layer | A |
| Floating layer window | Floating docker | A |
| Layer row height setting | Docker style / font size | A |

## Gaps that will *always* be visible

1. No gallery start screen.
2. No bottom bar **inside** the canvas.
3. Panels are dockers/windows, not sliding sheets.
4. Menu bar always present (outside canvas-only mode).
5. No two-finger tap undo / three-finger redo gestures (Krita has stylus + touch gestures but
   not that mapping; touch gestures are configurable only for pan/zoom/rotate).
