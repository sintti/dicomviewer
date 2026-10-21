# SRS-035 — Save the dataset to a new location

| Field | Value |
|---|---|
| **ID** | SRS-035 |
| **Category** | Saving |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/file_io.py`, `dicomviewer/app/window.py` |
| **Status** | Implemented |

## Requirement

The system shall allow the user to write the in-memory dataset to a path of
their choosing through a native save dialog, and shall thereafter treat that
path as the current file.

## Rationale

Writing to a new path is the only way to preserve the original while keeping an
edited copy, which is the safe workflow when the source file is clinical data.

## Precondition

These criteria describe an **editing session**. Under
[SRS-043](SRS-043-viewing-and-editing-modes.md) the application is read-only
unless editing is enabled (*File → Enable Editing*, or
`DICOMVIEWER_EDITING`), and in a read-only session the
Save As command is not built, and the write routine refuses independently of
it.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-035-1 | **File -> Save As...**, bound to the platform save-as shortcut, opens a save dialog titled "Save DICOM File As". |
| AC-035-2 | The dialog offers a "DICOM Files" filter matching `*.dcm` and `*.dicom`, and an "All Files" filter. |
| AC-035-3 | The dialog is pre-filled with the currently loaded path when one exists. |
| AC-035-4 | The Save As command is disabled until a file has been loaded. |
| AC-035-5 | Confirming the dialog writes the dataset, including all edits, to the chosen path. |
| AC-035-6 | After a successful save the chosen path becomes the current file, and the window title, status bar and recent files list all reflect it. |
| AC-035-7 | After a successful save the modification indicator is cleared. |
| AC-035-8 | Cancelling the dialog writes nothing and leaves the current file and modification state unchanged. |
| AC-035-9 | A failed write displays a critical message titled "Save Failed" and the current file is not changed to the target path. |
| AC-035-10 | Invoking Save As when no dataset is loaded does nothing. |
| AC-035-11 | A new file is created with the permissions any other new file in that folder would get, not those of the temporary file it is written through. |
| AC-035-12 | The saved path is recorded in the resolved form an open records, so saving and reopening a file gives one recent-files entry. After any save the folder's sibling list is brought up to date, including a new file saved beside the original, and the diagnostics report describes the file at its new path. (Audit P3 item 24; TC-ROB-03.) |

## Traceability

- Implemented by `DicomViewerApp.save_file_as` and `DicomViewerApp._write_dataset`.
- Scope note: the write itself is performed by the same routine as SRS-034, so the instance-identity deviation recorded there applies to the written copy. The atomicity deviation does not put the source at risk here, because a new target path leaves the original file untouched; choosing an existing file as the target reintroduces it for that file.
