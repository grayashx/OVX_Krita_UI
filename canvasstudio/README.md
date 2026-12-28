# Canvas Studio

An alternative interaction layer for Krita 6. It changes how existing Krita
functionality is reached; it does not re-implement painting, dockers or tools.

## Install

```sh
cd canvasstudio
./install.sh
```

The installer writes only inside the user's Krita resource directory
(`${XDG_DATA_HOME:-~/.local/share}/krita/pykrita`) and one `[python]` key in
`kritarc`. Nothing in `/usr` or the Krita installation is modified.

Restart Krita; the three surfaces attach to the active window. Log:
`/tmp/canvasstudio.log`. Remove with `./uninstall.sh`.

## What appears

| Surface | Contents |
|---|---|
| Toolbox | The live tool groups as a strip of icons only: Main, Shape, View, Select, Navigation and Mirror, followed by Undo and Redo. Fill and Transform moved to the main controls bar. The group name is the row's tooltip. Hovering or clicking a row opens that group's tool list, one row per tool: native icon with the tool name beside it. Mirror opens Krita's Horizontal Mirror Tool and Vertical Mirror Tool. |
| Main controls | Eight icon buttons: Brush, Colour, Layers, Fill, Transform, Lasso, Reference, Brush/Eraser. Brush opens the Brush Presets docker in one pinned panel, Colour opens Wide Gamut Color Selector + Palette as tabs of one panel, Layers opens the Layers docker. Fill and Transform are tool buttons: hovering shows their native tool list, leaving hides it, and clicking the group turns its active tool off again. The Lasso button lists Lasso Fill and Lasso Erase. These are plugin tool modes, not brush presets: a freehand lasso stroke fills its inside with the foreground colour in Fill mode and clears it fully to transparent in Erase mode. The current brush and eraser state stay the same. Picking the active row again, clicking the Lasso icon, or picking another native tool or brush preset turns the lasso off. The other buttons work on click. Reference and Brush/Eraser are on/off controls and show their state: an on control is filled with the accent colour and keeps its frame. |
| Brush editor | A floating brush bar and colour-dot colour picker: a colour dot, brush and eraser buttons, two hand-painted slider tracks (Size and Opacity) with saved notches, a modify handle to drag the bar, and Undo/Redo. Tapping or dragging a track opens a panel with the field name and percentage, a live brush shape at the current size (or opacity) and notch buttons to save or remove the value. Across a bar the tracks lie horizontally; on a side edge they stand vertically with rotated labels. Each slider is painted as a rounded pill track with a clipped pill fill and its own rounded handle. Icon colour tints the fill and labels, while the handle uses a contrasting shade of that colour so it stays easy to see against the track. |

The surfaces appear when a document exists: they are hidden on Krita's start
screen and when the last document closes, and come back with the next one.

Each surface is independently draggable and snaps to the edge of the canvas
workspace — the area Krita draws the canvas in — not to the screen edge, and
switches between a horizontal (top/bottom) and vertical (left/right) layout.
Bars never stack or overlap after placement: every visible bar (toolbox, main
controls, brush bar and every custom bar) pushes the others off with an 8 px
gap. This applies to existing bars and newly created bars, on any edge or free
position, when a bar is resized, restored or dropped over another bar. Dragging
itself stays a plain free drag so bars follow the pointer smoothly. When the
workspace changes, such as Tab canvas-only mode, snapped bars follow their
edge again.
Positions, orientation and the snapped edge are stored in `kritarc` under
`[canvasstudio]`. The toolbox is the same seven group icons plus Undo and
Redo in either orientation (vertical strip on a side edge, single row on the
top or bottom edge), so it stays a toolbar; names appear only in the opened
tool lists and the tooltips.

### Icons

Every icon is real: a tool's native toolbox icon, a Krita action icon
(`edit_undo` / `edit_redo`, `KisToolPolygon`), or an icon from the icon theme
Krita is running (`color-picker`, `dialog-layers`, `insert-image`,
`insert-link`). Nothing is drawn by the plugin. The Color and Layers buttons
use the theme icons instead of the docker window icon, which is the generic
Krita application icon.

### Docker panels are pinned

A panel opened from Brush, Colour or Layers has no title bar and cannot be
dragged or floated; it belongs to its button and follows the bar. Opening
another role closes the previous one, and clicking the same button closes it.
Each role is one panel whose linked dockers are its tabs, in the order Krita's
own dock area shows them, so Wide Gamut Color Selector / Palette behave like
the tab group it already is in Krita. Tab labels are never elided: the panel takes the width the tab bar needs
for its longest label. The dockers inside are the real `QDockWidget`s, removed
from the main window while the panel is open and restored to their dock area,
tab group and visibility when it closes. On the Brush Presets tab, a small plus
at the right of the tab bar opens Krita's Brush Editor with a newly created
brush.

### Edit a brush from the preset list

In the Brush Presets docker, every visible brush thumbnail has two small
buttons in its top-right corner, shown all the time without hover: a pencil
and a star. The pencil selects that preset and opens Krita's own Brush Editor
for it, not the Canvas Studio brush bar. The star adds the preset to Krita's
Favorites tag or removes it again; a filled gold star means the preset is in
Favorites. The buttons follow scrolling and resizing.

### Brush stroke previews in the preset list

The Brush Presets docker renders a live brush stroke for every visible preset.
In Details view each row is a full-width stroke with the preset name at the
top-left on the normal dark background; thumbnail cards and extra row icons
are not drawn. The top filter, tags/favorites controls, view menu and bottom
search bar stay where they are. Presets whose engine draws nothing on an empty
canvas, and newly saved brushes, also get a drawn stroke in the same row
layout; the static preset image shows only while the stroke is loading. The
normal Krita launcher now starts the patched build
(`krita-ibis`), so this view is what Krita opens.

### Bar colour and transparency

Right-click any Canvas Studio bar, docker panel or tool list to open its
appearance menu: **Bar colour…** opens Krita's colour dialog with alpha support,
**Transparent** toggles a fully transparent bar (the saved colour comes back
when unchecked) and **Default bar colour** restores the original card.
**Glass mode** turns the bar into tinted glass: a translucent body with a
light top sheen and rim. **Glass colour…** picks the glass tint with alpha and
switches glass mode on; **Default glass colour** restores the default dark
tint. Glass mode and its colour are saved per surface as `<kind>.glass` and
`<kind>.glasscolor`. A tool list takes the look of the bar that opened it, so
when that bar is glass the list is glass too. On the
button bars, the tool list and the brush bar the same
menu also holds **Icon colour…** and **Default icon colour**; a chosen icon
colour tints every icon on that bar (alpha is kept), and on the brush bar it
tints the field names and slider handles. Tool list labels also
use the icon colour, so the name beside each extracted tool changes with its
icon and returns to the default text colour when the colour is reset. The
default gives each icon its own colours back. Each
surface saves its own colours in `kritarc` under `[canvasstudio]` as
`<kind>.color`, `<kind>.iconcolor`, `<kind>.glass` and `<kind>.glasscolor`, so
the choices survive a restart. The
bars, panels and tool lists keep their layout and behaviour unchanged.

### Bar settings, edit mode and icon switch

Right-click a button bar (the toolbox or the main controls) to open its
settings menu: bar colour, transparency, icon colour, **Edit mode (drag
buttons)** and **Switch button icons…**. There is no settings button on the
bars.

In edit mode every button on that bar gets a dashed outline and can be dragged
to a new place in the bar; the button under the pointer moves live, and the
order is saved under `<kind>.order` in `kritarc` and restored on the next start.
In the toolbox, Undo and Redo sit in one group and move as one item. A
right-click on a button in edit mode offers **Move to main bar**, **Move to
toolbox bar** or any empty bar you added; the button then works from that bar
and the choice is saved under `moves` in `kritarc`. The right-click menu of any
bar also has **Add bar**, which creates a new empty bar that can receive
buttons. A custom bar's settings menu also has **Delete bar**: deleting it
immediately moves every button on it to the bar before it, removes the empty
bar and clears its saved settings, so the buttons stay available. Edit mode
swallows left clicks, so no tool is triggered while buttons are being moved.

**Switch button icons…** opens a dialog listing every button of that bar. Pick
a button and the right side shows Krita's own icons related to that button, read
from Krita's live actions: a button that belongs to a tool group starts with
that group's own tools, then other Krita actions whose name matches the
button's terms. The brush/eraser button has two separate entries, **Brush icon**
and **Eraser icon**, so each state keeps its own choice. For example, Fill tools
offers the six fill tools and add fill layer actions, Transform tools offers
Move, Crop and Transform, and Undo offers Krita's Undo. Clicking an icon changes
that button at once; **Default** puts its original icon back. Choices are saved
in `kritarc` as `<kind>.buttonicons`.

### Clipping, inside the Layers docker

Clipping is Krita's own alpha inheritance. It lives in one 24 px button inside
the real Layers docker. The whole bottom button row — Add, Duplicate, Down,
Up, Properties, this button and Delete — is spaced evenly across the docker,
with no overlap. The button opens
a menu with all five actions: Clip to layer below (a checkable toggle),
Release clipping, Base (pick which layer to clip to), Group clipped layers and
Merge down. The tooltip names the relationship on one line (`layer ◈ base`)
and holds the full clipping tree. There is no extra footer, so the Layers
panel keeps its normal height.

### Reference focus mode

Hovering the reference board shows a small Focus button over the picture;
clicking it takes every setting away — header, image list, sliders and status —
and leaves only the reference filling the board. The button stays available on
hover and reads Exit; Escape or a second click brings the settings back.

### Cancelling a tool

Krita has no "no tool" state, so the group's own icon is the cancel: after
picking a tool from a group, clicking that group's icon again puts the tool
that was active before back and closes the list. When no earlier tool was seen
(the usual case when a tool such as Perspective was switched from Krita's own
toolbox) the cancel lands on the Freehand Brush, so a tool can always be let
go of. The group's tooltip says so while one of its tools is active.

## Behaviour notes

- Tool buttons are the live Toolbox buttons: their icons, labels, enabled
  state and active state come from Krita's own tool actions. Context-only
  tools appear disabled with a tooltip when the current layer does not
  support them.
- Brush/eraser is one control; its icon follows the real `View.eraserMode()`
  value.
- Undo and Redo sit in the toolbox bar below the seven group icons and call
  `edit_undo` / `edit_redo`.
- Every floating surface — bars, panels, tool list, value bubble — declares its
  own arrow cursor, on the widget and on the native window, so the pointer
  stays visible over it. Krita defines no cursor for the window these float
  above, which is why they could show no pointer at all.

## Verified behaviour

Measured against Krita 6.0.4.1 with a scratch document and the capture probe
enabled:

- 37 real tools in 7 native groups: Main 5, Shape 10, Transform 3, Fill 6,
  View 3, Select 8, Navigation 2. Every row carries a non-null icon; the group
  bar itself is icons only, and each opened list shows the tool names. Fill
  and Transform moved to the main controls bar; the toolbox adds a Mirror row
  with Krita's own Horizontal Mirror Tool and Vertical Mirror Tool.
- All eight controls report a real icon: brush and eraser from the live
  toolbox, colour from `theme:color-picker`, layers from `theme:dialog-layers`,
  fill and transform from their native toolbox group icons, lasso from
  `edit-select-lasso`, reference from `theme:insert-image`. They sit in the
  one existing bar, in this order: brush, colour, layers, fill, transform,
  lasso, reference, mode. Undo and Redo show `action:edit_undo` /
  `action:edit_redo` in the toolbox bar with the group icons. The pair
  follows its bar's orientation: side by side on a horizontal bar and
  stacked on a vertical bar.
- All 7 tool lists open with exactly their own tools, all enabled, sized to
  their own content (e.g. Shape 10 tools / 188×330, Navigation 2 / 126×74).
- Pinned panels: `movable=False`, docker title-bar height 0, features
  `NoDockWidgetFeatures`. One panel per role with its linked dockers as tabs:
  brush = Brush Presets, colour = Wide Gamut Color
  Selector | Palette, layers = Layers. Tab labels fit in full (elide mode
  `ElideNone`, panel width takes the tab bar's size hint). All 39 dockers
  returned to their original dock area, tab group and visibility afterwards.
- Cancel: with the brush tool active, picking Line Tool put Line Tool active
  and remembered the brush; clicking the Shape group icon again restored the
  brush tool, closed the list and cleared the memory. With no remembered tool
  (the state a tool picked outside this bar leaves) the same click still let
  go and landed on the Freehand Brush.
- Brush editor: a floating bar with a colour dot, brush/eraser buttons, Size
  and Opacity pill sliders with saved notches, and Undo/Redo. The sliders stand
  vertically on a side edge and lie horizontally across the top or bottom of
  the workspace; the bar snaps on all four workspace edges and switches
  orientation. Setting size and opacity wrote through Krita's `View` and read
  back (137 px, 0.42).
- Bar settings and edit mode: right-click on either bar opens the settings
  menu, including **Add bar**, and there is no settings button. Both bars keep
  their drag order and the toolbox Undo/Redo group moves as one item. The
  brush/eraser button has separate **Brush icon** and **Eraser icon** entries.
  In edit mode a right-click on a button shows **Move to main bar**, **Move to
  toolbox bar** and any custom bar. Icon colour also applies to the brush bar.
- Preset buttons: each visible brush thumbnail in the Brush Presets docker
  has two 18×18 buttons in its top-right corner, visible without hover, inside
  one 60 px tile (edit at x=272, star at x=291, y=10): the pencil selected
  that preset and opened Krita's `show_brush_editor` action; the star added
  the preset to Krita's Favorites tag (count 12 → 13, tooltip changed to
  `Remove from Favorites`) and a second click removed it again (13 → 12,
  tooltip `Add to Favorites`).
- Brush size and opacity written through `View` and read back exactly
  (137 px, 0.42), eraser mode flips both ways, `edit_undo`/`edit_redo`
  present and enabled.
- Snap probe: on a 1366×768 screen the canvas workspace is `(0, 122, 1366, 646)`
  while the screen area is `(0, 20, 1366, 748)`. All three bars (toolbox,
  controls, brush editor) snap inside the workspace on all four edges and
  switch orientation; dropping one from the screen top (`y=22`) snaps it to
  `y=132` (workspace top + 10), not `y=30`; centre releases the snap; edge and
  geometry survive a restart.
- Clipping, inside the existing Layers docker: the panel is 340×420 with no
footer, and clipping is one 24×24 button at (246, 355) in the docker's bottom
button row. The seven row buttons are spread evenly: gaps 15–16 px, no
overlap, 15 px margins on both sides. Its menu has Clip to layer below, Release
clipping, Base, Group clipped layers and Merge down. Clip turned on Krita's
alpha inheritance (`inheritAlpha True` on the layer, `False` on its base),
Group wrapped both into `Clipped probe base`, Release turned inheritance off
again, and the tooltip showed the clipping line.
- Reference board: one image added, fitted (zoom 1.075), drawn with its own
  colours (blue `#285aa0`, amber `#f0b43c`), persisted to `kritarc`
  (`reference.data`, 282 chars) and read back; sampling put `#ff8800` into
  Krita's foreground; image and workspace locks toggle.
- Reference focus mode: `header False, side False, controls False, grip False,
  view True`, the board still paints the image while focused (`#285aa0` 629
  sampled pixels, `#f0b43c` 359), the toggle reads Exit and restores every
  group on the way back.

## Files

```
canvasstudio/
  canvasstudio.desktop        Krita Python plugin entry
  install.sh / uninstall.sh
  canvasstudio/
    __init__.py               startup and attachment
    core/                     bridge, floating surface, dockers, icons, appearance, bar settings, preset edit, log
    toolbox/                  inventory discovery, group strip with undo/redo, tool list
    controls/                 eight-control bar, pinned docker panel, ChromaCraft + button
    brush/                    floating brush editor, colour drop, smart shape
    layers/                   one-button clipping menu inside the Layers docker
    reference/                floating reference board
```
