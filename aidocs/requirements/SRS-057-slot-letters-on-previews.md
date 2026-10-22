# SRS-057 — Show on the file strip which file is in which slot

| Field | Value |
|---|---|
| **ID** | SRS-057 |
| **Category** | Folder navigation |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/file_strip.py`, `dicomviewer/app/window.py`, `dicomviewer/app/folder_nav.py` |
| **Status** | Implemented |

## Requirement

While more than one slot is shown, the system shall badge each file strip
preview with the letter of every slot on screen that shows its file, and
shall ring the preview of the active slot's file.

## Rationale

Step 12 of the UI redesign plan ("Slot letters on previews"): with two files
side by side, the strip says which file is where, so the user does not lose
track of what they are comparing.

**The badge.** The design system's `dv-badge`: an 18 × 16 px rounded label in
`btn-bg` with the letter in `btn-fg`, 3 px in from the picture's top left
corner, the same badge the slot headers carry (SRS-056). A file in both slots
carries both letters side by side, in slot order. The preview's accessible
description says which slots show it ("In slot A and B").

**When.** Badges show only while the two-slot layout is in force, as the slot
headers do, and only for slots on screen: in the one-slot layout there is
nothing to tell apart. A file from another folder is badged when that folder's
strip is shown.

**The ring.** The accent ring (SRS-049) marks the active slot's file, and
moves when another slot is made active. An empty active slot rings nothing.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-057-1 | In the two-slot layout, the preview of a file shown in a slot carries that slot's letter, and its accessible description names the slot. |
| AC-057-2 | A file shown in both slots carries both letters, A then B. |
| AC-057-3 | The ringed preview is the active slot's file, and moves with the active slot. |
| AC-057-4 | Loading another file moves its slot's letter; the one-slot layout shows no letters, and two slots show them again. |
| AC-057-5 | The badge is drawn in `btn-bg` at the picture's top left, in both themes. |
| AC-057-6 | A window closed and shown again (from the Dock, on macOS) in the two-slot layout makes a slot active on a click anywhere in it, as before it was closed. |

## Traceability

- Verified by `tests/test_slot_letters.py`, `TC-LETTER-01` … `TC-LETTER-06`.
- Implemented by `FilePreview.set_letters` and `FileStrip.set_slot_letters` in
  `ui/file_strip.py`, `DicomViewerApp._show_slot_letters` and `showEvent` in
  `app/window.py`, and `_update_nav_state` in `app/folder_nav.py`.
- AC-057-6 is a review note on step 11 (SRS-056): closing the window stops
  watching for slot clicks, and showing it again now starts again.
