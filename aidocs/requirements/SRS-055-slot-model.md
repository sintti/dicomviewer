# SRS-055 — Hold a file and its views in one slot

| Field | Value |
|---|---|
| **ID** | SRS-055 |
| **Category** | Application behaviour |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/slot.py`, `dicomviewer/app/window.py` |
| **Status** | Implemented |

## Requirement

The system shall hold the open file and every view of it (the document, the
image with its frame and window/level, the sector analysis, and the tags with
their panel state) in one slot object, and shall show one slot, with nothing
in the window looking or behaving differently from before.

## Rationale

Step 10 of the UI redesign plan ("Slot model"). Steps 11 and 13 put two and
then four files side by side. Built on a window that held one file's state in
its own attributes, each would have meant a second copy of that code; built on
a slot, it is a second instance.

**What is a slot's.** `Slot` (`app/slot.py`) owns the `Document`, the Image and
Sector Analysis tabs, the tag tree, the tags panel, its rail and its open,
rail or hidden state. Each slot has a letter, A to D, which the file strip's
badges will match (step 12).

**What stays the window's.** The title bar, the file strip, the header strip,
the status bar and the tag filter, which applies to every slot (SRS-054).

**Nothing different.** The window's familiar names (`document`,
`image_panel`, `tag_tree`, `tags_dock` and the rest) are now views onto the
active slot, so the window's code and its tests read as before. There is no
slot header yet; it arrives with the second slot, where it is needed to choose
the active one.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-055-1 | In the one-slot layout the window shows one slot, `A`, which owns the document, the image and sector tabs, the tag tree, the tags panel, the rail and the tags state. |
| AC-055-2 | The window's names for those things are the active slot's, and opening a file fills the active slot. |
| AC-055-3 | The slot fills the area between the header strip and the status bar, from the activity rail to the tool rail (the window's edge before step 14), laid out as before: image on the left, tags on the right, no slot header. |
| AC-055-4 | A second slot shares no state with the first: its document, tags and tags state are its own. |
| AC-055-5 | Switching editing on or off reaches every slot's tag tree and sector panel. |

## Traceability

- Verified by `tests/test_slot.py`, `TC-SLOT-01` … `TC-SLOT-05`, and by every
  earlier test of the window, which runs unchanged through the active slot.
- Implemented by `Slot` and `SLOT_LETTERS` in `app/slot.py`, and
  `DicomViewerApp.slots`, `active_slot` and `_wire_slot`.

## Also in this change

The match count beside the tag filter (SRS-054) has a fixed width, as wide as
"999 matches", so the field beside it no longer shifts as the count changes
while typing (review note on step 9).
