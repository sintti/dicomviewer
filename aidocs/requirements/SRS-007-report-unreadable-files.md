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
| AC-007-6 | When a file is read but one of the views (tag tree, header strip, image panel, sector panel) raises while showing it, the switch still completes: the window title, status bar, Save state, recent files list and folder navigation all describe the new file. The failing view is emptied rather than left showing part of the file, the image panel says it cannot show the image, the status bar names each view that failed, and the failure is logged and appears under Help → Recent Problems. |

## Traceability

- Implemented by `DicomViewerApp.load_file`.
- AC-007-6 is met by filling the views before the window's own state is switched, each under its own guard, so nothing a view raises can stop the switch part-way.
- Paths are resolved to absolute form via `Path(path).resolve()` before the existence check.
