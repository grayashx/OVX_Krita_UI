#!/usr/bin/env bash
# Removes Canvas Studio only. Krita itself, its artwork and its settings stay.
set -euo pipefail

DEST="${XDG_DATA_HOME:-$HOME/.local/share}/krita/pykrita"
CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/kritarc"

case "$DEST" in
    /*) ;;
    *) echo "Refusing to remove from a relative path: $DEST" >&2; exit 1 ;;
esac
if [ -z "$DEST" ] || [ "$DEST" = "/" ]; then
    echo "Refusing to remove from: $DEST" >&2
    exit 1
fi

rm -rf -- "${DEST:?}/canvasstudio"
rm -f -- "${DEST:?}/kritapykrita_canvasstudio.desktop"

for tool in kwriteconfig6 kwriteconfig5; do
    if command -v "$tool" >/dev/null 2>&1; then
        "$tool" --file "$CONFIG" --group python --key enable_canvasstudio --delete
        echo "Canvas Studio removed."
        exit 0
    fi
done

python3 - "$CONFIG" <<'PY'
import os, shutil, sys, tempfile
path = sys.argv[1]
try:
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        lines = handle.read().splitlines()
except FileNotFoundError:
    sys.exit(0)
out = []
in_python = False
changed = False
for line in lines:
    stripped = line.strip()
    if stripped.startswith("[") and stripped.endswith("]"):
        in_python = stripped[1:-1].strip() == "python"
        out.append(line)
        continue
    if in_python and stripped.split("=", 1)[0].strip() == "enable_canvasstudio":
        changed = True
        continue
    out.append(line)
if changed:
    directory = os.path.dirname(path) or "."
    try:
        shutil.copy2(path, path + ".bak")
    except OSError:
        pass
    fd, temp = tempfile.mkstemp(prefix="kritarc-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write("\n".join(out).rstrip("\n") + "\n")
        os.replace(temp, path)
    except Exception:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise
PY
echo "Canvas Studio removed."
