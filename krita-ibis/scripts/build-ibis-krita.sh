#!/usr/bin/env bash
# build-ibis-krita.sh — build the Krita source tree and install it into an
# ISOLATED user prefix ($HOME/.local/krita-ibis). The system RPM is never
# touched, so rollback is `rm -rf ~/.local/krita-ibis ~/.local/bin/krita-ibis-build`.
#
#   bash scripts/build-ibis-krita.sh            # configure + build + install
#   bash scripts/build-ibis-krita.sh configure  # configure only
#   JOBS=4 bash scripts/build-ibis-krita.sh     # limit parallelism (low RAM)
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$HERE/src/krita"
BUILD="$HERE/build"
PREFIX="${KRITA_PREFIX:-$HOME/.local/krita-ibis}"
JOBS="${JOBS:-6}"
STEP="${1:-all}"

command -v cmake >/dev/null || { echo "cmake missing — install cmake/ninja/gcc first"; exit 1; }
command -v ninja >/dev/null || { echo "ninja missing"; exit 1; }
[ -d "$SRC" ] || { echo "source tree missing at $SRC (git clone it first)"; exit 1; }

if [ "$STEP" = "all" ] || [ "$STEP" = "configure" ]; then
  echo "== configure ($PREFIX) =="
  # Krita 6's CMakeLists still defaults to Qt5 and refuses Qt6 without
  # ALLOW_UNSTABLE. Immer/Zug/Lager are not packaged by Fedora, so they are
  # built into ~/.local/krita-ibis-deps first (see docs/05).
  cmake -S "$SRC" -B "$BUILD" -G Ninja \
    -DCMAKE_BUILD_TYPE="${BUILD_TYPE:-Release}" \
    -DCMAKE_INSTALL_PREFIX="$PREFIX" \
    -DCMAKE_PREFIX_PATH="${KRITA_DEPS:-$HOME/.local/krita-ibis-deps}" \
    -DBUILD_WITH_QT6=ON -DALLOW_UNSTABLE=QT6 \
    -DBUILD_TESTING=OFF \
    -DENABLE_KRITA_QT_DEPRECATED_WARNINGS=OFF
fi

if [ "$STEP" = "all" ] || [ "$STEP" = "build" ]; then
  echo "== build -j$JOBS =="
  ninja -C "$BUILD" -j"$JOBS"
fi

if [ "$STEP" = "all" ] || [ "$STEP" = "install" ]; then
  echo "== install to $PREFIX =="
  ninja -C "$BUILD" install

  cat > "$HOME/.local/bin/krita-ibis-build" <<EOF
#!/usr/bin/env bash
exec "$PREFIX/bin/krita" "\$@"
EOF
  chmod +x "$HOME/.local/bin/krita-ibis-build"
  cat > "$HOME/.local/share/applications/krita-ibis-build.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Krita (ibis build)
Exec=$HOME/.local/bin/krita-ibis-build %U
Icon=krita
Terminal=false
Categories=Graphics;2DGraphics;RasterGraphics;
EOF
  echo "== installed: run 'krita-ibis-build' =="
  echo "   rollback: rm -rf $PREFIX $HOME/.local/bin/krita-ibis-build \\"
  echo "             $HOME/.local/share/applications/krita-ibis-build.desktop"
fi
