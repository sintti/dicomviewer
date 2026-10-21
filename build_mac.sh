#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# build_mac.sh  —  Build DICOM Viewer for macOS
#
# Usage:
#   ./build_mac.sh             # full standalone .app  (for distribution)
#   ./build_mac.sh --dev       # alias build            (fast, for development)
#   ./build_mac.sh --install   # full build + copy to /Applications
#   ./build_mac.sh --installer # full build, signed, in a notarized disk image
#
# --installer reads its credentials from packaging/macos/signing.env (see
# README → "Signing and notarizing on your Mac").
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

DEV=false
INSTALL=false
INSTALLER=false

for arg in "$@"; do
  case $arg in
    --dev)       DEV=true ;;
    --install)   INSTALL=true ;;
    --installer) INSTALLER=true ;;
  esac
done
if $DEV && $INSTALLER; then
  echo "ERROR: --installer needs a full build; it cannot be combined with --dev."
  exit 1
fi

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
# A virtualenv of the build's own: py2app bundles whatever its interpreter can
# import, so building from a general-purpose Python drags unrelated packages,
# and their unsigned native libraries, into the app. An installer build starts
# it afresh.
VENV=.venv-build
if $INSTALLER || [ ! -x "$VENV/bin/python" ]; then
  echo ""
  echo "▸ Creating the build environment ($VENV)…"
  "$PYTHON" -m venv --clear "$VENV"
fi
PYTHON="$VENV/bin/python"
echo ""
echo "▸ Installing / verifying dependencies…"
# The locked versions first, as the installer workflow does, so a local build
# bundles exactly what CI's would; then the build and test tools.
"$PYTHON" -m pip install --require-hashes --no-deps -r requirements-lock.txt --quiet
"$PYTHON" -m pip install -r requirements-mac.txt -r requirements-dev.txt --quiet

# ── Clean ─────────────────────────────────────────────────────────────────────
echo "▸ Cleaning previous build artefacts…"
rm -rf build dist

# ── Build ─────────────────────────────────────────────────────────────────────
APP="dist/DICOM Viewer.app"
if $DEV; then
  echo "▸ Building alias app (development mode)…"
  "$PYTHON" setup.py py2app -A
  echo ""
  echo "✓ Alias build complete → $APP"
  echo "  (Points back to main.py — no rebuild needed for code changes.)"
else
  echo "▸ Building standalone app…"
  "$PYTHON" setup.py py2app
  echo ""
  echo "✓ Standalone build complete → $APP"
fi

# ── Sign, package, notarize ───────────────────────────────────────────────────
if $INSTALLER; then
  if [ -f packaging/macos/signing.env ]; then
    set -a
    . packaging/macos/signing.env
    set +a
  fi
  : "${MACOS_SIGNING_IDENTITY:?not set; see README → Signing and notarizing on your Mac}"
  : "${APPLE_NOTARY_PROFILE:?not set; see README → Signing and notarizing on your Mac}"

  VERSION="$("$PYTHON" -c 'from dicomviewer.version import __version__; print(__version__)')"
  DMG="dist/installer/DICOMViewer-$VERSION-macos-$(uname -m).dmg"

  echo ""
  echo "▸ Signing the application…"
  packaging/macos/sign_and_notarize.sh sign "$APP"

  # After signing, so a hardened-runtime problem fails here, not on a user's
  # machine.
  echo ""
  echo "▸ Smoke-testing the signed build (TC-E2E-09)…"
  DICOMVIEWER_PACKAGED_APP="$PWD/$APP/Contents/MacOS/DICOM Viewer" \
    "$PYTHON" -m pytest tests/test_e2e.py -k TC_E2E_09 -rs -q

  echo ""
  echo "▸ Building the disk image…"
  packaging/macos/make_dmg.sh "$APP" "$DMG"

  echo ""
  echo "▸ Notarizing the disk image (usually a few minutes)…"
  packaging/macos/sign_and_notarize.sh notarize "$DMG"
  echo ""
  echo "✓ Signed and notarized installer → $DMG"
fi

# ── Install ───────────────────────────────────────────────────────────────────
if $INSTALL; then
  echo "▸ Installing to /Applications…"
  rsync -a --delete "$APP" /Applications/
  echo "✓ Installed to /Applications/DICOM Viewer.app"
fi
