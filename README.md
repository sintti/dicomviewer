# DICOM Viewer

A desktop DICOM viewer with a tag browser, image viewer, and sector analysis for OCT reports.
Built with Python, PySide6 (Qt for Python), pydicom, and pypdfium2 (PDFium).

---

## Features

- **Read-only by default** — the viewer cannot change a file unless editing is
  switched on for the session; see [Viewing and editing](#viewing-and-editing)
- **Tag browser** — the full DICOM tag tree in a panel beside the image, grouped as Patient, Study, Series, Equipment, Acquisition, Image and Other, each tag showing its name, number and value, and folding to a thin rail or hiding from the title bar; a filter in the panel that matches name, number or value and stays put as you step through a folder, and double-click editing
  in an editing session
- **Search** — Cmd/Ctrl+F searches tag numbers, keywords and values, reaching past the
  display truncation and into private binary blocks; Enter or Cmd/Ctrl+G steps the matches
- **Image viewer** — pixel data rendering with multi-frame navigation and window/level controls
- **PDF support** — encapsulated-PDF DICOM (encapsulated PDF SOP class)
- **Export** — File → Export writes the encapsulated PDF out byte for byte, and
  the frame on screen, or every frame, as PNG exactly as displayed (current
  window/level, full resolution, no patient data in the file); see
  [Exporting](#exporting)
- **Sector Analysis** — automatic detection and visualisation of:
  - **RNFL-12** — 12-sector retinal nerve fibre layer wheel (Topcon TSNIT/RNFL)
  - **Macula-6** — 6-sector macular GCL wheel (Topcon Macula6 GCL+)
  - In an editing session, click any sector to edit its value; changes are saved back
    to the DICOM tag
- **Save** — in an editing session, Cmd/Ctrl+S writes edits back to the original file
- **Themes** — Dark 2026 and Quiet Light, switched from View → Theme or the
  toolbar's sun and moon button and remembered; the image stays on black in both
- **File strip** — the folder's files as a row of square previews above the viewer,
  the open file ringed; click or press Space on one to open it, or step with the
  Left and Right arrow keys. A counter shows `n / N`. Pictures are made in the
  background for the squares in view, nearest the open file first, and kept, so
  folders of thousands scroll freely
- **App shell** — a 36px title bar holding the menus and controls, a 48px activity
  rail and a 24px status bar that stay put while files open; the status bar also
  shows the modality
- **Diagnostics** — a rotating per-user log, a *Recent Problems* view, and a one-click
  report combining the build environment, the open file's technical identity and this
  session's problems; no element values, and no file paths, ever reach it

---

## Requirements

| Requirement | Version |
|---|---|
| Python | 3.10 or later |
| PySide6-Essentials | ≥ 6.5 |
| pydicom | ≥ 2.4 |
| numpy | ≥ 1.24 |
| pypdfium2 | ≥ 4.30 |
| cryptography | ≥ 42.0 |
| keyring | ≥ 25.0 |

Every dependency is permissively licensed or, for Qt, under the GNU LGPL v3,
so the application itself can be released under a permissive licence (see
[Licence](#licence)). The installers carry `THIRD_PARTY_NOTICES.txt` with each
library's licence, written at build time by `packaging/third_party_notices.py`.

### Locked versions for release builds

`requirements.txt` states the ranges the code works with; release builds
install the exact versions in `requirements-lock.txt`, with their hashes, so
two builds of one commit bundle the same libraries. It is resolved for Python
3.12, which the installers are built with; use 3.12 for local release builds
too. The installer workflow and
`build_mac.sh` / `build_windows.bat` install the lock first. To upgrade
deliberately, regenerate it and commit the result:

```bash
pip install uv
uv pip compile requirements.txt --universal --generate-hashes \
    --python-version 3.12 --no-header -o requirements-lock.txt
```

PyInstaller and py2app are pinned exactly in `requirements-windows.txt` and
`requirements-mac.txt`, since what they build ships too.

---

## Run from source

```bash
# 1. Clone / enter the project directory
cd dicomviewer

# 2. Install runtime dependencies
pip install -r requirements.txt

# (to run the tests too:  pip install -r requirements-dev.txt  &&  python -m pytest)

# 3. Launch
python main.py

# 4. Optionally open a file directly
python main.py /path/to/file.dcm

# Print the version and exit (no window)
python main.py --version
```

The same version, with the Python, Qt, pydicom, numpy, pypdfium2 and PDFium versions the
build is actually running against, is in **Help → About DICOM Viewer** (the
application menu on macOS), which offers a *Copy Diagnostics* button for
pasting into a bug report. Release identity is declared once, in
`dicomviewer/version.py`.

---

## Viewing and editing

**The viewer is read-only unless you say otherwise.** Opening, browsing,
searching, rendering and the sector wheels all work as usual; what a read-only
session cannot do is change a file. The *Save* and *Save As* commands are not
built at all, a double-click on a tag row is not an edit gesture, and a click on
a sector wheel does nothing. There is nothing greyed-out, so the status bar says
which mode is in force — **Read-only** or **Editing enabled** — at its right-hand
end, and the mode is in the start-up log and in *Copy Diagnostics* too.

To edit, choose **File → Enable Editing**. It takes effect at once: *Save* and
*Save As* appear, a double-click on a tag row opens the edit dialog, and a click
on a sector wheel edits that sector. Choose it again to go back to read-only; if
there are unsaved edits it asks first whether to save them, discard them (the
file is read again, so the window shows what is on disk) or stay in editing. The
choice is remembered, and the next launch starts in the same mode.

For scripted or command-line use, a variable sets the mode for one launch,
whatever was remembered:

```bash
# macOS / Linux
DICOMVIEWER_EDITING=1 python main.py /path/to/file.dcm

# Windows (cmd)
set DICOMVIEWER_EDITING=1
python main.py C:\path\to\file.dcm
```

| Variable | Effect |
|---|---|
| `DICOMVIEWER_EDITING` | `1` / `true` / `yes` / `on` starts the session with editing enabled; `0` / `false` / `no` / `off` starts it read-only. Unset or empty, the remembered *Enable Editing* choice decides (read-only if there is none); anything else logs a warning and starts read-only. |

The variable is read once, at start-up; after that only the menu changes the
mode, and the menu, gestures and status bar always change together with it.

Why a setting rather than a separate build: editing began as a verification aid
for one work project, and the risk it has to answer for is an accidental
double-click on a clinical file, not a determined one. Anyone who wants to edit a
DICOM file can do it in three lines of pydicom — this is a guard rail, not a lock.

---

## Exporting

Three commands in the **File** menu, available in read-only and editing
sessions alike — an export writes a new file and never touches the open one:

| Command | Enabled when | Writes |
|---|---|---|
| **Export Document as PDF…** | the file is an encapsulated PDF | the embedded PDF exactly as it was put in, without DICOM's padding byte. Works even when the viewer cannot render the document, so you can try another reader. |
| **Export Frame as PNG…** | the Image tab shows a frame or page | the frame on screen, at full resolution, with the current window/level |
| **Export All Frames as PNG…** | there is more than one | every frame into a folder you choose, as `<name>_frame001.png`, `<name>_frame002.png`, … |

The PNG is a picture of what the viewer shows, not the stored pixel values: a
16-bit CT frame exports through the window you have set. It carries pixels
only — no text chunks, nothing from the DICOM header. The suggested name is the
DICOM file's own; if that name identifies the patient, so will the export's.

An export is never written over the open DICOM file, and a failed write leaves
any existing file at the target as it was.

---

## Logs and bug reports

**Help → Recent Problems** lists everything that went wrong in this session —
files that would not open, elements that would not decode, images that would not
render — and its *Copy Diagnostics* button puts the whole report on the
clipboard: the build environment, the open file's SOP class, transfer syntax,
device, geometry and element count, and the problems themselves. That block is
what a bug report needs.

The same entries are written to a rotating log file:

| Platform | Location |
|---|---|
| macOS | `~/Library/Logs/DICOM Viewer/dicomviewer.log` |
| Windows | `%LOCALAPPDATA%\DICOM Viewer\Logs\dicomviewer.log` |
| Linux | `~/.local/state/dicomviewer/logs/dicomviewer.log` |

**The log is meant to be safe to send.** It records tag numbers, VRs, SOP
classes and transfer syntaxes — never element values — and every filesystem path
is replaced by a stable digest such as `<path:3f0a91c7>`, so two entries about
one file are still recognisable as such without the file's name going anywhere.

| Variable | Effect |
|---|---|
| `DICOMVIEWER_LOG_LEVEL` | `debug`, `info` (default), `warning`, `error`, `critical`, or a number. An unrecognised value logs a warning and keeps the default. |
| `DICOMVIEWER_LOG_PATHS` | `1` / `true` / `yes` writes paths in full instead of digests, for debugging on your own machine. |
| `DICOMVIEWER_LOG_DIR` | Write the log somewhere else. |

---

## macOS — build a standalone .app

**Tool:** [py2app](https://py2app.readthedocs.io)

### Quick build commands

```bash
# Install macOS build dependencies (py2app + runtime)
pip install -r requirements-mac.txt

# --- Development alias build (fast, points back to main.py) ---
python setup.py py2app -A

# --- Full standalone build (self-contained, for distribution) ---
python setup.py py2app

# Copy to /Applications (either build)
rsync -a --delete "dist/DICOM Viewer.app" /Applications/
```

### Using the build script

```bash
chmod +x build_mac.sh

./build_mac.sh              # full standalone build
./build_mac.sh --dev        # alias build (development)
./build_mac.sh --install    # full build + copy to /Applications
./build_mac.sh --installer  # full build, signed, in a notarized disk image
```

**Output:** `dist/DICOM Viewer.app`, and with `--installer`
`dist/installer/DICOMViewer-<version>-macos-<arch>.dmg`

The script builds in a virtualenv of its own, `.venv-build/`, holding only the
requirements. Don't build a release from your everyday Python: py2app bundles
everything its interpreter can import, so stray packages end up in the app, and
any native libraries they carry fail notarization.

### Signing and notarizing on your Mac

`--installer` needs a paid Apple Developer account and three things set up
once per Mac:

1. **A *Developer ID Application* certificate in your login keychain.** Create
   it in Xcode → Settings → Accounts → Manage Certificates → **+**, then check:
   ```bash
   security find-identity -v -p codesigning | grep "Developer ID Application"
   ```
2. **Notarization credentials in the keychain.** Make an app-specific password
   at [account.apple.com](https://account.apple.com) → Sign-In and Security →
   App-Specific Passwords, then store it under a profile name. The command
   prompts for the password and checks it with Apple:
   ```bash
   xcrun notarytool store-credentials dicomviewer-notary \
     --apple-id you@example.com --team-id ABCDE12345
   ```
3. **`packaging/macos/signing.env`**, which is gitignored, naming both:
   ```bash
   MACOS_SIGNING_IDENTITY="Developer ID Application: Your Name (ABCDE12345)"
   APPLE_NOTARY_PROFILE=dicomviewer-notary
   ```
   If `find-identity` lists more than one certificate with that name, give the
   identity's SHA-1 hash from the same listing instead.

The file holds no secrets: the private key and the password stay in the
keychain. The first signing may show a *codesign wants to use the key* prompt;
choose **Always Allow**, or it asks again for every one of the ~500 binaries.
Notarization usually takes a few minutes. If Apple rejects the image, the
script prints Apple's log, which lists each offending file.

### Alias vs full build

| | Alias (`-A`) | Full |
|---|---|---|
| Speed | Fast (seconds) | Slow (minutes) |
| Self-contained | No — needs Python env | Yes |
| Reflects code changes | Immediately | Rebuild required |
| Use for | Development | Distribution |

### Optional: set a custom icon

1. Create a `DicomViewer.icns` file (512×512 recommended).
2. In `setup.py`, uncomment:
   ```python
   # "iconfile": "DicomViewer.icns",
   ```
3. Rebuild.

---

## Windows — build a standalone executable

**Tool:** [PyInstaller](https://pyinstaller.org)

### Prerequisites

- Python 3.10+ — download from [python.org](https://www.python.org/downloads/)
  ✓ Tick **"Add Python to PATH"** during installation
- (Optional) [UPX](https://upx.github.io/) on `PATH` to compress the output

### Quick build commands

```batch
:: Install Windows build dependencies (PyInstaller + runtime)
pip install -r requirements-windows.txt

:: Folder distribution  (recommended — fast startup, easy to zip & share)
python -m PyInstaller dicomviewer.spec --distpath dist\windows --noconfirm

:: Single-file .exe  (slower startup — self-extracts to a temp folder)
python -m PyInstaller dicomviewer.spec --onefile --windowed --name "DICOM Viewer" --distpath dist\windows --noconfirm
```

### Using the build script

```batch
build_windows.bat            :: folder distribution  (default)
build_windows.bat --onefile  :: single .exe
```

**Output:**

| Mode | Location |
|---|---|
| Folder | `dist\windows\DICOM Viewer\DICOM Viewer.exe` |
| Single file | `dist\windows\DICOM Viewer.exe` |

### Optional: set a custom icon

1. Create a `DicomViewer.ico` file (256×256 recommended).
2. In `dicomviewer.spec`, uncomment:
   ```python
   # icon="DicomViewer.ico",
   ```
3. Rebuild.

### Associate `.dcm` files with the app on Windows

Windows file association is not set automatically. To register it:

1. Right-click any `.dcm` file → **Open with** → **Choose another app**
2. Browse to `dist\windows\DICOM Viewer\DICOM Viewer.exe`
3. Tick **"Always use this app"**

Or use the following registry snippet (save as `register.reg`, run as Administrator):

```reg
Windows Registry Editor Version 5.00

[HKEY_CLASSES_ROOT\.dcm]
@="DicomViewer.dcm"

[HKEY_CLASSES_ROOT\DicomViewer.dcm]
@="DICOM File"

[HKEY_CLASSES_ROOT\DicomViewer.dcm\shell\open\command]
@="\"C:\\Path\\To\\DICOM Viewer\\DICOM Viewer.exe\" \"%1\""
```

---

## Running the tests

The suite is run locally before every merge; GitHub Actions no longer runs it
on pushes or pull requests.

```bash
pip install -r requirements-dev.txt
python -m pytest
```

On a Linux machine without a display, run it headless with
`QT_QPA_PLATFORM=offscreen python -m pytest`. Changes that touch platform
behaviour (file dialogs, menus, packaging) should also be run on Windows and
macOS, or through the **Tests** workflow below.

---

## CI/CD — installers for Windows and macOS

Two GitHub Actions workflows build the installers. Both are **manual only**:
nothing runs on a push, a pull request or a tag. Start them from the
repository's Actions tab.

| Workflow | Runs on | Does |
|---|---|---|
| `.github/workflows/build-installers.yml` | manual | tests → installers → (on a `v*` tag only) draft release |
| `.github/workflows/tests.yml` | manual, or called by the above | the test suite on Ubuntu, Windows and macOS |

Every run builds and smoke-tests these four packages. A run on a branch keeps
them as downloadable workflow artifacts for one day; a run on a tag puts them
in the draft release:

| File | What it is |
|---|---|
| `DICOMViewer-<version>-windows-x64-setup.exe` | Inno Setup installer: per-user by default (no admin needed), all-users on request; Start menu entry, optional desktop icon, optional `.dcm` / `.dicom` association, clean uninstall |
| `DICOMViewer-<version>-windows-x64-portable.zip` | the same PyInstaller folder build, unzip-and-run |
| `DICOMViewer-<version>-macos-arm64.dmg` | py2app bundle for Apple silicon, drag to Applications |
| `DICOMViewer-<version>-macos-x86_64.dmg` | the same for Intel Macs |

Outside a release, `<version>` carries the commit too (`1.0.0-3f0a91c`).

Artifact storage for a private repository comes out of a small monthly
allowance, and once it is used up every upload fails until it resets. That is
why retention is this short.

**Each build is launched before it is shipped.** The packaged-build smoke test
`TC-E2E-09` (`tests/test_e2e.py`) runs the frozen executable headless through the
self-test seam: `--version`, a cold start, and opening a greyscale image, an
encapsulated PDF and a Topcon RNFL report. It fails if any run exits non-zero,
shows a dialog, cannot find the bundled icon, reports a source layout instead of
a bundle, or logs a single warning. On Windows it runs twice, against the build
folder and again against a silent install, which also checks the file
association and that the uninstaller removes everything. Run it yourself
against any build:

```bash
DICOMVIEWER_PACKAGED_APP="dist/DICOM Viewer.app/Contents/MacOS/DICOM Viewer" \
  python -m pytest tests/test_e2e.py -k TC_E2E_09
```

### Cutting a release

1. Set `__version__` in `dicomviewer/version.py` and merge to `main`.
2. Tag the merge commit and push the tag:
   ```bash
   git tag v1.2.0
   git push origin v1.2.0
   ```
3. Run **Build installers** from the Actions tab on that tag.
4. The workflow checks the tag against `__version__` (a mismatch fails the run
   before anything is built), builds and tests all four packages, and creates a
   **draft** GitHub Release holding them and `SHA256SUMS.txt`.
5. Download and check the installers, then run
   `packaging/release/publish_update.py v1.2.0 --channel-repo OWNER/REPO`. It
   checks the draft's installers against `SHA256SUMS.txt`, signs `update.json`
   with your signing key, verifies the signature against the keys built into
   the application, and creates the release on the update channel as a
   pre-release. Add `--publish` to mark it latest. Use `--dry-run` to build and
   check `update.json` without publishing anything.

   The signing key is made once with `publish_update.py --generate-key`. It
   stays on your Mac (`~/.config/dicomviewer/update-signing-key.pem`, or
   `$UPDATE_SIGNING_KEY`), with a backup in a password manager, and is never a
   CI secret. The printed public line goes into `dicomviewer/update/keys.py`.

### Code signing (optional)

Unsigned builds work, but Windows SmartScreen warns on first run and macOS
Gatekeeper blocks it until the user right-clicks → **Open**. Add these
repository secrets and tag builds are signed, and the macOS disk images
notarized and stapled, automatically:

| Secret | For |
|---|---|
| `WINDOWS_CERTIFICATE_PFX_BASE64` | Authenticode certificate (`.pfx`), base64-encoded |
| `WINDOWS_CERTIFICATE_PASSWORD` | its password |
| `MACOS_CERTIFICATE_P12_BASE64` | *Developer ID Application* certificate (`.p12`), base64-encoded |
| `MACOS_CERTIFICATE_PASSWORD` | its password |
| `MACOS_SIGNING_IDENTITY` | e.g. `Developer ID Application: Example Ltd (ABCDE12345)` |
| `APPLE_ID`, `APPLE_TEAM_ID`, `APPLE_APP_PASSWORD` | notarization (an app-specific password) |

The signing steps live in `packaging/windows/sign.ps1` and
`packaging/macos/sign_and_notarize.sh`; each is a no-op when its secrets are absent.
Only a tag build is given the secrets, so a branch build runs without them, and
the Apple ID credentials reach the notarization step alone.
The workflows pin every action to a commit rather than a tag.

The macOS entitlements (`packaging/macos/entitlements.plist`) still relax
library validation. That is probably unnecessary, since the signing script
re-signs every bundled library, and enabling it blocks library injection; the
file says how to check it on a signed build before removing it.

---

## Project structure

```
dicomviewer/
├── main.py                  # launcher; calls dicomviewer.app.main
├── dicomviewer/             # the application package
│   ├── compat.py            # pydicom 2/3 shim for the pixel helpers
│   ├── platform.py          # fonts, native key notation, bundled resources
│   ├── version.py           # the release version, and the build diagnostics
│   ├── diagnostics.py       # logging, redaction, recent problems, the report
│   ├── editing.py           # the read-only / editing session mode
│   ├── update/              # Qt-free: update channel keys and the signed manifest
│   ├── core/                # Qt-free: value formatting/parsing, path and export rules
│   ├── render/              # frame windowing, pixmaps, encapsulated PDFs
│   ├── ui/                  # tag tree, image panel, tag edit, About and Problems dialogs
│   ├── sectors/             # sector wheels, detection, payload, tags, panel
│   └── app/                 # main window, file IO, export, folder nav, recent, session
├── setup.py                 # py2app config (macOS)
├── dicomviewer.spec         # PyInstaller spec (Windows / macOS)
├── build_mac.sh             # macOS build helper
├── build_windows.bat        # Windows build helper
├── build_icons.py           # regenerate icon.icns / icon.ico from icon.svg
├── icon.svg                 # source icon
├── icon.icns / icon.ico     # generated app icons (macOS / Windows)
├── packaging/
│   ├── windows/             # Inno Setup installer script, Authenticode signing
│   ├── macos/               # disk image, signing + notarization, entitlements
│   └── release/             # publish_update.py: sign a release for the update channel
├── .github/workflows/       # manual CI: tests, installers, draft releases
├── requirements.txt         # runtime dependencies
├── requirements-dev.txt     # + pytest, pytest-qt
├── requirements-mac.txt     # + py2app
└── requirements-windows.txt # + pyinstaller
```

---

## Sector data format (Topcon)

The viewer auto-detects the following private tag path:

```
(3F93,101F)  [Private Sequence]
 ├── Item with (3F93,1020) = "TSNIT"  and (3F93,1021) = "RNFL"
 │    └── (3F93,1023)  JSON  {"Total":…, "12_S":…, "12_SN":…, … "12_ST":…}
 └── Item with (3F93,1020) = "Macula6" and (3F93,1021) = "GCL+"
      └── (3F93,1023)  JSON  {"Total":…, "S":…, "NS":…, "NI":…, "I":…, "TI":…, "TS":…}
```

In an editing session, click any sector on the wheel to edit its value.
The edited value is written back into the JSON string in that tag and marked as unsaved (`•` in the title bar).
Save with **File → Save** or **Cmd/Ctrl+S**. A read-only session shows the same
wheels and the same numbers, and offers no edit.

---

## Licence

Copyright 2026 Erkka Karjalainen.

DICOM Viewer is licensed under the [Apache License, Version 2.0](LICENSE). The
[NOTICE](NOTICE) file must travel with any redistribution, as the licence
requires; the installers bundle `LICENSE`, `NOTICE` and `THIRD_PARTY_NOTICES.txt`,
which opens with the same notice.

The libraries the installers bundle keep their own licences, listed in
`THIRD_PARTY_NOTICES.txt`. Qt (through PySide6) is used under the GNU LGPL v3
as separate, replaceable shared libraries.
