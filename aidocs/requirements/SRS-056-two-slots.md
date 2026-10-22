# SRS-056 — Show two files side by side

| Field | Value |
|---|---|
| **ID** | SRS-056 |
| **Category** | Application behaviour |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/slot.py`, `dicomviewer/app/window.py`, `dicomviewer/app/session.py` |
| **Status** | Implemented |

## Requirement

The system shall offer a one-slot and a two-slot layout. In the two-slot
layout it shall show two files side by side, each under a header that names
its slot and file, and shall load the file chosen in the file strip into the
active slot, which the user chooses by clicking it.

## Rationale

Step 11 of the UI redesign plan ("Two slots"): a user comparing two scans
sees both at once rather than switching back and forth. It builds on the slot
of SRS-055, so the second slot is a second instance of the first.

**The switcher.** Two buttons in the title bar, *One Slot* and *Two Slots*
(icons `layout-1` and `layout-2`), the one in force pressed, also under
View → Layout. The layout is remembered for the next session; the files are
not.

**The header.** In the two-slot layout each slot has a 32 px header
(`size-slot-header`): the slot's letter on a badge, the file name, and the
series description in muted text. The active slot's header carries a 2 px
`accent` line along its top. Clicking the header, or anywhere in the slot,
makes it active. In the one-slot layout there is no header, and the window
looks as it did before.

**The active slot.** The file strip, ◀ ▶, Save, the exports, the header
strip, the status bar and the window title all act on or describe the active
slot. Activating an empty slot keeps the strip as it was, so a file can be
chosen from it. An edit is made in the slot it was made in: a slot whose
views ask for an edit is made active first.

**The tags.** Each slot keeps its own open, rail or hidden state and width,
slot A under the settings names it always had, slot B under the same names
with `_B` after them. The title bar's tags toggle acts on the active slot.
The filter applies to both slots, so one tag can be followed across two
files; its field sits in the active slot's panel and moves when the active
slot changes.

**Unsaved edits.** Closing or quitting asks about the edits in each slot. A
slot hidden by the one-slot layout is shown and made active before it is
asked about, so the question is about a file the user can see. Going back to
one slot keeps the second slot's file for when two are shown again.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-056-1 | The title bar and View → Layout offer one and two slots, exactly one checked; the choice is remembered, and an unknown saved value means one slot. |
| AC-056-2 | In the two-slot layout each slot has a header; clicking it, or anywhere in the slot, makes that slot active, and only the active header shows the accent line. |
| AC-056-3 | Choosing a file in the strip loads it into the active slot and leaves the other slot's file in place; the strip's position, the title and the status bar follow the active slot. |
| AC-056-4 | Each slot keeps its own tags state across sessions; the tags toggle acts on, and shows, the active slot's. |
| AC-056-5 | An edit, its modified mark (• in the header and title) and a tag-edit request belong to the slot they came from. |
| AC-056-6 | The filter applies to both slots; its field is in the active slot's panel, and its count is the active slot's. |
| AC-056-7 | Closing asks about unsaved edits in every slot, showing a hidden one first; cancelling keeps the window open, in the layout that shows it. Answered, the saved layout is still the one the user chose. |
| AC-056-8 | Back in the one-slot layout slot A is active, has no header and is drawn as before step 11; slot B keeps its file. |

## Traceability

- Verified by `tests/test_two_slots.py`, `TC-TWO-01` … `TC-TWO-08` (with `TC-TWO-01b` and `TC-TWO-07b`).
- Implemented by `SlotHeader` and `Slot.setting` in `app/slot.py`;
  `DicomViewerApp.set_slot_layout`, `activate_slot`,
  `_confirm_discard_everywhere` and `_filter_slots` in `app/window.py`; and
  the per-slot splitter and tags settings in `app/session.py`.
- Changes SRS-055's AC-055-1, which now speaks of the one-slot layout.
