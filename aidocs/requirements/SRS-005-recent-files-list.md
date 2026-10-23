# SRS-005 — Maintain a list of recently opened files

| Field | Value |
|---|---|
| **ID** | SRS-005 |
| **Category** | File access |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/window.py`, `dicomviewer/app/recent.py` |
| **Status** | Implemented |

## Requirement

The system shall record the paths of files that have been opened or saved, shall
present them in a **File -> Open Recent** submenu ordered most-recent-first, and
shall persist that list across application sessions.

## Rationale

Users typically revisit the same small set of studies during a session and
across sessions; re-navigating the file system each time is avoidable work.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-005-1 | After a file is loaded successfully, its absolute path appears as the first entry of **Open Recent**. |
| AC-005-2 | After a file is saved, to its original path or a new one, that path appears as the first entry. |
| AC-005-3 | Re-opening a file already in the list moves it to the first position rather than duplicating it. |
| AC-005-4 | The list holds at most 10 entries; opening an eleventh removes the oldest. |
| AC-005-5 | Entries are not checked against the disk when a file is added to the list, so an entry on a disconnected share cannot delay an open or a save. An entry whose file no longer exists remains in the menu until it is activated; activating it reports File Not Found per SRS-007 and removes it from the list. |
| AC-005-6 | Each menu entry displays the file's base name and carries the full path as its tooltip. |
| AC-005-7 | Activating an entry loads that file. |
| AC-005-8 | When the list is empty the submenu shows a single disabled item reading "(No recent files)". |
| AC-005-9 | **File -> Clear Recent Files** empties the list and the submenu reverts to the state in AC-005-8. |
| AC-005-10 | The list is restored on the next application launch. |

## Traceability

- Implemented by `_get_recent`, `_add_to_recent`, `_forget_recent`, `_clear_recent`, `_update_recent_menu`.
- AC-005-5 as revised for audit P2 item 17 is verified by TC-OPEN-16 and TC-OPEN-16b.
- Persisted through `QSettings("DicomViewer", "DicomViewer")` under the key `recent_files`.
- Privacy consideration: full paths are stored in plaintext platform settings. See code review finding S4.
- Amended by [SRS-075](SRS-075-settings-dialog.md): the limit in AC-005-4 is the setting Recent files to keep, 0 to 20 and 10 by default. It caps what the menu lists; up to 20 paths are kept behind it, so raising the limit again lists them.
