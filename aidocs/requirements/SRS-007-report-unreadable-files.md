# SRS-007 — Report unreadable files without terminating

| Field | Value |
|---|---|
| **ID** | SRS-007 |
| **Category** | File access, Robustness |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/file_io.py` |
| **Status** | Implemented |

## Requirement

The system shall report a file that cannot be located or cannot be parsed by
means of a modal message that names the cause, and shall continue running with
its previous state intact.

## Rationale

Files arrive from removable media, network shares and e-mail attachments, and
some proportion will be missing, truncated or not DICOM at all. None of these
should end the session or leave the viewer in an indeterminate state.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-007-1 | Requesting a path that is not an existing regular file displays a warning titled "File Not Found" containing the resolved absolute form of the requested path. |
| AC-007-2 | A file that raises during parsing displays a critical message titled "Error Reading File" containing the underlying exception text. |
| AC-007-3 | After either message is dismissed, the application remains running and the previously loaded file, if any, is still displayed. |
| AC-007-4 | A failed load does not add the path to the recent files list. |
| AC-007-5 | A failed load does not clear or alter the current dataset, tag tree, image panel or modification state. |
| AC-007-6 | A file that parses but that one panel cannot show (the tag tree, header strip, image panel or sector panel) is still opened: that panel shows an in-place message or its empty state, the error is logged, and the title, status bar, Save, recent files list and folder navigation all describe the new file. |

## Traceability

- Implemented by `DicomViewerApp.load_file` and `_fill_panel`.
- AC-007-6 (audit P1 item 12) is verified by TC-OPEN-29 and TC-OPEN-30.
- Paths are resolved to absolute form via `Path(path).resolve()` before the existence check.
