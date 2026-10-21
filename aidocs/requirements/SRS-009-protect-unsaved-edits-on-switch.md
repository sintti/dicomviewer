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
| AC-009-7 | Choosing Discard drops the edits from memory at once and clears the modification indicator, whatever the path: once discarded, no later prompt asks about them again and no Save can write them. Closing the window with Discard leaves it with no file open, so a window hidden on macOS and opened again from the Dock has nothing to save; File → Quit with Discard asks once. |
| AC-009-8 | The new file is read before the prompt is shown. A file that cannot be read is reported and the switch abandoned without asking, leaving the current file, its edits and the modification indicator in place. |

## Known deviation

None. The guard was at first invoked only from folder navigation (code review
finding D1); every switch and shutdown path now runs it from `load_file()`,
`closeEvent()` and `_quit()`. Discard then left the edits in memory and still
marked unsaved (audit P1 item 6), which AC-009-7 now rules out.

## Traceability

- Implemented by `_confirm_discard_if_modified` and `_close_file`, called from `load_file`, `closeEvent`, `_quit` and `set_editing_enabled`.
- AC-009-7 and AC-009-8 are verified by TC-SHELL-21, TC-SHELL-22, TC-FOLDER-17 and TC-GATE-24.
- Related: SRS-022 (modification indicator), SRS-034 (save), SRS-035 (save as).
