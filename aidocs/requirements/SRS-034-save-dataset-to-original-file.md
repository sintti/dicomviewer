# SRS-034 — Save the dataset to its original file

| Field | Value |
|---|---|
| **ID** | SRS-034 |
| **Category** | Saving, Data safety |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/window.py`, `dicomviewer/app/file_io.py` |
| **Status** | Implemented with known deviation |

## Requirement

The system shall write the in-memory dataset, including all edits, back to the
file it was loaded from, shall clear the modification indicator on success, and
shall report a failure without losing the pending edits.

## Rationale

Persisting corrections is the endpoint of the editing workflow. The
modification indicator must track the write truthfully, since the unsaved-change
protection of SRS-009 depends on it.

## Precondition

These criteria describe an **editing session**. Under
[SRS-043](SRS-043-viewing-and-editing-modes.md) the application is read-only
unless editing is enabled (*File → Enable Editing*, or
`DICOMVIEWER_EDITING`), and in a read-only session the
Save command is not built, and the write routine refuses independently of it.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-034-1 | **File -> Save**, bound to the platform save shortcut, writes the dataset to the currently loaded path. |
| AC-034-2 | The Save command is disabled until a file has been loaded. |
| AC-034-3 | Edits made through the tag editor and through the sector wheels are both present in the written file. |
| AC-034-4 | A successful save clears the modification indicator from the window title. |
| AC-034-5 | A successful save updates the status bar with the newly written file's size and element count. |
| AC-034-6 | A successful save places the written path at the head of the recent files list. |
| AC-034-7 | A failed save displays a critical message titled "Save Failed" naming the error. |
| AC-034-8 | A failed save leaves the modification indicator set, so the pending edits remain visibly unsaved. |
| AC-034-9 | Invoking Save when no path is associated with the dataset falls through to the Save As behaviour of SRS-035. |
| AC-034-10 | Invoking Save when no dataset is loaded does nothing. |
| AC-034-11 | A target the user may not write, such as a read-only file, is left unchanged, and the failure is reported per AC-034-7 and AC-034-8. |
| AC-034-12 | A target reached through a symbolic link is written through the link, which remains a link, and an existing target keeps its permissions. |

## Known deviations

1. **The write is not atomic.** The target file is opened and truncated in place,
   so a write that fails partway leaves the original file destroyed with no
   backup, contrary to the intent of AC-034-8. See code review finding D2.
2. **Save is offered when nothing has changed.** The command is enabled on load
   rather than on modification, so an unmodified file can be rewritten for no
   reason. See code review finding Q7.
3. **The SOP Instance UID is not changed.** A modified dataset is written under
   the identifier of the original, so two datasets with different content share
   one instance identity. See code review finding M4.

## Traceability

- Implemented by `DicomViewerApp.save_file` and `DicomViewerApp._write_dataset`, via `Dataset.save_as`.
- Related: SRS-035 (save as), SRS-022 (modification indicator), SRS-009 (unsaved-change protection).
