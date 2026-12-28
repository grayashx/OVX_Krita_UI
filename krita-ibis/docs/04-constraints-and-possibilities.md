# Constraints & Possibilities — making Krita look and flow like ibisPaint X

scan target: **Krita 6.0.4.1** (RPM `krita-6.0.4.1-1.fc45.x86_64`), Fedora 45 KDE, Wayland,
Qt 6.11.2, KF6/KXMLGUI 6.32. Resources at `/usr/share/krita`, user config at `~/.config/kritarc`.

Verified on this machine: Python bindings ship in `/usr/lib64/krita-python-libs/`
(`krita.so`, PyQt6, Python 3.15) and the stylesheet folder `~/.local/share/krita/css_styles/`
exists with `cssStylePresetName` in `kritarc` — so tracks 2.2 and 2.3 below are both real
options here, not theoretical.

## 0. The one sentence that decides everything

ibisPaint's interface is not a theme — it is a **different application architecture**: a
mobile-first, single-window, canvas-overlay UI with no menu bar, no dockers and no title
bar, written against its own toolkit. Krita's interface is a **desktop Qt widget
application**: `QMainWindow` + `QMenuBar` + `KDockWidget`s + XMLGUI toolbars, compiled in C++.

That means:

| Goal | Achievable? | How |
|---|---|---|
| Same colours, same greys, same accent blue | **Yes, completely** | `.colors` scheme + QSS |
| Same icon-like tool buttons, 3-column tool popup | **Yes, close** | Python docker + Krita action icons |
| Same panel *arrangement* (floating colour / layer windows) | **Yes, close** | Dockers floated + `.kws` workspace |
| Same *behaviour flow* (tap tool → popup → draw → layer sheet) | **Partly** | Python plugin drives it; some steps stay modal dialogs |
| Bottom 9-button bar inside the canvas area | **No** | Qt dockers cannot live over the canvas |
| No menu bar, no window decorations | **No** (except full canvas mode) | compiled into `mainwindow.cpp` |
| Pixel-exact ibisPaint clone | **No** | would require forking Krita's C++ UI |

So: *exact* is off the table without forking Krita. *Recognisably ibis, same flow for
painting*, is very much on the table. Below is exactly how far each lever goes.

---

## 1. Hard constraints (cannot be done without modifying Krita's source)

1. **The menu bar cannot be removed.** `KisMainWindow` builds a `QMenuBar` unconditionally.
   The only "hide it" paths are Canvas-only mode (`Tab`), which also hides every docker —
   i.e. it removes the ibis-style toolbars you wanted — or fullscreen `F11`, which keeps
   the menu.
2. **Dockers can only dock in four Qt areas** (left/right/top/bottom) or float as separate
   OS windows. ibis's Colour and Layer windows are *in-canvas sheets* that slide over the
   drawing and can be dragged from a *move bar inside the panel*. A floating Krita docker is
   a real window with a KWin title bar; it is not the same gesture, and it is not clipped to
   the canvas.
3. **No bottom toolbar inside the canvas.** The 9-slot ibis "Main Toolbar" sits **inside**
   the drawing surface. Krita's toolbars sit above/below the canvas widget. A Python docker
   docked to `DockBottom` is the closest legal position — visually different, but the button
   order and behaviour can match exactly.
4. **No in-canvas overlay widgets from Python.** The script API exposes documents, layers,
   nodes, actions and dockers — not the canvas widget tree. You cannot paint a floating
   brush-size HUD, a quick-access ring, or a "properties" bubble over the canvas. (Krita's own
   brush HUD exists, but it is C++ and not scriptable.)
5. **Existing widgets cannot be restyled individually from Python.** You can style *your own*
   docker with `setStyleSheet`. Restyling Krita's sliders, layer rows and docker headers needs
   the global stylesheet route (§2.3), which is semi-supported.
6. **The start screen cannot become an ibis gallery.** ibis opens on "My Gallery" with a big
   `+`. Krita opens on a Welcome/Template dialog. No plugin hook exists for replacing it.
7. **Tool parity is not 1:1.** See the mapping table: most ibis tools exist under another name
   and another engine; a few (Vector tool's stroke editing, Frame Divider, Lasso Fill) have
   only approximations.
8. **Legality.** ibisPaint's icon artwork, logo and trade dress belong to ibis inc. Rebuilding
   the *layout* for your own machine is fine. Shipping a lookalike using their icon set or
   logo is not — build your own glyphs (the prototype here does, by hand, as plain SVG paths).

## 2. Real possibilities, in increasing order of effort

### 2.1 Zero code — 1–2 hours, 100 % supported
* `KritaIBIS.colors` (in `theme/`) gives the exact ibis grey ramp + `#4fa3e3` accent.
  Install: copy to `~/.local/share/krita/color-schemes/`, restart, choose it in
  *Settings ▸ Configure Krita ▸ General*.
* ibis muscle memory via shortcuts: `B` brush, `E` eraser, `I` picker, `[`/`]` size,
  `Ctrl+Z`/`Ctrl+Shift+Z`, `Tab` canvas-only, `M` mirror.
* Toolbar: *Settings ▸ Configure Toolbars…* — order the Main toolbar to
  brush · eraser · fill · picker · undo · redo · layers · colour. Toolbars accept any action.
* Panel layout: float the Colour selector and Layers dockers, drag them to the right of the
  canvas, *Settings ▸ Save Session / Save Workspace as… → "ibis"*. Krita reopens it with `--workspace ibis`.
* Popup palette (`Right-click`) already mirrors ibis's pop-up tool/colour wheel idea — put
  brush presets, colour wheel and recent colours on it.
* Tag and rename brush presets to ibis names (Dip Pen hard, Airbrush, Watercolor…) so the
  preset strip reads like ibis's brush list.

### 2.2 Python plugin — 1–2 days, fully supported
`plugin/pykrita/ibisui/` in this folder already adds:
* **Ibis Quick Access** — vertical icon strip docker (left), wired to real Krita actions.
* **Ibis Tools** — 3-column grid of Krita's tool actions, the ibis Tool Select geometry.
* **Ibis Bottom Bar** — the 9 ibis Main Toolbar slots in ibis order
  (brush/eraser · tools · properties · colour · full · undo · redo · layer · back)
  as one bottom docker.
* **Ibis Mode** — a checkable action that shows all three ibis dockers and hides Krita's
  equivalents (`ToolBox`, `KisLayerBox`, `PresetDocker`, colour selectors). Assign it a
  shortcut in *Configure Krita ▸ Keyboard Shortcuts*; it appears there automatically.

Every action id in the plugin was verified against the installed action data
(`/usr/share/krita/actions/*.action`, 678 ids, and `/usr/share/krita/shortcuts/*.shortcuts`,
417 ids). Notable corrections against the first draft: the brush is
`KritaShape/KisToolBrush` (not `KritaSelected/KisToolBrush`), the eraser is `erase_action`
(Krita has no separate eraser tool action), the picker is `KritaSelected/KisToolColorSampler`,
and there is no `show_layers` action — dockers are toggled by object name instead.

Limits you will hit here: docker *titles* are drawn by Krita, thumbnails are Krita's own,
icons come from Krita's icon theme (you can pass your own `QIcon` from a file shipped in the
plugin — that part *is* fully controllable).

### 2.3 Global stylesheet — ~1 day, unofficial but works
Krita 5.2+ reads Qt stylesheets placed in the resource folder
`~/.local/share/krita/css_styles/` (a `cssStylePresetName` key exists in `kritarc`, and the
folder is created on first run — both verified on this machine). A QSS file can restyle
sliders, buttons, combo boxes, docker titles, scrollbars, tabs and tooltips to ibis's flat
look. Risk: no compatibility guarantee, can look broken after a Krita update, and it affects
every widget equally. Test with one panel before committing.

### 2.4 Fork / patch — months, the only true "exactly"
Edit `libs/ui/KisMainWindow.cpp`, `KisMainWindow2.cpp`, `KoToolBox`, the docker widgets and the
`.rc` XMLGUI files, and rebuild. This is the *only* route to: no menu bar, an in-canvas bottom
bar, sliding overlay sheets, ibis's exact hit-target sizes, and its exact panel animations.
Realistically 300–800 hours to a convincing clone, plus maintenance against every Krita release,
plus the licensing question of shipping ibis's trade dress.

## 3. Effort / risk summary

| Track | Time | Fidelity to ibis | Risk |
|---|---|---|---|
| Colour scheme + shortcuts + toolbar order + workspace | 1–2 h | ~35 % (mood, colour, muscle memory) | none |
| + Python dockers ("ibis mode") | +1–2 d | ~60 % (tools, panels, quick access) | low |
| + QSS global restyle | +1 d | ~70 % (flat widgets, ibis-like sliders) | medium (unsupported) |
| + C++ fork | +months | ~95 % | high (maintenance, legal) |

## 4. What is *not* possible at any effort level

* ibis's **ads / premium upsell** flows — nothing to mirror, and no reason to want them.
* ibis's **cloud sync, online gallery, IPV files, Smart AI filters** — different product.
* **Frame-accurate animation timeline parity** — Krita has its own (better) timeline, but it
  looks nothing like ibis's video mode.

## 5. Recommended sequence if you actually want this on your machine

1. Install the colour scheme, set the workspace, remap shortcuts (2 h, reversible).
2. Look at `prototype/index.html` — that is the target design, rendered, with Krita's feature
   set wired to ibis's layout. Use it as the spec you hold the real thing against.
3. Enable the Python plugin, then grow it into a full bottom-bar docker.
4. Only then decide whether the remaining 30 % is worth a QSS hack or a fork.
