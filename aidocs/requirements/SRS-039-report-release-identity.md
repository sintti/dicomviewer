# SRS-039 — Report the release identity

| Field | Value |
|---|---|
| **ID** | SRS-039 |
| **Category** | Application behaviour |
| **Verification method** | Test |
| **Source** | `dicomviewer/version.py`, `dicomviewer/ui/about_dialog.py`, `dicomviewer/app/window.py`, `dicomviewer/app/main.py`, `setup.py` |
| **Status** | Implemented |

## Requirement

The system shall carry a single declared version, shall report it to the user on
request together with the environment the build is running in, and shall derive
every other statement of that version — command line and packaging metadata —
from the same declaration.

## Rationale

A build that cannot name itself cannot be supported. A user reporting a wrong
image or a refused file has no way to say which build produced it, and the
reader of the report has no way to tell whether the fault is already fixed. The
environment matters as much as the version: nearly every rendering fault this
product has had traced back to a dependency's behaviour — pydicom's pixel
handlers, the PDF engine, the Qt version — so the version alone would send the reader
looking in the wrong place.

The declaration is deliberately a plain string literal in one module.
Restating it in the packaging scripts is what lets a bundle claim `1.0.0` while
the code it contains is something else, and that divergence is silent.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-039-1 | Exactly one module declares the version, as a dotted numeric string, and exposes it parsed into integer components for comparison. |
| AC-039-2 | The version is importable as `dicomviewer.__version__`, and a human-readable identity combining the application name and the version is available. |
| AC-039-3 | A diagnostics record names the application version, the packaging kind, the Python version, the operating system, and the versions of Qt, PySide6, pydicom, numpy, pypdfium2 and PDFium, and renders as one `Key: value` line per field. |
| AC-039-4 | A dependency that cannot be imported is reported as absent in its own field, and the remaining fields are still produced. |
| AC-039-5 | An **About** command, reachable from the menu bar and carrying the platform's About role, opens a dialog stating the application name, the version, and the diagnostics record. |
| AC-039-6 | The About dialog offers a command that places the diagnostics record on the system clipboard unchanged. |
| AC-039-7 | Invoking the application with `--version` or `-V` as its first argument prints the human-readable identity and exits without creating a window; any other first argument is treated as before. |
| AC-039-8 | The macOS bundle's `CFBundleVersion` and `CFBundleShortVersionString`, and the distribution's version metadata, equal the declared version rather than restating it. |

## Traceability

- Verified by `tests/test_version.py`, `TC-VER-01` … `TC-VER-12`, each citing
  the acceptance criterion it covers. These IDs are not in
  [`../TEST_CASES.md`](../TEST_CASES.md), which is closed at Round 3 against
  commit `e10dfd5` and appends no new IDs; the cases live with the tests.
- Declared by `dicomviewer.version.__version__`; presented by `version_string`,
  `build_environment` and `diagnostics_text` in the same module.
- `DicomViewerApp.APP_NAME` sources the product name from
  `dicomviewer.version.APP_NAME`, so the window title and the About dialog
  cannot disagree.
- `setup.py` reads the declaration out of `dicomviewer/version.py` as text
  rather than importing the package, because the packaging step runs before
  PySide6 and pydicom are necessarily importable.
- `dicomviewer.version.packaging_kind` distinguishes the two freezers
  (PyInstaller's `sys._MEIPASS`, py2app's `sys.frozen` / `RESOURCEPATH`) from a
  source checkout, so a report names the layout it came from.

## Notes

The `dicomviewer.spec` PyInstaller path states no version. Embedding one on
Windows needs a generated `VSVersionInfo` resource file, which is a packaging
change rather than an application one; the About dialog and `--version` report
correctly from a PyInstaller build regardless, because both read the constant at
run time. Recorded so its absence is not mistaken for an oversight.

This requirement is the prerequisite recorded against feature idea 5 (remote
updates) and supplies the version and dependency fields feature idea 12
(structured logging and a diagnostics view) needs for its "copy diagnostics"
action.
