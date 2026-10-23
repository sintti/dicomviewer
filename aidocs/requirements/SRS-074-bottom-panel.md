# SRS-074 — Show a bottom panel under the slots

| Field | Value |
|---|---|
| **ID** | SRS-074 |
| **Category** | Application behaviour |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/bottom_panel.py`, `dicomviewer/app/problems.py`, `dicomviewer/app/window.py`, `dicomviewer/app/slot.py`, `dicomviewer/app/settings_store.py` |
| **Status** | Implemented |

## Requirement

The system shall offer a panel of tabs under the slots that describes the
active slot; shall show and hide it from the View menu, its shortcut, a title
bar toggle and its own Close button; shall let it be resized within bounds and
maximised; and shall restore its open state, height and tab in the next
session.

## Rationale

Improvements backlog R7, the shell half of design D1
([`../design/improvements/D1-validation-panel.md`](../design/improvements/D1-validation-panel.md)).
SRS-046 put its findings in a third tab beside the image. The redesign made
every slot a small viewer of its own, and a findings table is wider than a
slot in the four-slot layout; findings also have to sit beside the tags panel
they jump into, not replace the image. So D1 adds region 9 of the shell, a
bottom panel, and the Problems tab is its first tab. Three later designs add
theirs: D3 (Bytes), D5 (Differences) and D7 (Changes).

**Where it sits.** Under the slot grid and above the status bar, as wide as
the slot grid; the explorer, activity rail and tool rail keep their full
height. The product owner had not settled the placement when this was built,
so it is the brief's recommended one, and it is decided in one method,
`ProblemsMixin._place_bottom_panel`: the slot grid and the panel share a
vertical splitter that takes the grid's place in the viewer row. Moving the
panel is a change to that method.

**What it describes.** Always the active slot, named at the right of its tab
bar ("Slot A · rnfl_od.dcm"). Activating another slot changes what it shows;
nothing is pinned.

**Opening it.** View › Panel, Ctrl+J (Cmd+J on macOS), and a toggle in the
title bar after the tags toggle, drawn as a box with its lower part ruled off.
Hidden on first run. Each tab may offer more ways in: Problems is opened by
the error and warning counts (SRS-046).

**Focus.** Opened from the keyboard, menu or toggle, focus goes into the
current tab; closed with focus inside it, focus goes back to the active slot
(its tags, or its file in the strip when the tags are folded). Esc inside the
panel returns focus to the active slot and leaves the panel open.

**Size.** 260px high at first; at least 120px; at most 70% of the window's
height, applied again as the window is resized. Dragged by its top edge; the
height dragged to is remembered. Maximise gives it the slot grid's height,
the slots folded to their headers so that the active slot can still be
chosen, one slot included; Restore, or closing the panel, puts them back.

**Kept between sessions.** Open state, height and tab, under
`bottom_panel/shown`, `bottom_panel/height` and `bottom_panel/tab` in the
settings catalogue (SRS-072). Layout presets (SRS-067) do not include the
panel. Maximised is not kept.

**Deliberately excluded:** a panel that follows a slot other than the active
one; moving the panel elsewhere (D1's placement question for the product
owner); the Bytes, Differences and Changes tabs, which are their own items.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-074-1 | The panel is hidden on first run. View › Panel (Ctrl+J), the title bar toggle after the tags toggle, and the panel's Close button show and hide it, and the menu item and toggle are checked while it is shown. Its tab names are in capitals. |
| AC-074-2 | Its open state, its height as last dragged, its current tab, and the Problems tab's Errors and Warnings toggles, are restored in the next session. |
| AC-074-3 | It opens 260px high, cannot be made shorter than 120px or taller than 70% of the window's height, and the bound follows the window's height. |
| AC-074-4 | Opened from the keyboard, menu or toggle, focus goes into its current tab; closed with focus inside it, focus returns to the active slot. Esc inside it returns focus to the active slot without closing it. |
| AC-074-5 | It names the active slot and its file, and its content follows activation. |
| AC-074-6 | Maximised, it takes the slot grid's height and every slot on screen shows only its header, one slot included; restored or closed, the slots are as they were and the panel has its height again. |
| AC-074-7 | It sits under the slot grid, as wide as it, and above the status bar; the tool rail and the explorer reach the status bar beside it. |

## Traceability

- Verified by `tests/test_problems_panel.py`, `TC-PANEL-01` … `TC-PANEL-07` (with 06b),
  each citing the criterion it covers. As with the other post-Round-3
  requirements these IDs are not in [`../TEST_CASES.md`](../TEST_CASES.md),
  which is closed.
- The panel: `dicomviewer.ui.bottom_panel.BottomPanel` (tabs, badges, context,
  Maximise, Close, Esc). Its place, size, focus and settings:
  `dicomviewer.app.problems.ProblemsMixin`. A slot's foldable body:
  `Slot.body`.
- The settings: `PANEL_SHOWN`, `PANEL_HEIGHT`, `PANEL_TAB`, `PROBLEMS_ERRORS`,
  `PROBLEMS_WARNINGS` in `dicomviewer.app.settings_store`; `PANEL_TABS` lists
  the tabs a stored tab may name, and each later tab adds itself.

## Notes

Amends SRS-048 (a region of its own between the workspace and the status bar) and
SRS-059 (the tool rail stands beside the slots and the panel together). The
Problems tab is SRS-046's AC-046-10 to 14.

Amended by [SRS-078](SRS-078-tag-differences.md): the panel gains the
Differences tab, and a tab with nothing to count shows no badge (the badge
was hidden before the tab bar took it, which showed it again as an empty
pill).

**Readings of the design.** The badge after a tab's name shows only when
there is something to count. A slot header's counts are shown only where the
header is: with one slot the header stays hidden, as SRS-056 has it, except
while the panel is maximised, so loading a file never moves the image; the
status bar carries the counts there.
