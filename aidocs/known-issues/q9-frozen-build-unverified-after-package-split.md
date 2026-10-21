# Q9 — the frozen builds are unverified since the package split

**Severity:** Minor (build risk, not an observed defect)
**Category:** Code quality / Build
**Status:** Fixed — both builds produced and launched in CI; see *Resolution*

## Symptom

Reviewing this gap found one real defect, now fixed: on **macOS py2app builds
only**, the window icon would not load, because `_resource_path` resolved
`icon.svg` against the wrong directory (see *Cause*). PyInstaller builds and
source runs were unaffected. It is covered by `TC-RES-03` in
`tests/test_platform.py`, which fails against the previous implementation.

What remains open is the verification gap itself: no PyInstaller or py2app
build has been produced since the application was split out of the single-file
`main.py` into the `dicomviewer` package, so the packaging changes that split
required are still unproven end to end.

The automated suite runs from source. It now covers each `_resource_path`
branch directly, but nothing in it builds or launches a bundle.

## Cause

Three changes were needed to keep the packaged app working when the code moved
one directory down, and each is invisible to a source run:

| Change | File | Why it matters when frozen |
|---|---|---|
| `"packages": ["dicomviewer", …]` | `setup.py` | py2app bundles the app package by name; without it the launcher imports a package that is not in the bundle. |
| `pathex=["."]` | `dicomviewer.spec` | PyInstaller resolves `dicomviewer` relative to the analysed script; the repo root must be on the analysis path. |
| resource base resolved per layout | `dicomviewer/platform.py` | See below — this is where the defect was. |

`_resource_path` originally derived its base from `main.py`'s own directory.
That happened to be correct for py2app, which puts both the main script and
`data_files` in `Contents/Resources`. Once the code moved into a package, the
equivalent walk up from `dicomviewer/platform.py` lands in
`Contents/Resources/lib/python3.X/` — two directories short of the resources,
because py2app extracts the package under `lib/`, not beside the script.

`sys._MEIPASS` did not mask this: that is a PyInstaller-only attribute, so
py2app builds always took the second branch, which is precisely the one the
split changed. The fix resolves an ordered list of candidate bases —
`sys._MEIPASS` (PyInstaller), then `RESOURCEPATH` (py2app's own export for
this purpose), then the repo root (dev) — and takes the first that exists.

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

`tests/test_platform.py` (TC-RES-01 … TC-RES-05) drives each layout branch by
simulating it in a `tmp_path`, so the defect above cannot return unnoticed.

The *build* itself still has no automated test. Like Q8, this is a build-time
concern and the test
environment has neither build output nor a display — the packaged-build smoke
test `TC-E2E-09` carries an unconditional `pytest.mark.skip` for exactly
that reason (`tests/test_e2e.py`).

This entry can be closed once both builds have been produced and launched
once against the package layout. The macOS build is the one that matters most:
it is the layout the defect above affected, and the only one no contributor on
Windows can exercise.

## CI coverage

`.github/workflows/build-installers.yml` produces both builds on every run and
runs `TC-E2E-09` against each. The test is no longer an
unconditional skip: it runs whenever `DICOMVIEWER_PACKAGED_APP` names a built
executable, and checks exactly the list above — the window starts, `icon.svg`
resolves (`ICON=present` in the self-test report), a DICOM image opens and
renders, and an encapsulated PDF renders — with no warning in the log. The
macOS build is the py2app layout this entry is about.

The self-test report can now also be written to the file named by
`DICOMVIEWER_SELFTEST_OUT`, because a windowed PyInstaller build has no stdout
to print it to.

## Resolution

Closed on the condition this entry set. The first run of `build-installers.yml`
on `main` ([run #6](https://github.com/sintti/dicomviewer/actions/runs/35819885441),
merge commit `1e5158a`) built all three frozen layouts from the `dicomviewer`
package and launched each one through `TC-E2E-09` — not skipped, since the step
sets `DICOMVIEWER_PACKAGED_APP`, and a missing executable is an assertion
failure rather than a skip:

| Job | Build | `TC-E2E-09` |
|---|---|---|
| macOS installer (arm64), `macos-15` | py2app | 1 passed |
| macOS installer (x86_64), `macos-15-intel` | py2app | passed |
| Windows installer (x64), `windows-latest` | PyInstaller folder build | passed, and again after a silent install |

The macOS arm64 bundle is the layout the `_resource_path` defect affected, and
its run reported `ICON=present` for a cold start and for each of the three
files, with no warning in the log. The disk image was then mounted and its
executable answered `--version` with `DICOM Viewer 1.0.0`.

This is no longer a one-off check: every run of the workflow repeats it, so a
packaging regression fails the run instead of waiting for someone to build by
hand. Since 2026-10-21 the workflow runs only when started from the Actions tab
(it used up the private repository's Actions minutes on every push); run it
before a release, and after changes to packaging, file dialogs or platform
code, to keep this guard in force. Q8's closing note — that the next build should show
no `Hidden import ... not found` line — is answered by the same runs.
