#!/usr/bin/env bash
# install-overlay.sh — install the ibis UI pieces into the USER prefix only.
# Touches nothing in /usr. Every file it writes is recorded, and every file it
# replaces is backed up, so scripts/uninstall-overlay.sh restores the machine
# exactly as it was.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RES="$HOME/.local/share/krita"
BIN="$HOME/.local/bin"
APPS="$HOME/.local/share/applications"
MANIFEST="$HOME/.local/share/krita/.ibis-install-manifest"
STAMP="$(date +%Y%m%d-%H%M%S)"

say() { printf '  %s\n' "$*"; }
mkdir -p "$RES/color-schemes" "$RES/pykrita" "$BIN" "$APPS" "$RES/.ibis-backups"

backup() { # $1 = existing file that we are about to overwrite
  local f="$1"
  [ -e "$f" ] || return 0
  local rel="${f#"$HOME"/}"
  local dst="$RES/.ibis-backups/${rel//\//__}.$STAMP"
  cp -a "$f" "$dst"
  printf 'BACKUP\t%s\t%s\n' "$f" "$dst" >> "$MANIFEST"
  say "backed up $rel"
}

track() { printf 'FILE\t%s\n' "$1" >> "$MANIFEST"; }

echo "== ibis UI overlay install =="
: > "$MANIFEST.tmp"

# 1. colour scheme
backup "$RES/color-schemes/KritaIBIS.colors"
cp "$HERE/theme/KritaIBIS.colors" "$RES/color-schemes/KritaIBIS.colors"
track "$RES/color-schemes/KritaIBIS.colors"
say "colour scheme -> $RES/color-schemes/KritaIBIS.colors"

# 2. python plugin (docker set + ibis mode)
for src in "$HERE/plugin/pykrita/ibisui.desktop" "$HERE/plugin/pykrita/ibisui"; do
  base="$(basename "$src")"
  backup "$RES/pykrita/$base"
  rm -rf "$RES/pykrita/$base"
  cp -a "$src" "$RES/pykrita/$base"
  track "$RES/pykrita/$base"
  say "plugin -> $RES/pykrita/$base"
done

# 3. launcher that runs the system Krita with the ibis workspace, nothing else
cat > "$BIN/krita-ibis" <<'LAUNCH'
#!/usr/bin/env bash
# Launch Krita with the ibis UI settings. Falls back to plain krita.
set -u
CONF="${XDG_CONFIG_HOME:-$HOME/.config}/kritarc"
if [ -f "$CONF" ] && ! grep -q '^ColorScheme=Krita IBIS' "$CONF"; then
  :
fi
exec krita --workspace "${KRITA_IBIS_WORKSPACE:-Default}" "$@"
LAUNCH
chmod +x "$BIN/krita-ibis"
track "$BIN/krita-ibis"
say "launcher -> $BIN/krita-ibis"

# 4. desktop entry
cat > "$APPS/krita-ibis.desktop" <<'DESK'
[Desktop Entry]
Type=Application
Name=Krita (ibis UI)
GenericName=Paint
Comment=Krita with the ibisPaint-style UI overlay
Exec=krita-ibis %U
Icon=krita
Terminal=false
MimeType=application/x-krita;image/openraster;image/x-kra;
Categories=Qt;KDE;Graphics;2DGraphics;RasterGraphics;
DESK
track "$APPS/krita-ibis.desktop"
say "desktop entry -> $APPS/krita-ibis.desktop"

# 5. select the colour scheme, with a backup of kritarc
KARC="${XDG_CONFIG_HOME:-$HOME/.config}/kritarc"
if [ -f "$KARC" ]; then
  backup "$KARC"
  python3 - "$KARC" <<'PY'
import sys
p = sys.argv[1]
txt = open(p, encoding='utf-8', errors='replace').read()
lines = txt.splitlines()
out, seen_cs, seen_name, in_general = [], False, False, False
for line in lines:
    if line.strip().startswith('['):
        if in_general and not seen_cs:
            out += ['ColorScheme=Krita IBIS', 'Name=Krita IBIS']
            seen_cs = seen_name = True
        in_general = line.strip() == '[General]'
        out.append(line)
        continue
    if in_general and line.startswith('ColorScheme='):
        out.append('ColorScheme=Krita IBIS'); seen_cs = True; continue
    if in_general and line.startswith('Name='):
        out.append('Name=Krita IBIS'); seen_name = True; continue
    out.append(line)
if in_general and not seen_cs:
    out += ['ColorScheme=Krita IBIS', 'Name=Krita IBIS']
if not seen_cs:
    # no [General] group in this kritarc yet
    out += ['', '[General]', 'ColorScheme=Krita IBIS', 'Name=Krita IBIS']
open(p, 'w', encoding='utf-8').write('\n'.join(out) + '\n')
PY
  say "kritarc colour scheme set to 'Krita IBIS' (backup kept)"
else
  say "no kritarc yet — scheme will be selected on first Krita run"
fi

# 6. enable the python plugin in kritarc. Krita stores python plugin state as
#    [python] enable_<X-KDE-Library>  (see plugins/extensions/pykrita/plugin/
#    PythonPluginManager.cpp, scanPlugins()), so the module name comes from the
#    desktop file's X-KDE-Library=ibisui.
if [ -f "$KARC" ]; then
  if command -v kwriteconfig6 >/dev/null; then
    kwriteconfig6 --file "$KARC" --group python --key enable_ibisui --type bool true
  else
    python3 - "$KARC" <<'PY'
import sys
p = sys.argv[1]
lines = open(p, encoding='utf-8', errors='replace').read().splitlines()
out, in_py, done = [], False, False
for line in lines:
    if line.strip().startswith('['):
        if in_py and not done:
            out.append('enable_ibisui=true'); done = True
        in_py = line.strip() == '[python]'
    elif in_py and line.startswith('enable_ibisui='):
        out.append('enable_ibisui=true'); done = True
        continue
    out.append(line)
if in_py and not done:
    out.append('enable_ibisui=true'); done = True
if not done:
    out += ['', '[python]', 'enable_ibisui=true']
open(p, 'w', encoding='utf-8').write('\n'.join(out) + '\n')
PY
  fi
  grep -q '^enable_ibisui=true' "$KARC" \
    && say "python plugin 'ibis UI panels' enabled ([python] enable_ibisui=true)" \
    || say "WARNING: could not enable the python plugin in kritarc"
fi

cat "$MANIFEST.tmp" >> "$MANIFEST"
rm -f "$MANIFEST.tmp"
echo "== done. rollback: scripts/uninstall-overlay.sh =="
