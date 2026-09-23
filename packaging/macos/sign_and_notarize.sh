#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# sign_and_notarize.sh  —  Developer ID signing and notarization, if configured
#
# Usage:
#   packaging/macos/sign_and_notarize.sh sign     "dist/DICOM Viewer.app"
#   packaging/macos/sign_and_notarize.sh notarize out/DICOMViewer.dmg
#
# Reads its credentials from the environment, as the CI secrets provide them:
#   MACOS_CERTIFICATE_P12_BASE64   Developer ID Application certificate (.p12),
#                                  base64-encoded
#   MACOS_CERTIFICATE_PASSWORD     its password
#   MACOS_SIGNING_IDENTITY         e.g. "Developer ID Application: Name (TEAMID)"
#   APPLE_ID, APPLE_TEAM_ID, APPLE_APP_PASSWORD
#                                  notarization (an app-specific password)
#
# With no certificate configured each step prints a notice and exits 0, so an
# unsigned build still completes -- Gatekeeper will then block the first
# launch until the user right-clicks → Open.
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

STEP="${1:?usage: sign_and_notarize.sh sign|notarize <path>}"
TARGET="${2:?usage: sign_and_notarize.sh sign|notarize <path>}"
HERE="$(cd "$(dirname "$0")" && pwd)"

if [ -z "${MACOS_CERTIFICATE_P12_BASE64:-}" ]; then
  echo "::notice::No macOS signing certificate configured; skipping '$STEP' of $TARGET"
  exit 0
fi

setup_keychain() {
  KEYCHAIN="${RUNNER_TEMP:-$(mktemp -d)}/signing.keychain-db"
  KEYCHAIN_PASSWORD="$(uuidgen)"
  CERT="${RUNNER_TEMP:-$(mktemp -d)}/signing.p12"
  echo "$MACOS_CERTIFICATE_P12_BASE64" | base64 --decode > "$CERT"
  security create-keychain -p "$KEYCHAIN_PASSWORD" "$KEYCHAIN"
  security set-keychain-settings -lut 21600 "$KEYCHAIN"
  security unlock-keychain -p "$KEYCHAIN_PASSWORD" "$KEYCHAIN"
  security import "$CERT" -P "$MACOS_CERTIFICATE_PASSWORD" -A -t cert -f pkcs12 -k "$KEYCHAIN"
  security set-key-partition-list -S apple-tool:,apple: -s -k "$KEYCHAIN_PASSWORD" "$KEYCHAIN" >/dev/null
  security list-keychains -d user -s "$KEYCHAIN" $(security list-keychains -d user | tr -d '"')
  rm -f "$CERT"
}

codesign_one() {
  codesign --force --timestamp --options runtime \
    --entitlements "$HERE/entitlements.plist" \
    --sign "$MACOS_SIGNING_IDENTITY" "$1"
}

case "$STEP" in
  sign)
    setup_keychain
    # Inside out: every nested Mach-O binary (Python extensions, Qt and
    # PyMuPDF libraries) first, then the bundle itself. --deep is avoided
    # on purpose; Apple discourages it and it misses code outside the
    # standard bundle locations, which is where py2app puts most of it.
    while IFS= read -r -d '' f; do
      if file -b "$f" | grep -q "Mach-O"; then
        codesign_one "$f"
      fi
    done < <(find "$TARGET/Contents" -type f \( -perm -u+x -o -name "*.so" -o -name "*.dylib" \) -print0)
    codesign_one "$TARGET"
    codesign --verify --strict --verbose=2 "$TARGET"
    ;;
  notarize)
    : "${APPLE_ID:?APPLE_ID is required to notarize}"
    : "${APPLE_TEAM_ID:?APPLE_TEAM_ID is required to notarize}"
    : "${APPLE_APP_PASSWORD:?APPLE_APP_PASSWORD is required to notarize}"
    setup_keychain
    codesign --force --timestamp --sign "$MACOS_SIGNING_IDENTITY" "$TARGET"
    xcrun notarytool submit "$TARGET" --wait \
      --apple-id "$APPLE_ID" --team-id "$APPLE_TEAM_ID" --password "$APPLE_APP_PASSWORD"
    xcrun stapler staple "$TARGET"
    xcrun stapler validate "$TARGET"
    ;;
  *)
    echo "ERROR: unknown step '$STEP' (expected sign or notarize)"
    exit 2
    ;;
esac
