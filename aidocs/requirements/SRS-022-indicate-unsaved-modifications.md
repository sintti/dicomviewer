# SRS-022 — Indicate unsaved modifications

| Field | Value |
|---|---|
| **ID** | SRS-022 |
| **Category** | Tag editing, Data safety |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/window.py`, `dicomviewer/app/file_io.py` |
| **Status** | Implemented |

## Requirement

The system shall track whether the in-memory dataset differs from the file on
disk and shall mark the window title with a leading bullet character whenever it
does.

## Rationale

Edits live only in memory until saved. The title bar marker is the sole
indication that unsaved work exists, and it is what the save-or-discard
protection of SRS-009 keys off.

## Precondition

These criteria describe an **editing session**. Under
[SRS-043](SRS-043-viewing-and-editing-modes.md) the application is read-only
unless editing is enabled (*File → Enable Editing*, or
`DICOMVIEWER_EDITING`), and in a read-only session
nothing can become modified, so the indication specified here never arises.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-022-1 | After a file is loaded the title reads `<filename> — DICOM Viewer`, separated by an em dash, with no bullet. |
| AC-022-2 | A confirmed tag edit changes the title to `• <filename> — DICOM Viewer`, prefixing a bullet character U+2022 and a space. |
| AC-022-3 | A saved sector value change sets the same marker. |
| AC-022-4 | A successful save clears the marker and restores the title of AC-022-1. |
| AC-022-5 | A save that fails leaves the marker in place, so the pending edits remain visibly unsaved. |
| AC-022-6 | Loading a different file resets the state to unmodified. |
| AC-022-7 | Before any file is loaded the title is `DICOM Viewer`. |

## Traceability

- Implemented by `DicomViewerApp._mark_modified`, `_write_dataset`, `load_file`, and the `_modified` attribute.
- The `SectorPanel.data_modified` signal is connected to `_mark_modified`.
- Related: SRS-009 (unsaved-change protection), SRS-032 (sector editing), SRS-034 (save).
