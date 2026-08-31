#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# build_mac.sh  —  Build DICOM Viewer for macOS
#
# Usage:
#   ./build_mac.sh          # full standalone .app  (for distribution)
#   ./build_mac.sh --dev    # alias build            (fast, for development)
#   ./build_mac.sh --install # full build + copy to /Applications
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

DEV=false
INSTALL=false

for arg in "$@"; do
  case $arg in
    --dev)     DEV=true ;;
    --install) INSTALL=true ;;
  esac
done

echo "╔══════════════════════════════════════╗"
echo "║   DICOM Viewer — macOS Build         ║"
echo "╚══════════════════════════════════════╝"

# ── Pick a Python interpreter ────────────────────────────────────────────────
PYTHON=""
for candidate in python3.12 python3 python; do
  if command -v "$candidate" >/dev/null 2>&1; then
    PYTHON="$candidate"
    break
  fi
done
if [ -z "$PYTHON" ]; then
  echo "ERROR: no Python on PATH (tried python3.12, python3, python)."
  exit 1
fi
echo "▸ Using $PYTHON ($($PYTHON --version))"

# ── Dependencies ──────────────────────────────────────────────────────────────
echo ""
echo "▸ Installing / verifying dependencies…"
"$PYTHON" -m pip install -r requirements-mac.txt --quiet

# ── Clean ─────────────────────────────────────────────────────────────────────
echo "▸ Cleaning previous build artefacts…"
rm -rf build dist

# ── Build ─────────────────────────────────────────────────────────────────────
if $DEV; then
  echo "▸ Building alias app (development mode)…"
  "$PYTHON" setup.py py2app -A
  echo ""
  echo "✓ Alias build complete → dist/DICOM Viewer.app"
  echo "  (Points back to main.py — no rebuild needed for code changes.)"
else
  echo "▸ Building standalone app…"
  "$PYTHON" setup.py py2app
  echo ""
  echo "✓ Standalone build complete → dist/DICOM Viewer.app"
fi

# ── Install ───────────────────────────────────────────────────────────────────
if $INSTALL; then
  echo "▸ Installing to /Applications…"
  rsync -a --delete "dist/DICOM Viewer.app" /Applications/
  echo "✓ Installed to /Applications/DICOM Viewer.app"
fi
