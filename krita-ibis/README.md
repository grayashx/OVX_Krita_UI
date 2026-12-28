# Krita → ibisPaint X UI overhaul: scan, spec, virtual test bench

Everything here was produced **without modifying your Krita installation**.
No file outside this folder was written.

## Read in this order

| File | What it is |
|---|---|
| `docs/04-constraints-and-possibilities.md` | **Start here.** What can and cannot be changed, effort/risk per track. |
| `docs/02-ibis-ui-spec.md` | The exact ibisPaint X interface, sourced from ibis's official manual. |
| `docs/03-mapping.md` | Every ibis control → the Krita action/feature that would back it. |
| `prototype/index.html` | **The virtual test bench.** A working ibis-layout UI wired to Krita's feature set. Open it in a browser. |
| `theme/KritaIBIS.colors` | An installable Krita colour scheme matching the ibis greys/blue. Not installed. |
| `plugin/pykrita/ibisui/` | Optional Krita Python plugin: ibis quick-access strip, 3-column tool grid, **ibis bottom bar docker** and an **Ibis Mode** toggle action. Action IDs verified against the installed Krita action data. Not installed. |

## Machine scanned

* Krita **6.0.4.1** (`/usr/bin/krita`, RPM `krita-6.0.4.1-1.fc45.x86_64`)
* Fedora 45 KDE, Wayland, Qt 6.11.2, KF6 KXMLGUI 6.32
* Resources `/usr/share/krita` (+ `kritaplugins`), user config `~/.config/kritarc`
* **Python bindings are present** and usable:
  `/usr/lib64/krita-python-libs/krita/` (`krita.so`, PyQt6, Python 3.15) —
  so the plugin route is real on this machine, not theoretical.
* Krita reads global Qt stylesheets from `~/.local/share/krita/css_styles/`
  (`cssStylePresetName` is present in `kritarc`) — the QSS restyle route also exists.

## Using the test bench

1. Open `prototype/index.html` (double-click, or serve the folder).
2. The following work for real: brush, eraser, bucket fill, eyedropper, size/opacity,
   smoothing, colour (HSB square, sliders, hex, palette, 100-entry history), layers
   (add/duplicate/delete/merge/visibility/opacity/blend/clipping/alpha-lock/clear),
   undo/redo (12 steps, pixels and layer structure), fullscreen, grid, flip, rotate,
   1/2/3-column tool popup.
3. Stub tools (transform, magic wand, lasso, filter, smudge, blur, special pen, vector,
   text, frame divider, canvas) are selectable and just report what they would map to —
   they are not pretending to be implemented.
4. Press **M** (or the last quick-access button) to overlay the Krita mapping on every
   control — that overlay is the point of the exercise: it shows which real Krita feature
   each ibis control has to be bound to.

## What this is not

It is not a theme for your installed Krita and not a patch. Getting Krita to *literally*
look like ibisPaint requires editing Krita's C++ UI (see the report, §2.4). What is shipped
here is (a) the honest analysis, (b) the target design, rendered, and (c) two real,
installable artifacts that move Krita as far as configuration allows.
