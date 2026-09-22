#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# make_dmg.sh  —  Wrap the built .app in a compressed, drag-to-install disk image
#
# Usage:  packaging/macos/make_dmg.sh "dist/DICOM Viewer.app" out/DICOMViewer.dmg
#
# The image holds the app and an /Applications symlink beside it, which is the
# layout macOS users expect: open the image, drag the app across.
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

APP="${1:?usage: make_dmg.sh <path/to/App.app> <output.dmg>}"
DMG="${2:?usage: make_dmg.sh <path/to/App.app> <output.dmg>}"
VOLNAME="DICOM Viewer"

[ -d "$APP" ] || { echo "ERROR: $APP is not a directory"; exit 1; }
mkdir -p "$(dirname "$DMG")"

STAGING="$(mktemp -d)"
trap 'rm -rf "$STAGING"' EXIT

# ditto rather than cp: it keeps the bundle's symlinks, extended attributes
# and any code signature intact.
ditto "$APP" "$STAGING/$(basename "$APP")"
ln -s /Applications "$STAGING/Applications"

rm -f "$DMG"
# hdiutil intermittently fails with "Resource busy" on CI runners while
# Spotlight or XProtect is still looking at the staging folder; retry.
for attempt in 1 2 3 4 5; do
  if hdiutil create -volname "$VOLNAME" -srcfolder "$STAGING" -ov \
       -format UDZO -imagekey zlib-level=9 "$DMG"; then
    break
  fi
  if [ "$attempt" -eq 5 ]; then
    echo "ERROR: hdiutil create failed after $attempt attempts"
    exit 1
  fi
  echo "hdiutil create failed (attempt $attempt); retrying in $((attempt * 5))s…"
  sleep $((attempt * 5))
done

hdiutil verify "$DMG"
echo "✓ $DMG"
