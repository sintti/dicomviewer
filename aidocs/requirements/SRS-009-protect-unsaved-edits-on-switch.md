# SRS-009 — Protect unsaved edits when switching files

| Field | Value |
|---|---|
| **ID** | SRS-009 |
| **Category** | Folder navigation, Data safety |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/file_io.py`, `dicomviewer/app/folder_nav.py` |
| **Status** | Implemented with known deviation |

## Requirement

The system shall, when the user requests a different file while the current
dataset has unsaved modifications, prompt the user to save, discard or cancel,
and shall carry out the requested file switch only when the user has chosen to
save or discard.

## Rationale

Tag and sector edits exist only in memory until saved. Replacing the dataset
without asking destroys work the user cannot recover.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-009-1 | With no unsaved modifications, switching files proceeds immediately with no prompt. |
| AC-009-2 | With unsaved modifications, a question dialog titled "Unsaved Changes" offers Save, Discard and Cancel, with Save as the default. |
| AC-009-3 | Choosing Cancel abandons the switch; the current file, its edits and the modification indicator remain. |
| AC-009-4 | Choosing Discard proceeds with the switch and the edits are lost. |
| AC-009-5 | Choosing Save writes the file and then proceeds with the switch. |
| AC-009-6 | Choosing Save when the write fails or is cancelled abandons the switch, leaving the edited dataset loaded. |

## Known deviation

The guard is invoked only from the folder-navigation controls (`_navigate`). The
file dialog, the Recent Files menu, drag and drop, the operating-system open
event, and application quit all replace or discard the dataset without invoking
it, so AC-009-2 through AC-009-6 do not hold on those paths. See code review
finding D1. This requirement states the intended behaviour for all file-switch
and shutdown paths and is expected to fail verification on the five paths named
until that finding is fixed.

## Traceability

- Implemented by `_confirm_discard_if_modified`, called from `_navigate`.
- Related: SRS-022 (modification indicator), SRS-034 (save), SRS-035 (save as).
