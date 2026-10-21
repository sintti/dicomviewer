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
| AC-005-5 | An entry whose file no longer exists stays in the menu until it is activated; activating it reports File Not Found per SRS-007 and removes it. Adding a file to the list does not check the other entries against the disk. |
| AC-005-6 | Each menu entry displays the file's base name and carries the full path as its tooltip. |
| AC-005-7 | Activating an entry loads that file. |
| AC-005-8 | When the list is empty the submenu shows a single disabled item reading "(No recent files)". |
| AC-005-9 | **File -> Clear Recent Files** empties the list and the submenu reverts to the state in AC-005-8. |
| AC-005-10 | The list is restored on the next application launch. |

## Traceability

- Implemented by `_get_recent`, `_add_to_recent`, `_forget_recent`, `_clear_recent`, `_update_recent_menu`.
- AC-005-5 was changed by audit P2 item 17. Entries used to be checked against the disk on every load and save, one stat each, and an entry on a disconnected network share could take seconds to fail. Verified by TC-OPEN-16 and TC-OPEN-38.
- Persisted through `QSettings("DicomViewer", "DicomViewer")` under the key `recent_files`.
- Privacy consideration: full paths are stored in plaintext platform settings. See code review finding S4.
