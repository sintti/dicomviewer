# SRS-080 — Undo, redo and review a file's changes

| Field | Value |
|---|---|
| **ID** | SRS-080 |
| **Category** | Tag editing |
| **Verification method** | Test |
| **Source** | `dicomviewer/core/history.py`, `dicomviewer/app/document.py`, `dicomviewer/app/history.py`, `dicomviewer/app/file_io.py`, `dicomviewer/app/slot.py`, `dicomviewer/app/window.py`, `dicomviewer/app/settings_store.py`, `dicomviewer/ui/changes_view.py`, `dicomviewer/ui/tag_tree.py`, `dicomviewer/ui/theme.py`, `dicomviewer/sectors/panel.py` |
| **Status** | Implemented |

## Requirement

In an editing session, the system shall keep each slot's edits as a history
that can be undone and redone step by step, shall treat the file as modified
exactly when that history is away from the state last opened or saved, and
shall list the steps in a Changes tab from which the reader can move the
history to any step or revert the file to what is on disk.

## Rationale

Improvements backlog R13, feature idea 11, design D7
([`../design/improvements/D7-undo-redo-changes.md`](../design/improvements/D7-undo-redo-changes.md)).
Until now an edit could only be taken back by reopening the file, losing every
other edit with it, and the only sign of unsaved work was one bullet.
Confidence in editing is what editing being worth paying for (feature idea 6)
rests on, and a reviewable list of changes is what anonymisation (idea 7) and
saving several files (idea 23) will build on.

**The history.** Each slot's document has its own Qt `QUndoStack`. One edit is
one step: a value edited in the tags panel, a sequence edited as DICOM JSON
(SRS-021), or a sector wheel's value (SRS-032). A step holds the element's
path in the dataset, copies of its value before and after, the view it came
from, and the time. Undoing or redoing finds the element by its path again, so
a step still applies after the sequence around it was rebuilt by the steps
between. An edit that leaves the value as it was is not a step.

**The saved marker.** Opening a file and saving it put the marker where the
history is. The modified state, and with it SRS-022's title bullet, is "away
from the marker": undoing back to it clears the bullet, redoing past it sets it
again. Saving keeps the history. Another file in the slot, or Revert File,
starts a new one.

**The Edit menu.** Between File and View, in editing sessions only; like Save
(SRS-043) it is absent from a viewing session, not hidden:

| Item | Shortcut |
|---|---|
| Undo *step* ("Undo Slice Thickness") | Ctrl+Z (Cmd+Z) |
| Redo *step* | Ctrl+Shift+Z (Cmd+Shift+Z), and Ctrl+Y on Windows |
| Show Changes | Ctrl+Shift+H |
| Revert File… | |

Undo and Redo act on the active slot and are disabled with nothing to undo or
redo; a text field with focus keeps its own undo. A step taken in a slot that
is not active makes it active. After a step every view shows the value: the
tags panel's row (the element becomes its current row, unless the filter hides
it, when nothing is selected), the sector wheels, validation (SRS-046) and
Differences (SRS-078).

**Signs of unsaved work.**

- The title bar's bullet (SRS-022).
- The slot header: the bullet before the file name and "3 unsaved changes"
  after the description; its accessible name says the count.
- The tags panel: a row whose element differs from the saved state has a 6 px
  dot in `modified-fg` and "· edited" after its name; its accessible text says
  "edited". Undone back to the saved value, the mark goes.
- The Changes tab's badge: the steps between the marker and where the history
  is.

**The Changes tab.** A tab of the bottom panel (SRS-074), after Differences:

| Column | Shows |
|---|---|
| (marker) | ● a step done, ○ the saved state or a step undone, in `modified-fg` |
| Time | HH:MM |
| Element | the tag, or its path: `(0040,0555)[1] › (0040,A043)`; a wheel's step ends in the wheel's label |
| Name | the element's name, or the wheel's label |
| Before → after | the values as the tags panel shows them, cut at 80 characters, whole in the tooltip |
| Made in | Tags, Sector wheel or Sequence editor, and "· saved 10:52" on the step the file was saved at |

- The first row is the state the file was opened in, "Opened from disk", or
  "Saved 10:52" when the save was there.
- Undone steps stay, in `fg-muted` italics, until a new edit replaces them.
- The row the history is at is selected. Clicking a row, or Enter on it,
  moves the history there, undoing or redoing as many steps as it takes; the
  first row undoes everything.
- **Revert File…** sits right of the tabs.
- With no steps: "No changes since the file was opened." or "No changes since
  it was saved at 10:52." In a viewing session: "Editing is off. File › Enable
  Editing to make changes."

**Revert File.** Asks once: "Revert rnfl_od.dcm?", "Your 3 unsaved changes are
discarded and the file is read again from disk. This cannot be undone.", with
**Cancel**, the default, and **Revert**. Reverting reads the file again and
clears the history. It is disabled at the saved state.

**Replacing a modified file.** SRS-009's prompt now names the count:
"rnfl_od.dcm has 3 unsaved changes. Save before switching?"

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-080-1 | Each edit from the tags panel, the sequence editor or a sector wheel is one undoable step on that slot's history. |
| AC-080-2 | Undo and Redo, by menu and shortcut, act on the active slot, name the step, and update every view; a focused text field keeps its own undo. |
| AC-080-3 | The modified state is true exactly when the history is away from the saved marker; Save moves the marker and keeps the history. |
| AC-080-4 | The slot header shows the bullet and the change count; edited tags-panel rows say "edited". |
| AC-080-5 | Changes lists the steps with time, element, name, before → after and origin; clicking a step moves the history to it; undone steps stay visible until replaced. |
| AC-080-6 | Revert File… asks once, naming the count, then reloads the file and clears the history. |
| AC-080-7 | The Edit menu and its shortcuts exist only in editing sessions. |
| AC-080-8 | Replacing a modified file in a slot still prompts (SRS-009), naming the count. |

## Traceability

- Verified by `tests/test_history.py`, `TC-HIST-01` … `TC-HIST-13` (and
  `TC-HIST-08b`), each citing the criterion it covers. As with the other
  post-Round-3 requirements these IDs are not in
  [`../TEST_CASES.md`](../TEST_CASES.md), which is closed.
- The steps: `core.history` (`Change`, `change_for`, `apply`, `path_of`,
  `element_at`, `edited_paths`, `snapshot`, `unchanged`, `unsaved_text`), free of Qt.
- The document: `app.document.Document` (`history`, `modified`,
  `mark_saved`, `unsaved_steps`, `mark_edited`, `stepped`) and `EditCommand`.
- The window: `app.history.HistoryMixin` (`undo_edit`, `redo_edit`,
  `move_history_to`, `show_changes`, `revert_file`, `_add_edit_menu`,
  `_remove_edit_menu`, `_on_sector_edited`, `_after_history_step`,
  `_history_changed`); `FileIoMixin._on_edit_requested` and
  `_confirm_discard_if_modified`.
- The views: `ui.changes_view.ChangesView` and `ChangesTable`;
  `ui.tag_tree.TagTreeWidget.set_edited`; `app.slot.SlotHeader.show_changes`.
- The tab key: `CHANGES_TAB` in `app.settings_store`; the token `modified-fg`
  in `ui.theme` and `../design/tokens.json`.

## Notes

Amends SRS-009 (the prompt names the count), SRS-022 (the bullet follows the
saved marker, so undo can clear it), SRS-043 (an editing session has an Edit
menu), SRS-048 (the title bar's menus are File, Edit, View and Help in an
editing session), SRS-074 (the bottom panel gains Changes) and SRS-032 (a
wheel's edit is a step).

**Readings of the design.**

- "A text field keeps its own undo": the Edit menu's shortcuts are window
  shortcuts, and a focused line edit takes Ctrl+Z first, as Qt has it.
- An edit whose before and after values are equal (a value typed back as it
  was, in the tags panel or on a wheel) is not a step and does not mark the
  file modified.
- A bottom-panel tab with no count has no badge at all, so it keeps no room
  for one (SRS-074).
- "Clicking the first row undoes everything" holds when the first row is the
  state the file was opened in. After a save, the saved step carries "· saved
  HH:MM" and the first row stays the opened state.
- The history is per file and per session: it is not kept across restarts or
  across files.
