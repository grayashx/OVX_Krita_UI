# Build, install and rollback — current state

## What is installed on this machine right now

**User-prefix overlay (no root used, fully reversible):**

| Path | Content |
|---|---|
| `~/.local/share/krita/color-schemes/KritaIBIS.colors` | ibis grey/blue colour scheme |
| `~/.local/share/krita/pykrita/ibisui.desktop` + `ibisui/` | plugin: quick access, 3-column tools, bottom bar, ibis-mode toggle |
| `~/.local/bin/krita-ibis` | launcher |
| `~/.local/share/applications/krita-ibis.desktop` | menu entry "Krita (ibis UI)" |
| `~/.config/kritarc` | `[General] ColorScheme=Krita IBIS` (original backed up) |

Install log: `~/.local/share/krita/.ibis-install-manifest`
Backups: `~/.local/share/krita/.ibis-backups/`

**Rollback (verified lossless in a scratch HOME):**

```bash
bash scripts/uninstall-overlay.sh
```

That test asserted: kritarc restored byte-identical, scheme/launcher/desktop entry removed,
a pre-existing `ibisui.desktop` restored. `/usr` is never touched — `rpm -V krita` is clean.

**Toolchain installed (root, from `dnf`):** cmake 4.3.0, ninja 1.13.2, gcc/g++ 16.2.1,
plus Krita's BuildRequires (`dnf builddep krita`, 201 packages / 180 MiB download).
No Krita package was upgraded or replaced.

## Source for the fork

`src/krita-6.0.4.1.tar.xz` — the official KDE release tarball matching the installed
6.0.4.1. A `git clone` of the upstream tag was tried first and abandoned: the clone
(≈250 MB, history included) kept dying on this connection. The tarball is resumable
(`curl -C -`), which is why it is used instead.

## Finishing the build

```bash
cd krita-ibis
tar -xf src/krita-6.0.4.1.tar.xz -C src          # -> src/krita-6.0.4.1
JOBS=6 bash scripts/build-ibis-krita.sh           # configure + build + install
```

The script installs into `~/.local/krita-ibis` (isolated prefix) and creates
`~/.local/bin/krita-ibis-build` — so the forked build and the distro Krita can coexist.

**Rollback of a build:**

```bash
rm -rf ~/.local/krita-ibis ~/.local/bin/krita-ibis-build \
       ~/.local/share/applications/krita-ibis-build.desktop
```

Nothing else is written outside the build tree.

## Finished state (verified in the running app)

Build and install are done and the fork runs side by side with the distro Krita.

* Source: official `krita-6.0.4.1.tar.xz`, extracted to `src/krita-6.0.4.1`
  (`src/krita` is a symlink to it). `krita --version` of the build prints `6.0.4.1`.
* Configure needs `-DBUILD_WITH_QT6=ON -DALLOW_UNSTABLE=QT6` (Krita 6 still
  defaults to Qt5) plus `CMAKE_PREFIX_PATH=$HOME/.local/krita-ibis-deps`, where
  Immer / Zug / Lager were installed from their GitHub tags (Fedora packages none
  of them).
* One source fix was required: `plugins/extensions/pykrita/sip/pyproject.toml`
  had `abi-version = "13.0"` while the installed PyQt6-SIP is 13.8; changed to
  `13.8`, otherwise the PyKrita module fails to build.
* Installed with `ninja -C build install` into `~/.local/krita-ibis` (264 MB).
  Launcher: `~/.local/bin/krita-ibis-build`, desktop entry
  `~/.local/share/applications/krita-ibis-build.desktop`.
* Plugin overlay: `~/.local/share/krita/pykrita/{ibisui.desktop,ibisui/}`,
  colour scheme `~/.local/share/krita/color-schemes/KritaIBIS.colors`, activated
  with `[python] enable_ibisui=true` plus `[General] ColorScheme=Krita IBIS` in
  `~/.config/kritarc` (Krita may rewrite kritarc on exit: write the keys while
  Krita is closed and re-check with grep).
* The distro install is untouched; `rpm -V krita` stays clean.

![Ibis mode running](img/ibis-mode.png)

Three dockers, and what each one puts on screen:

| piece | result |
|---|---|
| active palette | `palette.window=#474747`, `palette.base=#383838` (ibis grey) |
| Ibis Quick Access | thin 46 px icon strip, fixed to the left edge, no title bar |
| Ibis Tools | 3-column Tool Select grid, opened by the "Tools" slot, hidden otherwise |
| Ibis Bottom Bar | one bottom panel, two rows and no title bar: the quick slider (`35.0px` + slider, `100%` + slider) above the nine Main Toolbar slots (Brush/Eraser, Tools, Properties, Color, Full, Undo, Redo, Layer, Back) |
| size control | `view.setBrushSize()` round trip: 35.0 -> 40.0 -> 35.0 |
| opacity control | `view.setPaintingOpacity()` round trip: 1.0 -> 0.5 -> 1.0 |
| hidden by Ibis Mode | ToolBox, Tool Options, Preset docker, the four colour selectors, the main toolbar and the status bar; Layers stays on the right |

Notes for future edits of `plugin/pykrita/ibisui/__init__.py`:

* libkis keeps one Docker instance per window, created before Krita has made its
  per-window actions; the strip contents are therefore built lazily in
  `showEvent`, not in `__init__`, or the visible copy comes out empty.
* A `QTimer` owned by the docker itself never fired inside Krita 6, so the
  size/opacity values are refreshed by a module-level timer every 300 ms.
* Hiding a `KisToolBar` does not stick — Krita shows it again on the next dock
  layout change. `QMainWindow.removeToolBar()` does, which is what ibis mode
  uses for the top toolbars.
* Krita opens a document into a fresh window (or swaps its default panels back
  in when the start page goes away), so the layout is re-applied on
  `Notifier.windowCreated` and a few seconds into startup, not just once.
* Canvas-only mode looked like the easy way to drop the toolbar, but in this
  build it blanks the window on the start page, so it is not used.
* New dockers are restored at title-bar size; `setMinimumWidth` /
  `setMinimumHeight` on each Docker plus `_arrange_ibis_dockers()` are what keep
  the ibis panels from collapsing.
* Krita 6 nests dock positions (`DockWidgetFactoryBase.DockPosition.DockLeft`)
  and exposes `Window.activeView()`; both are handled in helpers.
* After every edit, copy the file to `~/.local/share/krita/pykrita/ibisui/` and
  restart — the running Krita keeps the old module.

## Known limits

* The distro Krita never imported the plugin (no `ibisui-import.log`); the built
  fork does, so use `krita-ibis-build` for the ibis UI.
* Sliding overlay panels, the gallery screen and the canvas-only touch UI of
  ibisPaint are not implemented; this is a docker layout + theme, not a rewrite
  of Krita's window.
