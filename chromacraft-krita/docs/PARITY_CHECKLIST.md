# ChromaCraft Parity Checklist

Reference: `tests/fixtures/chromacraft-reference.html`.

Status values: **ported** means the feature is present in the Python source.
Live UI confirmation is listed in `TEST_REPORT.md`.

## Core engine

- [x] Ported: base color hex input and validation.
- [x] Ported: color wheel drag (RGB and RYB wheels).
- [x] Ported: HSV box and OKLCH space.
- [x] Ported: 9 harmony modes (complementary, split complementary, triadic,
  analogous 3, analogous 5, tetradic, square, compound, monochromatic).
- [x] Ported: harmony spread angle control for modes that use it.
- [x] Ported: tone step slider with Base reset.
- [x] Ported: color locks and lock-aware regeneration.
- [x] Ported: randomize harmony with Space shortcut.
- [x] Ported: reset all defaults.

## Style and proportions

- [x] Ported: 40 style profiles (see `STYLE_LIST.md`).
- [x] Ported: palette ratio preview and ratio summary.
- [x] Ported: per-color proportion sliders that keep the total at 100%.
- [x] Ported: rendering style selector with grouped style options.
- [x] Ported: style description under the selector.

## Export and storage

- [x] Ported: Copy CSS Variables.
- [x] Ported: Copy JSON.
- [x] Ported: Download GIMP/Krita `.gpl`.
- [x] Ported: Export Krita `.gpl` with file dialog.
- [x] Ported: Save Palette bookmarks and load/delete saved entries.
- [x] Ported: proportion settings persisted between sessions.

## Krita integration

- [x] Ported: Import to Palette lists real Krita palettes.
- [x] Ported: Import dialog shows palette name, color count and group count.
- [x] Ported: Adds a dedicated ChromaCraft group.
- [x] Ported: Preserves existing swatches and groups.
- [x] Ported: Skips duplicate swatches by name and color.
- [x] Ported: Saves through the Palette Docker save button/slot and reports
  `save_method: "palette docker"`.
- [x] Ported: Falls back to `palette.save()` (`libkis`) and then direct file
  write (`direct file`).
- [x] Ported: Refreshes the Palette Docker view after import.
- [x] Ported: `+` button in the Colour panel tab bar (Wide Gamut Color
  Selector + Palette tabs), tooltip `Open ChromaCraft`.
- [x] Ported: `+` opens ChromaCraft as its own top-level window, not as a
  Docker tab.
- [x] Ported: second `+` click raises the same window.
- [x] Removed: Palette Docker `+` bar integration (`palette_docker_integration.py`
  is gone).

## Layout

- [x] Ported: responsive header, main columns and workspace reflow.
- [x] Ported: color tile grid and proportion field reflow.

## Not claimed

- [ ] Live visual check after the latest `+` button move. See
  `TEST_REPORT.md`.
