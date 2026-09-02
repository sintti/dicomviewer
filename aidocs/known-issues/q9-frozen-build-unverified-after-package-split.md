# Q9 — the frozen builds are unverified since the package split

**Severity:** Minor (build risk, not an observed defect)
**Category:** Code quality / Build
**Status:** Open

## Symptom

None observed. This entry records a *gap in verification*, not a reproduced
failure: no PyInstaller or py2app build has been run since the application was
split out of the single-file `main.py` into the `dicomviewer` package, so the
packaging changes that split required are unproven.

Everything else about the split is covered by the automated suite (356 passed,
2 skipped, 1 xfailed, unchanged across every step of the refactor), but the
suite runs from source. Nothing in it exercises a frozen build.

## Cause

Three changes were needed to keep the packaged app working when the code moved
one directory down, and each is invisible to a source run:

| Change | File | Why it matters when frozen |
|---|---|---|
| `"packages": ["dicomviewer", …]` | `setup.py` | py2app bundles the app package by name; without it the launcher imports a package that is not in the bundle. |
| `pathex=["."]` | `dicomviewer.spec` | PyInstaller resolves `dicomviewer` relative to the analysed script; the repo root must be on the analysis path. |
| dev branch resolves the parent directory | `dicomviewer/platform.py` | `_resource_path` finds `icon.svg` at the repo root, which is now the *parent* of the package. The frozen branch (`sys._MEIPASS`) is unchanged, so only the dev branch was edited — but the two branches are only ever exercised one at a time. |

The `_resource_path` split is the one worth attention: a mistake there is
silent. The window simply appears without its icon, and no test can see it,
because the frozen branch never runs under pytest.

## Fix

Run both builds and launch the result:

```bash
# Windows
build_windows.bat
dist\"DICOM Viewer"\"DICOM Viewer.exe"

# macOS
./build_mac.sh
open "dist/DICOM Viewer.app"
```

In the launched binary confirm: the window opens, its icon is present (that is
the `_resource_path` check), a DICOM file opens and renders, and an encapsulated
PDF renders (that exercises the bundled PyMuPDF through the moved
`dicomviewer/render/pdf.py`).

Fold the same run into whatever packaging CI eventually covers TC-E2E-09, which
is the existing manual-tier packaged-build smoke test.

## Verification

No automated test. Like Q8, this is a build-time concern and the test
environment has neither build output nor a display — the packaged-build smoke
test `TC-E2E-09` carries an unconditional `pytest.mark.skip` for exactly
that reason (`tests/test_e2e.py`).

This entry can be closed once both builds have been produced and launched
once against the package layout.
