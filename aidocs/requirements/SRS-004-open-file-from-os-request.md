# SRS-004 — Open a file from an operating system open request

| Field | Value |
|---|---|
| **ID** | SRS-004 |
| **Category** | File access |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/application.py`, `setup.py:19-54` |
| **Status** | Implemented |

## Requirement

The system shall load a file requested by the operating system through an
application-level file-open event, so that opening a DICOM file from the
platform's file manager loads it into the running application.

## Rationale

The macOS application bundle registers itself as a handler for the `.dcm`,
`.DCM`, `.dicom` and `.DICOM` extensions and for the
`org.dcmtk.dicom-composite-object` uniform type. macOS delivers such requests as
an application event rather than a command-line argument, including when the
application is already running.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-004-1 | Double-clicking an associated file in the macOS Finder while the application is not running launches it and loads that file. |
| AC-004-2 | Double-clicking an associated file while the application is already running loads that file into the existing window. |
| AC-004-3 | A file-open event received before the main window exists is discarded without raising an error. |
| AC-004-4 | The built macOS bundle declares `CFBundleDocumentTypes` for the four extensions and the `application/dicom` MIME type. |

## Traceability

- Implemented by `DicomApplication.event`, `DicomApplication.set_window`.
- Bundle declaration in `setup.py` (`PLIST`).
- Windows file association is not registered automatically; the README documents a manual registry procedure.
