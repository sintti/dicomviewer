# SRS-008 — Browse sibling DICOM files in the containing folder

| Field | Value |
|---|---|
| **ID** | SRS-008 |
| **Category** | Folder navigation |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/window.py`, `dicomviewer/app/folder_nav.py`, `dicomviewer/core/paths.py` |
| **Status** | Implemented |

## Requirement

The system shall, on loading a file, build an ordered list of the DICOM files in
that file's containing folder and shall allow the user to step to the previous
or next file in that list using toolbar controls or keyboard shortcuts.

## Rationale

Exported studies arrive as a folder of numbered files. Stepping through them
without returning to the file dialog is the dominant navigation pattern when
reviewing a series.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-008-1 | Files with a `.dcm` or `.dicom` extension, in any letter case, are included in the list. |
| AC-008-2 | Files with no extension at all are included, because many devices write DICOM without one. |
| AC-008-3 | Files whose name begins with `.` are excluded. |
| AC-008-4 | Directories are excluded; only regular files are listed. |
| AC-008-5 | The currently open file is always present in the list, even when its extension would otherwise exclude it. |
| AC-008-6 | The list is sorted by a number-aware natural ordering of base names, so `file2` precedes `file10`. |
| AC-008-7 | The toolbar displays the 1-based position of the open file and the list length as `n / N`. |
| AC-008-8 | The previous control is enabled only when the open file is not the first in the list; the next control only when it is not the last. |
| AC-008-9 | Activating previous or next loads the adjacent file and updates the position indicator. |
| AC-008-10 | The shortcuts Alt+Left and Alt+Right invoke previous and next respectively. |
| AC-008-11 | If the containing folder cannot be listed, the list degrades to the open file alone and the navigation controls are disabled. |
| AC-008-12 | The folder is listed in one directory read, without a separate check per sibling, on the worker thread that reads the file (SRS-006). Previous and next reuse the list already made rather than listing the folder again; every other way of opening a file lists its folder afresh. |
| AC-008-13 | If previous or next reaches a file deleted since the folder was listed, File Not Found is reported, the folder is listed again and the open file stays open. |

## Traceability

- Implemented by `list_siblings`, `_scan_folder`, `_set_folder_files`, `_is_browsable`, `_natural_key`, `_update_nav_state`, `_navigate`.
- AC-008-12 and AC-008-13 (audit P2 item 17) are verified by TC-FOLDER-18 .. 21.
- Constant: `DicomViewerApp.DICOM_EXTS = {".dcm", ".dicom"}`.
- Related: SRS-009 (unsaved-change protection on switching).
- Limitation: the list is rebuilt only when a file is loaded. Saving to a different folder per SRS-035 changes the current file without rescanning, leaving the position indicator and the previous/next targets pointing at the previous file's folder.
