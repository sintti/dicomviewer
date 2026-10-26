# SRS-059 — Reach the image tools from a tool rail

| Field | Value |
|---|---|
| **ID** | SRS-059 |
| **Category** | Image viewing |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/tool_rail.py`, `dicomviewer/ui/image_panel.py`, `dicomviewer/app/window.py` |
| **Status** | Implemented |

## Requirement

The system shall show a tool rail beside the slots with four mouse tools
(window/level, zoom, pan and scroll), of which one is in force at a time and
shown pressed, and four commands (rotate, flip, invert and reset) that act on
the active slot's image.

## Rationale

Step 14 of the UI redesign plan ("Tool rail"): the main image tools within
reach, rather than behind menus or only on the sliders.

**The rail.** The design system's `dv-tools`: `size-tool-rail` (44 px) wide,
`chrome-bg` with a 1 px `border` on its left, at the right edge of the viewer
from the header strip to the status bar. Buttons are 44 × 34 px with the
design's icons (`window-level`, `zoom`, `pan`, `stack`; `rotate`, `flip`,
`invert`, `reset`) in `fg-muted`; the pressed tool has a `selection`
background, a 2 px `accent` line on its right and `fg-strong` ink. A 24 px
line separates the two groups. Step 15 lets it dock on the left (SRS-060).

**The mouse tools.** One for every slot; a drag on any image does what it
says, and that slot becomes active as any click in it does (SRS-056).
- *Window/Level*: right widens the window, down raises the level; 200 px of
  drag changes them by the window's own width. The sliders follow.
- *Zoom*: up zooms in, down out, from the fitted size (SRS-028) to 16 times
  it; the wheel zooms too. The point under the viewport's centre stays put.
  Only the part of the image in view is drawn at the zoom, so a zoomed
  image costs no more to draw than a fitted one.
- *Pan*: moves a zoomed image with the hand, as far as its edges. There are
  no scroll bars.
- *Scroll*: a frame per 12 px of drag, down or to the right onwards,
  whichever way the drag mostly goes. With any other tool the wheel steps a
  frame a notch; a trackpad's small steps add up to notches. A sideways
  swipe or a tilted wheel steps the frames with every tool, Zoom included,
  to the right onwards; Window/Level keeps its drag across
  for the width, and the frame slider (SRS-025) is the drag through the
  frames with it.

**The commands.** For the active slot's image: rotate a quarter turn
clockwise, mirror left to right, invert the greys, and reset (fitted,
upright, not mirrored or inverted, the file's own window and level). Opening
another file resets the view too.

**The view, not the file.** None of these changes the dataset, and exports
(SRS-045) still write the frame as windowed, unrotated and uninverted.

**Also in this change.** A slot made active by a click in it is no longer
scrolled into view in a stacked column: the user can already see what they
clicked, and the start of a drag would otherwise move under them (review
note on step 13, SRS-058).

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-059-1 | The rail is 44 px wide at the viewer's right edge, as tall as the slot area, with the four mouse tools, a separator and the four commands. |
| AC-059-2 | One mouse tool is in force at a time, in every slot, shown pressed; Window/Level is in force at first. |
| AC-059-3 | Dragging on an image changes its window/level, zoom, pan or frame as the tool says; the wheel zooms with Zoom and steps frames otherwise, and scrolled sideways steps frames with every tool. |
| AC-059-4 | Every button has a tooltip and an accessible name. |
| AC-059-5 | Rotate, flip, invert and reset change only the active slot's image; reset brings back the image as opened. |
| AC-059-6 | Opening a file shows it as it is; exports are unchanged by the view. |
| AC-059-7 | The icons are drawn in the theme in force, strong for the pressed tool. |
| AC-059-8 | A slot made active by a click in a stacked column is not scrolled; made active another way, it is. |

## Traceability

- Verified by `tests/test_tool_rail.py`, `TC-TOOL-01` … `TC-TOOL-09`, with `TC-TOOL-01b`, `TC-TOOL-04b`,
  `TC-TOOL-05b` and `TC-TOOL-05c`.
- Implemented by `ToolRail` in `ui/tool_rail.py`; the tools, `set_tool`,
  `rotate`, `flip`, `invert`, `reset_view` and `eventFilter` in
  `ui/image_panel.py`; and `_on_tool_chosen`, `_on_tool_command` and
  `activate_slot(reveal=)` in `app/window.py`.
- Changes SRS-055's AC-055-3: the slot reaches the tool rail, not the
  window's edge.
- Amended by [SRS-071](SRS-071-voi-lut-and-actual-size.md): from actual size the zoom range takes in the zoom the image is at.
- Amended by [SRS-074](SRS-074-bottom-panel.md): the rail stands beside the slots and the bottom panel together, reaching the status bar.
- Amended by [SRS-077](SRS-077-pixel-probe-and-window-presets.md): a right-click on the Window/Level tool, or holding it down, opens the window presets.
