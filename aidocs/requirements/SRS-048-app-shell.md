# SRS-048 — Keep the title bar, activity rail and status bar in place

| Field | Value |
|---|---|
| **ID** | SRS-048 |
| **Category** | Application behaviour |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/window.py`, `dicomviewer/app/file_io.py`, `dicomviewer/ui/theme.py` |
| **Status** | Implemented |

## Requirement

The system shall lay the window out as a title bar across the top, an activity
rail down the left and a status bar along the bottom, at the design system's
sizes, and shall keep them in place while files are opened, so that only the
workspace between them changes.

## Rationale

Step 2 of the UI redesign plan ("App shell"). Every later region — the file
strip, the slots, the tags panel, the tool rail, the explorer — is built inside
this frame, so the frame is built first and kept still: opening a file must not
make the screen jump.

**Menus in the title bar.** The design puts the menus in the 36px title bar.
Outside macOS they are the same menu bar, moved there. On macOS they stay in the
screen's menu bar, where that platform's users look for them, and the title bar
holds the controls only.

**The rail starts empty.** Its buttons are Explorer (step 16) and PACS (step
18). A button that opens nothing would be a control that does nothing, so each
arrives with the panel it opens, and the rail is just the 48px column until then.

**Controls move later, not now.** The file and filter controls stay in the title
bar until the regions that take them over exist: the file strip (steps 4–5) and
the tags panel (steps 7–9). The existing viewer sits in the workspace and works
as before.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-048-1 | The title bar is 36px high, across the full width above everything else. Outside macOS the File, View and Help menus are in it, at its left; on macOS they remain in the screen's menu bar. |
| AC-048-2 | The activity rail is 48px wide, at the left edge between the title bar and the status bar, on the `rail-bg` token. |
| AC-048-3 | The status bar is 24px high at the bottom, with no resize grip. |
| AC-048-4 | The workspace — the header strip, tag tree and image panel — fills the space between the three, and works as before. |
| AC-048-5 | The three regions keep their size and position while a file is opened, switched or closed. |
| AC-048-6 | The status bar shows the open file's modality beside the file facts of SRS-016, and nothing for a file that has none or before one is opened. It follows an edit to the Modality element. |

## Traceability

- Verified by `tests/test_shell_regions.py`, `TC-SHELLR-01` … `TC-SHELLR-06`, each
  citing the criterion it covers. These IDs live with the tests, as for SRS-047.
- Extends SRS-016: its criteria are unchanged, and AC-016-1's text is still the
  first label; the modality is a second label after it.
- Every test of a menu or the toolbar goes through `DicomViewerApp.menuBar()`,
  which returns the title bar's menus on every platform.
- Amended by [SRS-074](SRS-074-bottom-panel.md): another region, the bottom panel (the design's region 9), sits between the workspace and the status bar; the status bar gains the error and warning counts of [SRS-046](SRS-046-validate-the-open-file.md), before the intended-use notice.
- Amended by [SRS-077](SRS-077-pixel-probe-and-window-presets.md): the pixel probe stands left of the counts, and the open file's path and size are cut in the middle when the bar is short of room, whole in their tooltip, so the items right of them keep their width.

## Notes

**Not yet in the design.** The title bar's layout switcher and panel toggles
(steps 8, 11, 15) and the status bar's folder position, window/level and zoom
(steps 6, 14) arrive with the features they report on.
