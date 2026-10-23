# D7 — Undo, redo and pending changes

Feature 11. Canvas board: **D7 · Undo, redo and pending changes (11)**. Adds
the **Changes** tab to the bottom panel from [D1](D1-validation-panel.md).
Replaces the modified flag of `app/document.py` with an undo stack per
document (Qt's `QUndoStack`).

## Model

- **One history per slot's document.** Every edit (tags panel value edit,
  sequence edit as DICOM JSON per SRS-021, sector wheel edit per SRS-032) is
  one command holding the element path, the value before and after, the view
  it came from, and the time.
- **Undo and redo act on the active slot.** When a text field (the tag filter,
  an edit dialog) has focus, it keeps its own undo.
- **Saved state is a marker in the history** (`setClean()` on save and on
  open). The modified state, and so the title bullet of SRS-022, is "not at
  the saved marker": undoing back to it clears the bullet; redoing past it sets
  it again. Saving keeps the history.
- **Loading another file into the slot** replaces the history, after SRS-009's
  save/discard/cancel prompt, which now names the count: "rnfl_od.dcm has 3
  unsaved changes."
- **Revert File** reloads from disk and clears the history.

Validation (D1) re-runs after undo and redo as after any edit; Differences
(D5) updates.

## Edit menu

A new **Edit** menu between File and View, present in editing sessions only
(SRS-043: absent, not hidden, as Save is):

| Item | Shortcut | Notes |
|---|---|---|
| Undo <step> | Ctrl+Z / Cmd+Z | "Undo Slice Thickness". Disabled with nothing to undo. |
| Redo <step> | Ctrl+Shift+Z / Cmd+Shift+Z; also Ctrl+Y on Windows | |
| — | | |
| Show Changes | Ctrl+Shift+H | Opens the bottom panel on Changes. |
| Revert File… | | Disabled at the saved state. |

After an undo or redo the changed element becomes the current row in the tags
panel (no filter clearing, unlike D1's jump; if filtered out, nothing is
selected), and the sector wheel shows the restored value.

## Signals of unsaved work

- **Title bar**: the existing leading bullet (SRS-022).
- **Slot header**: the bullet before the file name and "3 unsaved changes"
  after the description. Accessible name includes the count.
- **Tags panel**: a row whose element differs from the saved state adds
  "· edited" after its name and a 6px dot in `modified-fg`. Undone back to the
  saved value, the mark goes.
- **Changes tab label**: the count of steps between the saved marker and the
  current point.

## Changes tab

Columns: marker, Time (HH:MM), Element (tag or path, e.g.
`(3F93,101F)[0] › RNFL TS` for a wheel edit), Name, Before → after (values cut
as the tags panel cuts them, full in the tooltip), Made in (Tags, Sector wheel,
Sequence editor).

- First row: the saved state, "Opened from disk" or "Saved 10:52", with a
  hollow marker.
- Done steps: filled `modified-fg` marker, normal text.
- The current step: selected row.
- Undone steps (redo-able): `fg-muted`, italic, hollow marker; they stay until
  a new edit discards them.
- **Clicking a row moves the history to that point** (undo or redo as many
  steps as needed), the `QUndoView` behaviour. Clicking the first row undoes
  everything. Arrow keys plus Enter do the same.
- Right of the tabs: **Revert File…**.
- Empty: "No changes since the file was opened." / "No changes since it was
  saved at 10:52."
- Viewing session: "Editing is off. File › Enable Editing to make changes."

## Revert File

A confirmation, "Revert rnfl_od.dcm?" with "Your 3 unsaved changes are
discarded and the file is read again from disk. This cannot be undone." and
**Cancel** / **Revert** (the filled button; Cancel is the default for Enter).

## New token

| Token | Dark 2026 | Quiet Light | Use |
|---|---|---|---|
| `modified-fg` | `#e2c08d` | `#895503` | Edited-row dot and the Changes markers. Text alongside always says "edited" or gives the count. |

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-1 | Each edit from the tags panel, the sequence editor or a sector wheel is one undoable step on that slot's history. |
| AC-2 | Undo and Redo, by menu and shortcut, act on the active slot, name the step, and update every view; a focused text field keeps its own undo. |
| AC-3 | The modified state is true exactly when the history is away from the saved marker; Save moves the marker and keeps the history. |
| AC-4 | The slot header shows the bullet and the change count; edited tags-panel rows say "edited". |
| AC-5 | Changes lists the steps with time, element, name, before → after and origin; clicking a step moves the history to it; undone steps stay visible until replaced. |
| AC-6 | Revert File… asks once, naming the count, then reloads the file and clears the history. |
| AC-7 | The Edit menu and its shortcuts exist only in editing sessions. |
| AC-8 | Replacing a modified file in a slot still prompts (SRS-009), naming the count. |

## Not in this design

Undo across slots or files, persisting history across restarts, and saving
several files at once (item 23, still blocked on which reading is meant; this
history is per file and fits either).
