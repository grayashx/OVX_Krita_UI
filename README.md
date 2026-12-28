# OVX Krita UI

Krita UI plugins and the patched Krita build used by OVX.

## Components

| Folder | What it is |
| --- | --- |
| `canvasstudio/` | Main Krita plugin: compact surfaces, bars, brush panel, layer tools, lasso, reference window and preset editing. |
| `chromacraft-krita/` | Colour plugin: ChromaCraft palettes, harmonies and the OmniColor material engine. |
| `krita-shell-ui/` | Shell UI plugin for the Krita window and toolbars. |
| `krita-ibis/` | Krita Ibis overlay plugin, build scripts, docs and the patched Krita C++ files, including the brush stroke preview cache. |

## Install the Python plugins

Each plugin folder can be copied into Krita's user plugin folder:

```sh
~/.local/share/krita/pykrita/
```

Canvas Studio has an installer:

```sh
bash canvasstudio/install.sh
```

Then open Krita and enable the plugin under **Settings -> Configure Krita -> Python Plugin Manager**.

The patched Krita build in `krita-ibis/` is needed for the brush stroke preview layout. See `krita-ibis/README.md` and `krita-ibis/docs/05-build-install-rollback.md`.
