#!/usr/bin/env bash
# Canvas Studio installer. Writes only inside the user's Krita resource
# directory; never touches /usr or the Krita installation.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="${XDG_DATA_HOME:-$HOME/.local/share}/krita/pykrita"
CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/kritarc"

case "$DEST" in
    /*) ;;
    *) echo "Refusing to install into a relative path: $DEST" >&2; exit 1 ;;
esac
if [ -z "$DEST" ] || [ "$DEST" = "/" ]; then
    echo "Refusing to install into: $DEST" >&2
    exit 1
fi

mkdir -p "$DEST"
rm -rf -- "${DEST:?}/canvasstudio"
cp -r "$HERE/canvasstudio" "$DEST/canvasstudio"
cp "$HERE/canvasstudio.desktop" "$DEST/kritapykrita_canvasstudio.desktop"
find "$DEST/canvasstudio" -name __pycache__ -type d -prune -exec rm -rf {} +

set_enabled() {
    if command -v kwriteconfig6 >/dev/null 2>&1; then
        kwriteconfig6 --file "$CONFIG" --group python --key enable_canvasstudio true
        return
    fi
    if command -v kwriteconfig5 >/dev/null 2>&1; then
        kwriteconfig5 --file "$CONFIG" --group python --key enable_canvasstudio true
        return
    fi
    python3 - "$CONFIG" <<'PY'
import os, shutil, sys, tempfile
path = sys.argv[1]
try:
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        lines = handle.read().splitlines()
except FileNotFoundError:
    lines = []
lines = list(lines)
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
    lines.extend(["[python]", "enable_canvasstudio=true"])
else:
    end = len(lines)
    for index in range(header + 1, len(lines)):
        stripped = lines[index].strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            end = index
            break
    key_index = None
    for index in range(header + 1, end):
        if lines[index].split("=", 1)[0].strip() == "enable_canvasstudio":
            key_index = index
            break
    if key_index is None:
        lines.insert(header + 1, "enable_canvasstudio=true")
    else:
        lines[key_index] = "enable_canvasstudio=true"
        for index in range(end - 1, key_index, -1):
            if lines[index].split("=", 1)[0].strip() == "enable_canvasstudio":
                del lines[index]
text = "\n".join(lines).rstrip("\n") + "\n"
try:
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        old = handle.read()
except FileNotFoundError:
    old = None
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
}

set_enabled

cat <<EOF
Canvas Studio installed to $DEST

Start Krita: the toolbox, the main controls and the brush editor attach
themselves to every Krita window. Log: ${XDG_DATA_HOME:-$HOME/.local/share}/krita/canvasstudio/canvasstudio.log

Remove with ./uninstall.sh
EOF
