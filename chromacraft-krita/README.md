# ChromaCraft for Krita

ChromaCraft is a native Python plugin for Krita. It is an interactive color
harmony engine that builds palettes from a base color, exports them, and
adds the generated color groups to a transparent layer on the canvas.

## Requirements

- Krita 6 with Python plugins enabled (Krita 5 fallbacks exist in the code).
- CanvasStudio plugin (`canvasstudio`) for the `+` entry point. ChromaCraft
  adds the `+` button inside the CanvasStudio Colour panel.

## Install

1. Copy the `chromacraft/` folder and `chromacraft.desktop` into your Krita
   Python plugin folder:

   ```sh
   cp -r chromacraft chromacraft.desktop ~/.local/share/krita/pykrita/
   ```

2. In Krita open `Tools > Scripts > Configure Krita > Python Plugin Manager`,
   enable **ChromaCraft**, and restart Krita.
   You can also set this key in `kritarc`:

   ```ini
   [python]
   enable_chromacraft=true
   ```

The installer writes only inside the user's Krita resource folder.
No Krita source or binary file is changed.

## Open ChromaCraft

1. In Krita, click the **Colour** button (tooltip `Colour selectors`) on the
   CanvasStudio main controls bar.
2. A pinned panel opens with two tabs: `Wide Gamut Color Selector` and
   `Palette`.
3. Click the `+` button at the right end of that tab bar (tooltip
   `Open ChromaCraft`).
4. ChromaCraft opens in its own window, like Krita's Brush Editor window.
   It is not embedded as a Docker tab.
5. Click `+` again to raise the same window. Close it and click `+` to open a
   new window.

The `+` is not added to the Palette Docker and not added to the main controls
bar.

## Add as Layer

- `Add as Layer` works in both the ChromaCraft and OmniColor windows.
- Every click adds a new transparent paint layer at the top of the layer stack
  and makes it active, named `ChromaCraft colours` or `OmniColor colours`.
- The layer shows the generated color groups in the bottom-right corner of
  the canvas. Each group has a short label and its swatches. The block covers
  about 6% of the canvas area, with a small margin from the edges.
- All other pixels of the layer stay transparent. The layer can be moved,
  hidden, painted on, or deleted like any normal paint layer.
- A document must be open. The palette import system is removed.

## Features

- 9 harmony modes, RGB and RYB wheel, HSV and OKLCH spaces.
- 40 style profiles from the reference Swatch Tool (see
  [docs/STYLE_LIST.md](docs/STYLE_LIST.md)).
- Palette ratio preview with adjustable proportions and lock support.
- Add as Layer with grouped swatches in the canvas corner.
- Export to GPL, CSS variables and JSON.
- Saved palettes in local storage.
- OmniColor Studio: material palette engine with a base color, style
  profiles, lighting controls (power, depth, shift), and a custom material
  library with JSON export and import.
- Responsive layout.

## Files

- `chromacraft/` - plugin source (all Python).
- `chromacraft.desktop` - Krita plugin manifest.
- `docs/PARITY_CHECKLIST.md` - feature checklist against the reference HTML.
- `docs/STYLE_LIST.md` - the 40 style profiles.
- `docs/TEST_REPORT.md` - what was checked and what could not be checked.
- `docs/LIMITATIONS.md` - known limits.
- `tests/` - parity harness and headless Krita probe (test-only, do not
  install the probe into a normal Krita profile).
