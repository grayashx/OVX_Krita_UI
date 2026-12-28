# OVX Krita UI

Krita UI plugins and the patched Krita build used by OVX.

## Quick start for a new user

1. Install **Krita 6**.
2. Download this repository as a ZIP from GitHub and unpack it.
3. Close Krita. In the unpacked folder run:

```bash
bash install.sh
```

This installs and enables **Canvas Studio**, **ChromaCraft** and **Shell UI** in
your Krita user profile.

4. Start Krita. Open **Tools > Scripts > Configure Krita > Python Plugin Manager**
   and check that the three plugins are ticked. Restart Krita if you changed
   anything.
5. Open the **Brush Presets** docker in Details view to use the stroke preview
   layout. That layout needs the patched Krita build, which is not included as a
   binary in this repository.

Read the full step-by-step guide in [SETUP.md](SETUP.md). It covers the plugin
install, how to use each feature, how to build the patched Krita 6.0.4.1 for
the brush preview, and how to uninstall everything.

## What the installer gives you

| Part | What it gives you |
| --- | --- |
| `canvasstudio/` | Main Krita plugin: compact surfaces, bars, brush panel, layer tools, Lasso Fill / Lasso Erase tool, colour drop, smart shape, reference window and preset editing. |
| `chromacraft-krita/` | Colour plugin: ChromaCraft palettes, harmonies and the OmniColor material engine. |
| `krita-shell-ui/` | Shell UI plugin for the Krita window and toolbars. |
| `krita-ibis/` | Patched Krita C++ files and build scripts for the brush stroke preview cache and UI changes, plus the ibis UI plugin and docs. |

## Plugin features vs patched Krita

- The Python plugins install with `bash install.sh`. They give Canvas Studio,
  ChromaCraft and Shell UI.
- The full-width brush stroke preview, drawn fallback strokes for every preset,
  and stroke previews for new brushes are changes in Krita's C++ source. They
  need the patched Krita build. See [SETUP.md](SETUP.md) for the build steps.
- Uninstall instructions are in [SETUP.md](SETUP.md#uninstall).
