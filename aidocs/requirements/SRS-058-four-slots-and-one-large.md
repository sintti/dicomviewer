# SRS-058 — Show four files, or one large beside two small

| Field | Value |
|---|---|
| **ID** | SRS-058 |
| **Category** | Application behaviour |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/slot.py`, `dicomviewer/app/window.py`, `dicomviewer/app/session.py` |
| **Status** | Implemented |

## Requirement

The system shall offer, beside the one- and two-slot layouts, a 2 by 2 grid
of four slots and a layout of one large slot beside two small ones. Changing
the layout shall leave every file in its slot, and a window too narrow for
two columns shall stack the slots in one.

## Rationale

Step 13 of the UI redesign plan ("Four slots and one large, two small"): a
user reading an exam sees several of its images at once. It builds on the
slots of SRS-055 and SRS-056.

**The switcher.** Four buttons in the title bar and under View → Layout, in
the design's order: *One Slot*, *Two Slots*, *Four Slots* and *One Large, Two
Small* (icons `layout-1`, `layout-2`, `layout-4`, `layout-1-2`). The layout is
remembered as the number of slots it shows: 1, 2, 4 or 3.

**The layouts.** Four slots sit A B over C D. One large and two small puts A
on the left, three fifths of the width and the full height, and B over C on
the right; the design's icon draws it nearer two thirds, but at the usual
window widths that left the small slots too little room beside their tags.

**Narrow windows.** A column narrower than 560 px (`SLOT_MIN_WIDTH`) leaves
too little beside a 320 px tags panel to see, so while the slot area is
narrower than two such columns the slots stack in one column, in letter
order, and go back to their columns when it widens. Stacked, each slot keeps
at least 360 px of height (`STACKED_MIN_HEIGHT`: its header, tabs, an image
worth looking at and the window/level sliders), and the slot area scrolls
rather than squeeze them or make the window taller; a slot made active is
scrolled into view; the Sector Analysis tab
scrolls too, so a small slot is not held as tall as the two wheels.

**Built when needed.** Slots C and D are built the first time a layout shows
them, with their own tags state and split restored from settings (`_C`,
`_D`). Every slot is restyled at each change of theme, shown or not, and the
two extra slots more than doubled that cost for a window that never shows
them.

**Unchanged.** A layout that hides the active slot makes slot A active.
Closing asks about the unsaved edits in a hidden slot in the smallest layout
that shows it, and then puts the chosen layout back (SRS-056).

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-058-1 | The switcher offers one, two and four slots and one large with two small, in that order, each with its icon; four slots are a 2 by 2 grid, and one large with two small puts A at full height on the left and B over C on the right. The choice is remembered. |
| AC-058-2 | Changing the layout leaves every file in its slot, and the strip's letters show the slots on screen. |
| AC-058-3 | A slot area narrower than two 560 px columns stacks the slots in one column, in letter order, without widening or heightening the window; stacked, each slot is at least 360 px tall and the column scrolls, and a slot made active is scrolled into view. Widened, they go back. One slot is never stacked. |
| AC-058-4 | Four slots fit a 1400 by 800 window without scrolling; the Sector Analysis tab scrolls within its slot. |
| AC-058-5 | Slots C and D are built when a layout first shows them, with their own tags state kept between sessions; every slot belongs to the window, shown or not. |
| AC-058-6 | A layout that hides the active slot makes slot A active; one that still shows it keeps it active. |
| AC-058-7 | Closing with unsaved edits in a hidden slot shows it in the smallest layout that holds it, and keeps the remembered layout. |

## Traceability

- Verified by `tests/test_slot_grid.py`, `TC-GRID-01` … `TC-GRID-07`.
- Implemented by `GRIDS`, `SLOT_MIN_WIDTH`, `SlotGrid` and
  `KeyPassingScrollArea` in `app/slot.py`; `LAYOUTS`, `set_slot_layout` and
  `_build_slots` in `app/window.py`; and `_restore_slot` in `app/session.py`.
