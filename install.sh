#!/usr/bin/env bash
# OVX Krita UI one-step installer.
# Installs the Canvas Studio, ChromaCraft and Shell UI Python plugins into the
# current user's Krita plugin folder and enables them in kritarc.
# It never writes to /usr or changes the Krita installation.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="${XDG_DATA_HOME:-$HOME/.local/share}/krita/pykrita"
CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/kritarc"

for path in \
    "$HERE/canvasstudio/canvasstudio" \
    "$HERE/canvasstudio/canvasstudio.desktop" \
    "$HERE/chromacraft-krita/chromacraft" \
    "$HERE/chromacraft-krita/chromacraft.desktop" \
    "$HERE/krita-shell-ui/plugin/pykrita/shellui" \
    "$HERE/krita-shell-ui/plugin/pykrita/shellui.desktop"; do
    if [ ! -e "$path" ]; then
        echo "Missing plugin file: $path" >&2
        echo "Run this script from the unpacked OVX_Krita_UI repository." >&2
        exit 1
    fi
done

if command -v pgrep >/dev/null 2>&1 && pgrep -x krita >/dev/null 2>&1; then
    echo "Note: Krita is running. Close it before installing, then start it again."
fi

mkdir -p "$DEST"

install_plugin() {
    local src_dir="$1"
    local src_desktop="$2"
    local name="$3"
    local desktop_name="$4"
    rm -rf -- "${DEST:?}/$name"
    cp -r "$src_dir" "$DEST/$name"
    cp "$src_desktop" "$DEST/$desktop_name"
    find "$DEST/$name" -name __pycache__ -type d -prune -exec rm -rf {} +
}

install_plugin "$HERE/canvasstudio/canvasstudio" \
    "$HERE/canvasstudio/canvasstudio.desktop" \
    "canvasstudio" "kritapykrita_canvasstudio.desktop"
install_plugin "$HERE/chromacraft-krita/chromacraft" \
    "$HERE/chromacraft-krita/chromacraft.desktop" \
    "chromacraft" "chromacraft.desktop"
install_plugin "$HERE/krita-shell-ui/plugin/pykrita/shellui" \
    "$HERE/krita-shell-ui/plugin/pykrita/shellui.desktop" \
    "shellui" "shellui.desktop"

# Enable the three plugins in [python] without changing other settings.
python3 - "$CONFIG" <<'PY'
import os
import shutil
import sys
import tempfile

path = sys.argv[1]
keys = ["enable_canvasstudio", "enable_chromacraft", "enable_shellui"]
try:
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        old = handle.read()
except FileNotFoundError:
    old = None
lines = old.splitlines() if old is not None else []

header = None
for index, line in enumerate(lines):
    stripped = line.strip()
    if stripped.startswith("[") and stripped.endswith("]"):
        if stripped[1:-1].strip() == "python":
            header = index
            break
if header is None:
    if lines and lines[-1].strip():
        lines.append("")
    lines.extend(["[python]"] + ["%s=true" % key for key in keys])
else:
    end = len(lines)
    for index in range(header + 1, len(lines)):
        stripped = lines[index].strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            end = index
            break
    existing = {}
    remove = []
    for index in range(header + 1, end):
        key = lines[index].split("=", 1)[0].strip()
        if key in keys:
            existing[key] = index
            remove.append(index)
    insert_at = header + 1
    for offset, key in enumerate(keys):
        lines.insert(insert_at + offset, "%s=true" % key)
        for index in remove:
            if index >= insert_at:
                remove[remove.index(index)] = index + 1
    for index in sorted(set(remove), reverse=True):
        if index >= header + 1 + len(keys):
            del lines[index]

text = "\n".join(lines).rstrip("\n") + "\n"
if old != text:
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    if os.path.exists(path):
        try:
            shutil.copy2(path, path + ".bak")
        except OSError:
            pass
    fd, temp = tempfile.mkstemp(prefix="kritarc-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(temp, path)
    except Exception:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise
PY

cat <<EOF
OVX Krita UI plugins installed to:
  $DEST

Enabled in:
  $CONFIG

Next steps:
  1. Start Krita.
  2. Open Tools > Scripts > Configure Krita > Python Plugin Manager.
  3. Check that Canvas Studio, ChromaCraft and Shell UI are ticked, then restart Krita.
  4. Shell UI: use Tools > Scripts > Toggle Shell UI.
  5. ChromaCraft: open the Colour panel, then click the + button.

The brush stroke preview layout needs the patched Krita build.
See SETUP.md for the build steps.
EOF
