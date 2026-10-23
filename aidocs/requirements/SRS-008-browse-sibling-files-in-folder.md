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
| AC-008-1 | Files with a `.dcm` or `.dicom` extension, in any letter case, are included in the list; since SRS-068 so are images (`.png`, `.jpg`, `.jpeg`, `.bmp`, `.gif`, `.tif`, `.tiff`, `.webp`) and PDFs (`.pdf`). |
| AC-008-2 | Files with no extension at all are included, because many devices write DICOM without one. |
| AC-008-3 | Files whose name begins with `.` are excluded. |
| AC-008-4 | Directories are excluded; only regular files are listed. |
| AC-008-5 | The currently open file is always present in the list, even when its extension would otherwise exclude it. |
| AC-008-6 | The list is sorted by a number-aware natural ordering of base names, so `file2` precedes `file10`. |
| AC-008-7 | The file strip's right end (SRS-051; the toolbar before step 6) displays the 1-based position of the open file and the list length as `n / N`. |
| AC-008-8 | The previous control is enabled only when the open file is not the first in the list; the next control only when it is not the last. |
| AC-008-9 | Activating previous or next loads the adjacent file and updates the position indicator. |
| AC-008-10 | The shortcuts Alt+Left and Alt+Right invoke previous and next respectively. |
| AC-008-11 | If the containing folder cannot be listed, the list degrades to the open file alone and the navigation controls are disabled. |
| AC-008-12 | The folder is read with one directory listing that carries each entry's type, with no per-file check. The listing is reused while the folder's modified time is unchanged and it is under 10 seconds old, so stepping through a folder moves the position without reading it again; a file added to the folder appears on the next step after its modified time changes, or at most 10 seconds later. |
| AC-008-13 | Previous or next steps past a file that cannot be read: it is reported per SRS-007 and the next file in the same direction is opened. File names are sorted by their ASCII digit runs only, so a name containing a character such as `²` sorts as text instead of stopping the listing. (Audit P3 item 24; TC-ROB-01, TC-ROB-02.) |
| AC-008-14 | A folder of thousands of files is listed from the one directory read: no file in it is opened to be listed, and the listing of 2,000 files takes well under two seconds. (UI redesign step 3; TC-FOLDER-20.) |

## Traceability

- Implemented by `_scan_folder`, `is_browsable`, `natural_key`, `_update_nav_state`, `_navigate`.
- AC-008-12 (audit P2 item 17) is verified by TC-FOLDER-18 and TC-FOLDER-19.
- Constant: `DicomViewerApp.DICOM_EXTS = {".dcm", ".dicom"}`.
- Related: SRS-009 (unsaved-change protection on switching).
- Limitation: the list is rebuilt only when a file is loaded. Saving to a different folder per SRS-035 changes the current file without rescanning, leaving the position indicator and the previous/next targets pointing at the previous file's folder.
