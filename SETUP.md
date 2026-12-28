# OVX Krita UI — New User Setup Guide

This guide is for a new Krita 6 user on Linux. It explains how to install the
Python plugins and how to get the patched Krita build for the brush preview.

## What is in this repository?

| Part | What it gives you |
| --- | --- |
| `canvasstudio/` | Canvas Studio plugin: compact bars and panels, colour drop, smart shape, reference window, preset editing and the floating brush editor. |
| `chromacraft-krita/` | ChromaCraft and OmniColor colour plugin. |
| `krita-shell-ui/` | Shell UI plugin for the window layout and toolbars. |
| `krita-ibis/` | Patched Krita source files, build scripts and the ibis UI plugin. The patched Krita source files add the full-width brush stroke preview layout. |

The Python plugins work in normal Krita 6. The brush stroke preview layout and
previews for new brushes are C++ changes in Krita itself. They are **not**
inside the Python plugins. For those, you need the patched Krita build from the
last section of this guide.

## 1. Install the Python plugins (one step)

Requirements: Krita 6, and the `python3` command for the installer.

1. On GitHub open the repository and click **Code > Download ZIP**.
2. Unpack the ZIP. Open a terminal in the unpacked folder.
3. Close Krita if it is open.
4. Run:

```bash
bash install.sh
```

The script copies the three plugins into:

```text
~/.local/share/krita/pykrita/
```

It also enables them in `~/.config/kritarc` and keeps a backup as
`kritarc.bak`. It does not write to `/usr` or change the Krita install.

5. Start Krita.
6. Open **Tools > Scripts > Configure Krita > Python Plugin Manager**.
7. Make sure **Canvas Studio**, **ChromaCraft** and **Shell UI** are ticked.
   Click OK if you changed anything, then restart Krita.

The installer already sets the plugin keys. Check the plugin manager once in
case Krita rewrote its config while it was running.

### Manual install (if you do not want to run the script)

```bash
mkdir -p ~/.local/share/krita/pykrita
cp -r canvasstudio/canvasstudio ~/.local/share/krita/pykrita/
cp canvasstudio/canvasstudio.desktop ~/.local/share/krita/pykrita/kritapykrita_canvasstudio.desktop
cp -r chromacraft-krita/chromacraft ~/.local/share/krita/pykrita/
cp chromacraft-krita/chromacraft.desktop ~/.local/share/krita/pykrita/
cp -r krita-shell-ui/plugin/pykrita/shellui ~/.local/share/krita/pykrita/
cp krita-shell-ui/plugin/pykrita/shellui.desktop ~/.local/share/krita/pykrita/
```

Then tick the three plugins in the Python Plugin Manager and restart Krita.

## 2. Turn on the features

- **Canvas Studio:** the main controls bar, toolbox and brush panel appear on
  the Krita window after a document is open. Use the **Lasso** button and its
  Lasso Fill / Lasso Erase rows to turn on the lasso tool: Fill fills the lasso
  with the foreground colour, Erase clears it solidly. It does not change your
  brush or load a brush preset. Colour drop and smart shape are in the floating
  brush panel.
- **ChromaCraft:** click **Colour** on the Canvas Studio bar. In the panel tab
  bar click the **+** button (tooltip `Open ChromaCraft`). ChromaCraft needs
  Canvas Studio.
- **OmniColor:** open ChromaCraft and switch to its OmniColor side/window.
- **Shell UI:** use **Tools > Scripts > Toggle Shell UI** to switch the layout
  on or off.

## 3. Get the patched Krita build for the brush preview

The full-width brush stroke preview is a change in Krita's C++ source. The
repository stores only the changed source files and the build scripts. It does
not store the full Krita source or a prebuilt Krita binary.

The easiest way is to build Krita 6.0.4.1 on Linux with these changed files.
These steps were tested on Fedora 45 with Krita 6.0.4.1. Package names and
versions differ on other distributions. The build takes a long time and needs
several GB of free disk space.

### 3.1 Install build tools and Krita build dependencies

On Fedora:

```bash
sudo dnf install cmake ninja-build gcc gcc-c++
sudo dnf builddep krita
```

On Debian or Ubuntu, use your distribution's build instructions for Krita 6
and install `cmake`, `ninja-build`, a C++ compiler, Qt 6 development packages
and the KDE Frameworks 6 development packages.

Krita also needs the C++ libraries **Immer**, **Zug** and **Lager** when your
distribution does not package them. On Fedora they were built from source into
`~/.local/krita-ibis-deps`:

```bash
mkdir -p ~/krita-deps-src
cd ~/krita-deps-src
git clone https://github.com/arximboldi/immer.git
git clone https://github.com/arximboldi/zug.git
git clone https://github.com/arximboldi/lager.git
for dep in immer zug lager; do
    cmake -S "$dep" -B "$dep/build" -G Ninja \
        -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_INSTALL_PREFIX="$HOME/.local/krita-ibis-deps" \
        -DCMAKE_PREFIX_PATH="$HOME/.local/krita-ibis-deps" \
        -DBUILD_TESTING=OFF
    ninja -C "$dep/build" install
done
```

If your distribution packages these libraries, you can skip this step and set
`KRITA_DEPS` later to the package prefix if needed.

### 3.2 Download the official Krita 6.0.4.1 source

```bash
cd OVX_Krita_UI/krita-ibis
mkdir -p src
curl -L -o /tmp/krita-6.0.4.1.tar.xz \
    https://download.kde.org/stable/krita/6.0.4.1/krita-6.0.4.1.tar.xz
tar -xf /tmp/krita-6.0.4.1.tar.xz -C /tmp
mv /tmp/krita-6.0.4.1 src/krita
```

If the download is slow, this repository has a resumable downloader:

```bash
bash scripts/fetch-source.sh /tmp/krita-6.0.4.1.tar.xz
```

### 3.3 Apply the patched files from this repository

The changed Krita files are in `krita-ibis/src/krita-6.0.4.1/`. Copy them on
top of the official source:

```bash
cp -a src/krita-6.0.4.1/. src/krita/
```

This adds the brush stroke preview cache and the other Krita UI changes.

### 3.4 Fix the PyQt6 SIP version if the build asks for it

Krita 6.0.4.1 ships with `abi-version = "13.0"` in:

```text
krita-ibis/src/krita/plugins/extensions/pykrita/sip/pyproject.toml
```

On Fedora 45 the installed PyQt6-SIP required `13.8`. If the build stops with
an error like `ABI v13.0 is being targeted but the PyKrita.krita module
requires v13.8`, change `abi-version` in that file to the version shown in the
error.

### 3.5 Build and install the patched Krita

```bash
JOBS=6 bash scripts/build-ibis-krita.sh
```

This configures, builds and installs Krita into an isolated folder:

```text
~/.local/krita-ibis
```

It also creates the launcher:

```text
~/.local/bin/krita-ibis-build
```

and a menu entry called **Krita (ibis build)**. Your normal system Krita stays
untouched. You can lower `JOBS` if you have little RAM.

### 3.6 Run the patched build

Start Krita with:

```bash
~/.local/bin/krita-ibis-build
```

or choose **Krita (ibis build)** from your application menu. The Python
plugins are shared with your normal Krita profile, so they load there too.
Open the **Brush Presets** docker in Details view. Every preset should now show
a full-width brush stroke, including presets of engines that draw nothing on
an empty canvas, and newly saved brushes.

## Uninstall

Remove the Python plugins and their config keys:

```bash
rm -rf ~/.local/share/krita/pykrita/canvasstudio
rm -f ~/.local/share/krita/pykrita/kritapykrita_canvasstudio.desktop
rm -rf ~/.local/share/krita/pykrita/chromacraft
rm -f ~/.local/share/krita/pykrita/chromacraft.desktop
rm -rf ~/.local/share/krita/pykrita/shellui
rm -f ~/.local/share/krita/pykrita/shellui.desktop
```

Edit `~/.config/kritarc` and remove `enable_canvasstudio`,
`enable_chromacraft` and `enable_shellui` under `[python]`.

Remove the patched Krita build:

```bash
rm -rf ~/.local/krita-ibis
rm -f ~/.local/bin/krita-ibis-build
rm -f ~/.local/share/applications/krita-ibis-build.desktop
```

## Limits

- The prebuilt Krita build is not in this repository. The guide above builds
  it from source on Linux.
- Windows and macOS builds are not covered by these scripts or steps.
- The Python plugins alone give the Canvas Studio, ChromaCraft and Shell UI
  features. They do not add the brush stroke preview layout to stock Krita.
