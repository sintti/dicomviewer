# SRS-001 — Open a DICOM file from a file dialog

| Field | Value |
|---|---|
| **ID** | SRS-001 |
| **Category** | File access |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/file_io.py`, `dicomviewer/app/window.py` |
| **Status** | Implemented |

## Requirement

The system shall allow the user to select a DICOM file from the local file system
through a native file-open dialog, invoked from either the **File -> Open...** menu
item or the **Open...** toolbar button, and shall load the selected file.

## Rationale

Selecting a file from disk is the primary way a user brings a study into the
viewer. A native dialog is used so the platform's own navigation, search and
network-volume handling apply.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-001-1 | Activating **File -> Open...** opens a modal file-selection dialog titled "Open DICOM File". |
| AC-001-2 | Activating the **Open...** toolbar button opens the same dialog. |
| AC-001-3 | The dialog offers a filter named "DICOM Files" matching `*.dcm`, `*.DCM`, `*.dicom` and `*.DICOM`, and a second filter named "All Files" matching everything. |
| AC-001-4 | Confirming the dialog with a file selected loads that file. |
| AC-001-5 | Cancelling the dialog leaves the currently displayed file, tag tree and image unchanged. |

## Traceability

- Implemented by `DicomViewerApp.open_file_dialog`, `DicomViewerApp.load_file`.
- Downstream: SRS-010 (tag tree), SRS-023 (image), SRS-033 (tab selection), SRS-005 (recent files), SRS-008 (folder scan).
