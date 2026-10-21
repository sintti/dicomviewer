#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# sign_and_notarize.sh  —  Developer ID signing and notarization, if configured
#
# Usage:
#   packaging/macos/sign_and_notarize.sh sign     "dist/DICOM Viewer.app"
#   packaging/macos/sign_and_notarize.sh notarize out/DICOMViewer.dmg
#
# Reads its credentials from the environment:
#   MACOS_SIGNING_IDENTITY         the Developer ID Application identity, by name
#                                  ("Developer ID Application: Name (TEAMID)")
#                                  or, where that name is ambiguous, SHA-1 hash
#   MACOS_CERTIFICATE_P12_BASE64   CI only: the certificate (.p12), base64-encoded,
#   MACOS_CERTIFICATE_PASSWORD     and its password, imported into a throwaway
#                                  keychain. Unset, the identity is looked up in
#                                  your own keychains.
#   APPLE_NOTARY_PROFILE           notarization credentials saved with
#                                  `xcrun notarytool store-credentials`, or
#   APPLE_ID, APPLE_TEAM_ID, APPLE_APP_PASSWORD
#                                  the same given directly (an app-specific password)
#
# With no identity configured each step prints a notice and exits 0, so an
# unsigned build still completes -- Gatekeeper will then block the first
# launch until the user right-clicks → Open.
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

STEP="${1:?usage: sign_and_notarize.sh sign|notarize <path>}"
TARGET="${2:?usage: sign_and_notarize.sh sign|notarize <path>}"
HERE="$(cd "$(dirname "$0")" && pwd)"

if [ -z "${MACOS_SIGNING_IDENTITY:-}" ]; then
  echo "::notice::No macOS signing identity configured; skipping '$STEP' of $TARGET"
  exit 0
fi

setup_keychain() {
  [ -n "${MACOS_CERTIFICATE_P12_BASE64:-}" ] || return 0
  KEYCHAIN="${RUNNER_TEMP:-$(mktemp -d)}/signing.keychain-db"
  KEYCHAIN_PASSWORD="$(uuidgen)"
  CERT="${RUNNER_TEMP:-$(mktemp -d)}/signing.p12"
  echo "$MACOS_CERTIFICATE_P12_BASE64" | base64 --decode > "$CERT"
  # The sign and notarize steps of one CI job share RUNNER_TEMP, and
  # create-keychain refuses a path that already exists.
  security delete-keychain "$KEYCHAIN" 2>/dev/null || true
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
    # codesign cannot seal a symlink to nothing, and py2app leaves one
    # (lib/python3.12/site.pyo; Python 3 writes .pyc, never .pyo).
    find "$TARGET" -type l ! -exec test -e {} \; -print -delete
    # Inside out: every nested Mach-O binary (Python extensions, Qt and
    # PyMuPDF libraries) first, then the frameworks, then the bundle itself.
    # --deep is avoided on purpose; Apple discourages it and it misses code
    # outside the standard bundle locations, which is where py2app puts most
    # of it. The Qt frameworks under Contents/Resources are covered binary by
    # binary: pip installs them without Versions/Current, and codesign does
    # not accept that layout as a bundle.
    while IFS= read -r -d '' f; do
      if file -b "$f" | grep -q "Mach-O"; then
        codesign_one "$f"
      fi
    done < <(find "$TARGET/Contents" -type f \( -perm -u+x -o -name "*.so" -o -name "*.dylib" \) -print0)
    # Python.framework, whose binary the search above misses (it is not
    # executable), sits where codesign checks nested code as a bundle.
    while IFS= read -r -d '' f; do
      codesign_one "$f"
    done < <(find "$TARGET/Contents/Frameworks" -maxdepth 1 -name "*.framework" -print0)
    codesign_one "$TARGET"
    codesign --verify --deep --strict --verbose=2 "$TARGET"
    ;;
  notarize)
    if [ -n "${APPLE_NOTARY_PROFILE:-}" ]; then
      CREDENTIALS=(--keychain-profile "$APPLE_NOTARY_PROFILE")
    else
      : "${APPLE_ID:?APPLE_ID (or APPLE_NOTARY_PROFILE) is required to notarize}"
      : "${APPLE_TEAM_ID:?APPLE_TEAM_ID is required to notarize}"
      : "${APPLE_APP_PASSWORD:?APPLE_APP_PASSWORD is required to notarize}"
      CREDENTIALS=(--apple-id "$APPLE_ID" --team-id "$APPLE_TEAM_ID" --password "$APPLE_APP_PASSWORD")
    fi
    setup_keychain
    codesign --force --timestamp --sign "$MACOS_SIGNING_IDENTITY" "$TARGET"
    RESULT="$(xcrun notarytool submit "$TARGET" --wait --output-format json "${CREDENTIALS[@]}")"
    SUBMISSION="$(plutil -extract id raw - <<<"$RESULT")"
    STATUS="$(plutil -extract status raw - <<<"$RESULT")"
    echo "Notarization $SUBMISSION: $STATUS"
    if [ "$STATUS" != "Accepted" ]; then
      # The log names each file Apple rejected, and why.
      xcrun notarytool log "$SUBMISSION" "${CREDENTIALS[@]}"
      exit 1
    fi
    xcrun stapler staple "$TARGET"
    xcrun stapler validate "$TARGET"
    ;;
  *)
    echo "ERROR: unknown step '$STEP' (expected sign or notarize)"
    exit 2
    ;;
esac
