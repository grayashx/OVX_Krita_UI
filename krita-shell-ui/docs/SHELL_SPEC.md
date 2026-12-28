# SHELL_SPEC.md

Reference specification extracted from the OmniPaint shell source.
This file is the single source of truth for the visual match.
The plugin must not copy shell code; it only uses this file to adapt Krita's own objects.

Sources read:
- `omnipaint/src/ui/App.tsx`
- `omnipaint/src/ui/workspace/Workspace.tsx`, `TopBar.tsx`, `BottomBar.tsx`, `QuickBar.tsx`, `QuickAdjust.tsx`, `ToolRail.tsx`, `ToolOptionsPanel.tsx`
- `omnipaint/src/ui/panels/FloatingPanel.tsx`, `BrushPanel.tsx`, `ColorPanel.tsx`, `LayersPanel.tsx`, `ToolPanels.tsx`, `ReferencePanel.tsx`, `MaterialPanel.tsx`, `FilterPanel.tsx`, `RulerGridPanels.tsx`
- `omnipaint/src/ui/store.tsx` (`panelDefaults`)
- `omnipaint/src/ui/styles.css` (all 940 lines)
- `omnipaint/src/ui/data.ts` (`TOOLS`, `SPECIAL_PENS`)

---

## 1. Overall layout

The painting view is a light ibisPaint-style workspace, below a 38 px app bar.

```
+----------------------------------------------------------------------------------------+
| App bar: brand | File Edit View Image Layer Select Filter Tools Window Help | theme ... | 38 px
+--------+-------------------------------------------------------------------------------+
| Tool   |  [canvas stage #7d7d7d]                              [round button cluster]  |
| rail   |                                                                               |
| 66 px  |                         floating panels (closed by default)                   |
|        |                                                                               |
|        |                     [Quick bar: size | opacity] (over canvas, bottom centre)  |
+--------+-------------------------------------------------------------------------------+
|        | Bottom dock 58 px: back | brush | eraser | colour | ... zoom ... | layers | save | export |
+--------+-------------------------------------------------------------------------------+
```

| Region | Position | Size / proportion | Resizable | Source |
|---|---|---|---|---|
| Application bar | Top, full width | 38 px high | Fixed height | `.appbar` |
| Left tool rail | Left, spans workspace rows 1–2 | 66 px wide | Fixed width; vertical scroll if needed | `Workspace.tsx`, `.tool-rail` |
| Canvas stage | Grid column 2, row 1 | `1fr` × `1fr` | Yes | `.stage-area` |
| Bottom dock | Grid column 2, row 2 | 58 px high | Fixed height | `.dock` |
| Quick bar | Over canvas stage, bottom centre | `min(560px, 100% - 48px)`; bottom margin 12 px | Width adapts | `.quick-bar` |
| Top-right button cluster | Over canvas stage, top 12 px, right 14 px | 38 px round buttons, gap 8 px | Fixed | `.top-cluster` |
| Floating panels | Absolute inside workspace | Per-panel defaults below | Yes, with min sizes | `FloatingPanel.tsx`, `panelDefaults` |
| Canvas doc-name chip | Over stage, top 12 px left 12 px | Content-sized | No | `.stage-doc-name` |
| Canvas status chip | Over stage, bottom 10 px left 12 px | Content-sized | No | `.stage-meta` |
| Gallery view | Separate route (Artworks) | Full area | Scroll | `.gallery` |

Workspace grid: `grid-template-columns: 66px minmax(0, 1fr); grid-template-rows: minmax(0, 1fr) 58px;`.
Workspace background: `#7d7d7d`.
Panel positions are workspace coordinates (origin below the 38 px app bar).

---

## 2. Panels

All floating panels have `open: false` by default. `z` starts at 1 and rises on focus.
All are draggable by the header, resize from the bottom-right corner, close with the header X, and clamp to the window.
Default sizes include the panel header.

| Panel id | Window title | Default x, y, w, h | Default state | Tabs / sections | Min w × h |
|---|---|---|---|---|---|
| `brush` | `Brush (count)` | 78, 46, 296, 420 | Closed | Live preview; brush name; tabs **Basic / Custom / Online** (Online disabled in shell); preset list; footer Thickness and Opacity sliders | 262 × 330 |
| `brushProps` | `Brush (count)` (same title as `brush`) | 386, 46, 336, 500 | Closed | Back arrow; live preview; fixed brush name; 7 tabs **Basic / Fade / Shape / Jitter / Type / Dynamic / Settings** | 272 × 400 |
| `color` | `Color` | 78, 58, 300, 520 | Closed | Header foreground/background preview; page tabs at bottom **Palette / HSV / RGB**; opacity row | 264 × 400 |
| `layers` | `Layers (count)` | 700, 46, 312, 460 | Closed | Add / add special layer / import; layer list; layer properties (clipping, alpha lock, opacity, blend, move, duplicate, merge, clear, delete); background chips | 270 × 340 |
| `reference` | `Reference` | 78, 58, 320, 380 | Closed | Reference / Canvas mode, image navigation, zoom, rotation, reset | 250 × 260 |
| `material` | `Materials` | 78, 58, 336, 420 | Closed | Material grid, import texture, category chips | 260 × 300 |
| `selection` | `Selection Area` | 340, 46, 292, 340 | Closed | Rectangle / Ellipse / Lasso / Magic Wand chips; combine mode; expand/contract/feather; invert/deselect/delete | 250 × 260 |
| `transform` | `Transform` | 340, 46, 300, 360 | Closed | Mode; move X/Y; zoom; angle; interpolation; target; show frame; Apply/Cancel | 250 × 300 |
| `text` | `Text` | 340, 46, 310, 380 | Closed | Text box; font; size; spacing; colour; bold/italic/alignment/vertical; outline/shadow/opacity; Add Text/Cancel | 250 × 320 |
| `vector` | `Vector` | 340, 46, 280, 330 | Closed | Active layer; add vector layer/draw; stroke width; shapes count; delete/rasterize | 230 × 240 |
| `frame` | `Frame Divider` | 340, 46, 300, 360 | Closed | Horizontal/vertical space; thickness; interval; rows/columns; border colour; fill opacity; Draw frames | 250 × 280 |
| `filter` | Active filter name, else `Filters` | 400, 46, 430, 460 | Closed | Filter list / active filter parameters | 300 × 340 |
| `ruler` | `Rulers` | 340, 46, 310, 380 | Closed | Ruler type and display options | 240 × 260 |
| `grid` | `Grid Settings` | 340, 46, 286, 330 | Closed | Grid spacing, subdivisions, visibility, snap | 240 × 260 |
| `quickAdjust` | `{brush.name} — Quick Adjust` | 480, 432, 316, 96 | Closed | Size slider + number; opacity slider + number; open Brush Properties | 280 × 96 |
| `toolSelector` (rendered as Tool Options) | `Tool Options` | 400, 222, 240, 280 | Closed | Special Pen chips; rail layout 1/2/3 columns; show tool labels | 220 × 200 |
| `canvasOps` | — | In `panelDefaults` only | Not rendered as a panel | Canvas operations are a modal dialog (`CanvasOpsDialog`) | — |

Dialogs (not floating panels): Settings, Keyboard Shortcuts, About, Export, Canvas Operations. They are modal overlays; the shell layout does not depend on them.

Panel chrome:
- `.panel`: background `var(--panel-bg)` (`#f7f7f7` in workspace), border `1px solid #cfcfcf`, radius 8 px, shadow.
- `.panel-head`: height 32 px, padding `0 6px 0 10px`, bottom border `1px solid #cfcfcf`, cursor move.
- `.panel-title`: 11.5 px, weight 500, letter-spacing 0.2 px, uppercase, colour `#3c3c3c`.
- `.panel-body`: padding 10 px, gap 10 px; flush variant has padding 0.
- `.panel-resize`: 14 × 14 px corner with 6 px L-mark.
- `.panel.ib` (Brush, Brush Properties, Color): background `#5b5b5b`, border `#3a3a3a`, radius 10 px, colour `#f2f2f2`, shadow `0 10px 30px rgba(0,0,0,.45)`; header `#4a4a4a`, height 34 px, bottom border `#3a3a3a`; title 12.5 px white, no uppercase.
- All panels are closed at start; only one panel of a rail tool is auto-closed by the rail rules.

---

## 3. Left tool rail

Fixed 66 px column, spans the workspace height (above the bottom dock is not included; rail goes to bottom of workspace).

Tools in order (id — label — shortcut):
1. Transform — Transform — V
2. Magic Wand — Magic Wand — W
3. Lasso — Lasso — L
4. Filter — Filter — F
5. Brush — Brush — B
6. Eraser — Eraser — E
7. Smudge — Smudge — S
8. Blur — Blur — U
9. Special Pen — Special Pen — P (caret opens popup: Liquify Pen, Copy Pen, Lasso Fill, Lasso Eraser)
10. Bucket — Bucket — G
11. Vector — Vector — Y
12. Text — Text — T
13. Frame Divider — Frame Divider — M
14. Eyedropper — Eyedropper — I
15. Canvas — Canvas — H

After a separator: a `Brush` button (settings icon) opens Brush Properties (7 tabs).

Rail styling:
- Background `#dcdcdc`; right border `1px solid #b8b8b8`; padding 4 px 3 px; gap 2 px.
- `.rail-tool`: width 100%, min-height 44 px, radius 6 px, icon 19 px, label 8.5 px, colour `#2b2b2b`, gap 3 px.
- Hover: `rgba(255,255,255,0.6)`. Active: white background, shadow `0 1px 3px rgba(0,0,0,.2)`, 3 px accent bar on the left.
- At max-height 820 px: min-height 38 px, label 8 px. At 700 px: min-height 31 px, icon 14 px. At 520 px: labels hidden.
- Special Pen popup: at left 62 px, bottom 76 px, width 234 px, white background, border `#cfcfcf`, radius 8 px, padding 4 px.

Rail window behaviour (shell):
- Clicking the active tool again closes its window.
- Clicking another tool closes the previously opened rail window and opens the new tool's window.
- Clicking outside the rail window (canvas, dock, other panel) closes it.
- Only the rail-opened window auto-closes; dock-opened panels stay open until closed.

---

## 4. App bar (top)

Height 38 px. In the painting view, background `#f2f2f2`, bottom border `1px solid #cfcfcf`, text `#1f1f1f` / `#2b2b2b`.

- Brand: icon 18 px + `OmniPaint` in `--font-head` 14 px, letter-spacing 0.2 px, plus a 3 px accent dot.
- Menus: File, Edit, View, Image, Layer, Select, Filter, Tools, Window, Help.
- Menu trigger: padding 4 px 8 px, radius 4 px, 12.5 px, colour `#3c3c3c`; hover/expanded background `rgba(0,0,0,0.07)`, colour `#111`.
- Right side: theme toggle (sun/moon, 24 px icon button), keyboard shortcuts (24 px), window controls (minimise, maximise, close; 34 × 26 px, radius 4 px; close hover `#e5484d`, white).
- Window drag area fills remaining space.

---

## 5. Top-right button cluster

Position: top 12 px, right 14 px, gap 8 px, above canvas.

Buttons: Undo, Redo, Quick Adjust toggle, Canvas operations popup, Settings, More tools popup.
Each `.round-btn` is 38 × 38 px, circular, background `rgba(249,249,249,0.97)`, colour `#1f1f1f`, shadow `0 1px 4px rgba(0,0,0,.25), inset 0 0 0 1px rgba(0,0,0,.07)`; hover white; active accent `#2f7cf6`; disabled opacity 0.42.

Popups:
- Canvas operations (width 236 px): Resize Canvas, Scale Image, Change Print Resolution, Trim Canvas, Flip Image, Rotate Image, Crop to Selection.
- More tools (width 264 px): View (mirror H/V); Helpers (Selection Area, Rulers, Reference Window, Show/Hide grid, Grid Settings, Materials); Stabilizer slider 0–100%; Draw shape Rect/Ellipse/Line; Clipboard Cut/Copy/Paste; Tool Options; Save artwork.

---

## 6. Quick bar (size / opacity)

Floating above the bottom dock, centred over the stage:
- Width `min(560px, 100% - 48px)`; gap 20 px; no background; no pointer events except controls.
- Group 1: size value (`px`, 11 px, min-width 36 px, right aligned), size dot (3–16 px), slider.
- Group 2: opacity value (`%`), slider.
- Slider track 3 px, colour `rgba(25,25,25,0.4)` in quick bar; thumb 12 px `#1f1f1f`.
- Text `#1f1f1f`, small unit 9 px `#3d3d3d`, text shadow `0 1px 2px rgba(255,255,255,.4)`.
- Bottom margin 12 px.

---

## 7. Bottom dock

Height 58 px, background `#eeeeee`, top border `1px solid #c4c4c4`, padding 0 10 px.
Inner row: max-width 1500 px, gap 6 px.

Controls, left to right:
- Back (40 px circle, white, shadow).
- Separator (1 × 26 px, `#cfcfcf`).
- Brush presets (38 px circle, `#fbfbfb`, inset border; active accent ring).
- Brush/Eraser toggle (38 px circle).
- Current colour swatch button (40 × 40 px, radius 7 px, white; inner 30 × 30 px swatch, radius 3 px).
- Spacer.
- Zoom group: zoom out, value (11 px, min-width 36 px), zoom in, fit canvas (28 px small circle); zoom buttons 22 × 26 px, radius 4 px.
- Layers button (38 px circle) with count badge: min-width 15 px, height 15 px, white, radius 8 px, 9.5 px.
- Save (38 px circle, 19 px icon).
- Export (38 px circle, 19 px icon).

Bottom dock button style: circular, background `#fbfbfb`, inset `0 0 0 1px rgba(0,0,0,0.1)`, hover white, active colour accent with inset accent ring 1.5 px.

---

## 8. Design tokens

### 8.1 Workspace (light painting theme)

| Token | Value |
|---|---|
| `--surface-lowest` | `#ffffff` |
| `--surface-low` | `#f4f4f4` |
| `--surface` | `#ededed` |
| `--surface-high` | `#e3e3e3` |
| `--surface-highest` | `#d6d6d6` |
| `--on-surface` | `#1f1f1f` |
| `--on-surface-variant` | `#3c3c3c` |
| `--outline` | `#6e6e6e` |
| `--outline-variant` | `#cfcfcf` |
| `--canvas-void` | `#7d7d7d` |
| `--panel-bg` | `#f7f7f7` |
| `--hover` | `rgba(0,0,0,0.06)` |
| `--pressed` | `rgba(0,0,0,0.12)` |
| `--accent` | `#2f7cf6` |
| `--accent-soft` | `rgba(47,124,246,0.14)` |
| `--checker-a` | `#f7f7f7` |
| `--checker-b` | `#ececec` |
| `--shadow` | `0 12px 32px rgba(0,0,0,0.25), 0 2px 6px rgba(0,0,0,0.18)` |
| Theme `--danger` | `#e5484d` |
| App bar (painting) | `#f2f2f2`, border `#cfcfcf` |
| Tool rail | `#dcdcdc`, border `#b8b8b8`, ink `#2b2b2b`, separator `#bcbcbc` |
| Bottom dock | `#eeeeee`, border `#c4c4c4` |

### 8.2 Ibis dark panel theme (Brush, Brush Properties, Color)

| Token | Value |
|---|---|
| `--ib-bg` | `#5b5b5b` |
| `--ib-head` | `#4a4a4a` |
| `--ib-line` | `#6a6a6a` |
| `--ib-blue` | `#3f7fe0` |
| Border | `#3a3a3a` |
| Text | `#f2f2f2`, headings `#ffffff` |
| Footer | `#525252` |
| Brush row hover | `rgba(255,255,255,0.08)` |
| Brush row selected | `rgba(63,127,224,0.38)` |
| Tab selected (3-tab / segment) | `#f2f2f2` background, `#222222` text |
| Brush settings tab selected | `#6f6f6f`, white |
| Colour page tab selected | `#3f7fe0`, white |
| Slider track | `#8f8f8f`; filled part `#3f7fe0`; thumb white |
| Step button | `#3f3f3f`, 17 px circle, hover `#333333` |
| Toggle pill | 32 × 17 px, `#8f8f8f`; on `#3f7fe0`; knob 13 px white |
| Panel radius | 10 px |
| Panel head | 34 px |
| Panel shadow | `0 10px 30px rgba(0,0,0,0.45)` |

### 8.3 Gallery (dark theme, Artworks route)

Used only by the separate gallery view. Not part of the painting workspace.

| Token | Value |
|---|---|
| `--bg` | `#131313` |
| `--bg-dim` | `#0e0e0e` |
| `--surface-low` | `#1b1b1b` |
| `--surface` | `#1f1f1f` |
| `--surface-high` | `#2a2a2a` |
| `--surface-highest` | `#353535` |
| `--on-surface` | `#e2e2e2` |
| `--on-surface-variant` | `#c6c6c6` |
| `--outline` | `#919191` |
| `--outline-variant` | `#474747` |
| `--panel-bg` | `rgba(27,27,27,0.97)` |
| `--accent` | `#6f7bff` |
| `--accent-soft` | `rgba(111,123,255,0.16)` |
| `--danger` | `#e5484d` |
| `--shadow` | `0 18px 48px rgba(0,0,0,0.55), 0 2px 6px rgba(0,0,0,0.4)` |

### 8.4 Typography

| Role | Family stack | Size |
|---|---|---|
| Heading / brand | `'Alata', 'Segoe UI', system-ui, sans-serif` | brand 14 px; gallery h1 22 px; modal h2 15 px |
| Body / UI | `'Instrument Sans', 'Inter', 'Segoe UI', system-ui, sans-serif` | 13 px base |
| Mono / values | `'Red Hat Mono', 'JetBrains Mono', ui-monospace, monospace` | 10.5–11.5 px |
| Menu trigger/item | body | 12.5 px |
| Panel title | body | 11.5 px, weight 500, uppercase, letter-spacing 0.2 px |
| Ibis panel title | body | 12.5 px, no uppercase |
| Rail label | body | 8.5 px |
| Ibis label | body | 11.5 px |
| Ibis value / size | body | 10.5 px |
| Hint / small | body | 10.5 px |
| Section title | body | 10.5 px, uppercase, letter-spacing 0.6 px |

Important: the shell has no `@font-face` or web-font link. On this machine Instrument Sans, Alata and Red Hat Mono are not installed, so the shell itself falls back to the system UI font (Noto Sans) and monospace (Noto Sans Mono). Krita uses Noto Sans 10 pt. QSS will use Noto Sans / Noto Sans Mono as the installed fallback.

### 8.5 Spacing and radii

- Spacing scale: 4, 8, 16, 24, 32 px.
- Common gaps: 2, 6, 8, 10, 20 px.
- Radii: 2, 4, 6, 8, 12, 9999 px (circles).
- Panels: 8 px; ibis panels: 10 px; menu popup: 6 px; buttons/inputs: 4 px; rail items: 6 px; chips/pills/toggles: full circle/9999 px.

### 8.6 Shared controls

- Icon button: 30 × 30 px, radius 4 px, colour `#3c3c3c`; hover `rgba(0,0,0,0.06)`; active accent-soft + accent; small 24 × 24 px; large 34 × 34 px.
- Button: height 30 px, padding 0 12 px, radius 4 px, background `#e3e3e3`, text `#1f1f1f`, 12.5 px weight 500; hover `#d6d6d6`; primary `#1f1f1f` / white; ghost transparent with `#cfcfcf` border; danger text `#e5484d`; small height 25 px, padding 0 9 px.
- Input: height 28 px, padding 0 8 px, radius 4 px, background `#f4f4f4`, border `1px solid #cfcfcf`, text `#1f1f1f`, 12.5 px; focus border accent.
- Slider (light): height 18 px; track 3 px `#cfcfcf`, radius 3 px; thumb 12 px circle `#1f1f1f`.
- Slider (ibis): track 6 px; filled `#3f7fe0`, rest `#8f8f8f`; thumb 14 px white, shadow `0 1px 2px rgba(0,0,0,.4)`; step buttons 17 px.
- Checkbox: accent colour.
- Segmented control: background `#f4f4f4`, radius 4 px, padding 2 px, gap 2 px; button height 22 px, min-width 26 px, radius 2 px, 11.5 px; selected `#d6d6d6`.
- Chip: padding 3 px 7 px, radius full, 11 px, inset border `#cfcfcf`; pressed accent-soft with accent border.
- Toggle (light): inline-flex, gap 8 px, 12 px; checkbox 14 px.
- Kbd: mono 10.5 px, padding 1 px 5 px, border 1 px `#cfcfcf`, radius 2 px, colour `#6e6e6e`, background `#f4f4f4`.
- Menu popup: min-width 236 px, background `#f4f4f4` (light) or `#1b1b1b` (dark), border 1 px `#cfcfcf`, radius 6 px, shadow, padding 4 px; item padding 6 px 8 px, radius 4 px, 12.5 px, gap 10 px; hover `rgba(0,0,0,.06)`; separator 1 px `#cfcfcf` margin 4 px 2 px; group label 10.5 px uppercase letter-spacing 0.6 px `#6e6e6e`.
- Focus ring: `1.5px solid var(--accent)`, offset 1 px.
- Disabled: opacity 0.4.
- Cursor: pointer on buttons; default when disabled.

### 8.7 Scrollbars, tabs and title bars

- Scrollbar: 9 px wide/tall; thumb `#cfcfcf` (workspace) or `#474747` (dark), radius 8 px, 2 px transparent border; track transparent. Ibis panels: thumb `#8d8d8d`.
- Panel tabs: container background `#f4f4f4`, radius 4 px, padding 3 px, gap 1 px; button height 24 px, radius 2 px, 11 px, colour `#6e6e6e`; selected background `#d6d6d6`, colour `#1f1f1f`.
- Ibis brush source tabs: container `#4a4a4a`, padding 2 px, margin 2 px 8 px 4 px; button height 22 px, radius 3 px, 11 px `#dcdcdc`; selected `#f2f2f2` / `#222`.
- Ibis settings tabs: container `#4a4a4a`, top/bottom border `#3a3a3a`, padding 0 6 px; tab padding 4 px 0 3 px, 8.5 px, icon + label, colour `#dcdcdc`; hover `rgba(255,255,255,.1)`; selected `#6f6f6f`, white.
- Ibis colour page tabs: container `#4a4a4a`, border-top `#3a3a3a`, padding 3 px 4 px 4 px, gap 3 px; button height 42 px, radius 4 px, column icon+label, 10.5 px `#d0d0d0`; selected `#3f7fe0`, white.
- Panel header: 32 px light / 34 px ibis; light background `#f7f7f7`, border-bottom `#cfcfcf`, title uppercase 11.5 px `#3c3c3c`; ibis background `#4a4a4a`, border-bottom `#3a3a3a`, title 12.5 px white.

### 8.8 Canvas and overlays

- Stage background `#7d7d7d`.
- Canvas wrapper shadow `0 2px 10px rgba(0,0,0,0.35), 0 0 0 1px rgba(0,0,0,0.18)`; checker 16 px; white base.
- Doc-name chip: top 12 px left 12 px, padding 2 px 8 px, radius 4 px, mono 11 px, colour `rgba(255,255,255,.92)`, background `rgba(0,0,0,.24)`.
- Status chip: bottom 10 px left 12 px, gap 10 px, padding 3 px 8 px, radius 4 px, mono 10.5 px, colour `rgba(255,255,255,.92)`, background `rgba(0,0,0,.26)`.
- Toasts: fixed right 18 px, bottom 76 px, gap 8 px; min-width 220 px, max-width 340 px, padding 9 px 12 px, radius 6 px, background `#e3e3e3`, border `#cfcfcf`, 12 px, shadow.

### 8.9 Gallery tokens (brief)

- Gallery inner max-width 1440 px, padding 32 px 32 px 110 px.
- Heading 22 px Alata; actions search 240 × 32 px, gap 8 px.
- Card grid `repeat(auto-fill, minmax(232px, 1fr))`, gap 22 px 20 px; thumbnail aspect 4/3, radius 4 px, inset border `#474747`; card name 14 px weight 500; sub mono 11.5 px `#919191`.
- Gallery bottom bar: fixed, 52 px high, padding 0 24 px, gap 10 px, background 92% `--bg`, top border `#474747`, blur 10 px.

---

## 9. Shell behaviours (reference)

- Escape closes the topmost popup/panel; with no popup, closes all floating panels.
- `Tab` closes all floating panels.
- Floating panels are dragged by the header only; resize handle at bottom-right; z-order rises on pointer-down.
- Panels clamp inside the window, clear of the rail and bottom dock.
- Quick bar is always visible while a brush-like tool is active.
- Bottom dock buttons toggle panels or run actions; active panel buttons get accent ring.
- The rail auto-closes only the panel it opened (see section 3).

---

## 10. Out of scope for the Krita port

- The Artworks gallery, artwork cards, storage folder, trash, import-as-artwork, New Artwork popover.
- Scene/workspace persistence, toasts, undo messages, and the shell's canvas engine.
- Modals: Settings, Keyboard Shortcuts, About, Export, Canvas Operations.
- Any control whose Krita equivalent does not exist. These are listed in `MAPPING.md` as unmappable.
