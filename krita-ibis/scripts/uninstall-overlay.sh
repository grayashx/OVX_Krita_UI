#!/usr/bin/env bash
# uninstall-overlay.sh — undo scripts/install-overlay.sh exactly.
# Removes only files recorded in the manifest, then restores every backup.
set -euo pipefail

MANIFEST="$HOME/.local/share/krita/.ibis-install-manifest"
[ -f "$MANIFEST" ] || { echo "nothing to roll back (no manifest)"; exit 0; }

echo "== ibis UI overlay rollback =="
# delete in reverse install order (files after backups)
grep -P '^FILE\t' "$MANIFEST" | cut -f2- | tac | while IFS= read -r f; do
  [ -n "${f:-}" ] || continue
  if [ -e "$f" ]; then rm -rf -- "$f"; echo "  removed ${f#"$HOME"/}"; fi
done

grep -P '^BACKUP\t' "$MANIFEST" | cut -f2- | tac | while IFS=$'\t' read -r orig bak; do
  [ -n "${orig:-}" ] || continue
  if [ -e "$bak" ]; then
    mkdir -p "$(dirname "$orig")"
    cp -a "$bak" "$orig"
    echo "  restored ${orig#"$HOME"/}"
  fi
done

mv "$MANIFEST" "$MANIFEST.restored-$(date +%Y%m%d-%H%M%S)"
echo "== done. /usr was never modified =="
