# SRS-060 — Dock the tool rail left or right, or hide it

| Field | Value |
|---|---|
| **ID** | SRS-060 |
| **Category** | Image viewing |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/window.py`, `dicomviewer/ui/tool_rail.py`, `dicomviewer/ui/theme.py`, `dicomviewer/ui/icons.py` |
| **Status** | Implemented |

## Requirement

The system shall let the user dock the tool rail (SRS-059) on the left or
the right of the slots and hide or show it from the title bar, and shall
remember both choices between sessions.

## Rationale

Step 15 of the UI redesign plan ("Dock tools left or right"): the rail sits
near the hand the user holds the mouse with, and goes away when the screen
is wanted for the images.

**The side.** *View → Tool Rail Side* offers *Left* and *Right*, one checked;
right is the default. On the left the rail sits between the activity rail
and the slots. Either way it is as tall as the slot area, and the slots take
the rest of the width. The design draws only the right-hand rail, so the
left one mirrors it: the 1 px `border` line faces the slots, and the pressed
tool's 2 px `accent` line is on the outer edge.

**The toggle.** The title bar's panel toggles gain one for the tools, beside
the tags toggle, also in the View menu as *Tool Rail*. Its icon draws the
rail on the side it docks on, in the theme's `fg`. Hidden, the slots widen
by the rail's 44 px, and the mouse tool in force stays in force: a drag
still does what the last chosen tool did.

**Remembered.** `tools_side` (`left` or `right`) and `tools_shown` are kept
in the settings; a value that is not a side is read as right.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-060-1 | A setting switches the rail between the slots' left and right; the slots take the rest of the width. |
| AC-060-2 | On either side, the rail's edge line faces the slots and the pressed tool's accent line is on the outer edge. |
| AC-060-3 | The side, and whether the rail is shown, are remembered between sessions. |
| AC-060-4 | The title bar toggle hides and shows the rail; hidden, the slots widen and the mouse tool stays in force. |
| AC-060-5 | The toggle's icon draws the rail on its side, in the theme in force. |

## Traceability

- Verified by `tests/test_tool_dock.py`, `TC-DOCK-01` … `TC-DOCK-05`.
- Implemented by `set_tools_side`, `set_tools_shown`, `_show_tools_toggle`
  and `_restore_tools` in `app/window.py`; `ToolRail.set_side` in
  `ui/tool_rail.py`; the `side="left"` rules in `ui/theme.py`; and the
  `panel-tools` and `panel-tools-left` icons in `ui/icons.py`.
