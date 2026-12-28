# ChromaCraft Limitations

1. **The `+` entry point needs CanvasStudio.** ChromaCraft does not create the
   Colour panel itself. It attaches the `+` button to the pinned CanvasStudio
   panel that contains the `Wide Gamut Color Selector` and `Palette` tabs.
   The ChromaCraft window can still be opened directly if the entry point is
   not available.

2. **Palette import is removed.** ChromaCraft and OmniColor no longer edit
   Krita palette files or add colors to palettes. The old "Add to Palette"
   button and dialog are replaced by `Add as Layer`. Export to `.gpl`, CSS and
   JSON still downloads a palette file, but it does not change Krita palettes.

3. **Add as Layer needs an open document and a supported color model.**
   Each click adds a new transparent paint layer with the generated color
   groups in the bottom-right corner of the canvas (about 6% of the canvas
   area). RGBA U8/U16/F16/F32, GRAYA U8/U16 and CMYKA U8/U16 documents are
   supported. Other document color models show a warning and add no layer.
   The block is drawn in the document's own color space, so colors can differ
   slightly in wide-gamut or CMYK documents.

4. **Test probe is test-only.** `tests/krita_probe` (`ccprobe`) auto-runs UI
   tests and quits Krita when loaded. Do not install it into a normal Krita
   profile.

5. **Krita 5 path is untested.** The code has PyQt5 import fallbacks, but all
   runs and checks used Krita 6.0.4.1 / PyQt6.

6. **Clipboard crash workaround.** Krita 6.0.4.1 can crash in
   `KisClipboard::clipboardDataChanged()` when `mimeData()` is null. The
   headless test runs used an `LD_PRELOAD` shim for that crash. Normal desktop
   runs do not load the shim.
