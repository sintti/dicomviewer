# Improvements triage, after the UI redesign

Sorts every open item of [FEATURE_IDEAS.md](FEATURE_IDEAS.md), plus the open
decisions left by the redesign and the known issues, into three queues. Written
2026-10-23, once the 24-step redesign was merged (last step #53).

The work runs in the same loop as the redesign: a designer works the design
queue, a developer builds the ready queue one item per PR with an SRS document
and tests, and a reviewer tests, reviews and merges each PR. An item whose
design is done moves to the end of the ready queue. Item numbers are
FEATURE_IDEAS numbers.

**Why some items split.** Most items have a part that is logic with no new
screen, and a part that needs a place in the redesigned window. Several were
specified before the redesign: SRS-046, for one, puts validation in "a third
tab after Image and Sector Analysis", a panel the redesign replaced. The logic
half is ready now; the screen half waits for design.

## Ready to implement

In build order.

| # | Item | Scope |
|---|---|---|
| R1 | **21** SOP class in the header strip | As specified in item 21: the registered name after Modality, the UID in the tooltip. Amends SRS-040. |
| R2 | **16a** Validation rules | SRS-046's 22-rule catalogue as a module with no UI: runs on load and after each edit, logs counts, adds the diagnostics section (AC-046-1 to 9, 15 to 17). The panel is D1. |
| R3 | **10** Remaining exports | Tags as CSV and as DICOM JSON (PS3.18), respecting the active filter; sector values as CSV. Commands beside SRS-045's exports. |
| R4 | **17a** Display pipeline | Honour VOI LUT Sequence in the windowing pipeline; add an actual-size (1:1) zoom as a View command with a shortcut. No new rail button. |
| R5 | **1a** Settings store | One typed store with defaults and migration that takes over the existing QSettings keys (session, recent files, editing, layout, PACS timeout, `update/*`). No dialog; that is D2. Per-user scope. |
| R6 | **3a** Private dictionary baseline | Bundle DCMTK's `private.dic` (check its licence first), look private elements up by creator, group and offset, and show the names in the tags panel. Topcon entries wait for sample files. |
| R7 | **16b** Validation panel | [D1 brief](design/improvements/D1-validation-panel.md). Adds the bottom panel the later designs share. Needs R2. |
| R8 | **1b** Settings dialog | [D2 brief](design/improvements/D2-settings-dialog.md). Needs R5. |
| R9 | **20** Raw element inspector | [D3 brief](design/improvements/D3-raw-element-inspector.md). Needs R7. |
| R10 | **17b** Pixel probe and window presets | [D4 brief](design/improvements/D4-pixel-probe-and-presets.md). Needs R4. |
| R11 | **9** Tag diff | [D5 brief](design/improvements/D5-tag-diff.md). Needs R7. |
| R12 | **14** Study and series grouping | [D6 brief](design/improvements/D6-study-series-grouping.md). |
| R13 | **11** Undo, redo and pending changes | [D7 brief](design/improvements/D7-undo-redo-changes.md). Needs R7. |
| R14 | **18** Sector layouts | [D8 brief](design/improvements/D8-sector-layouts.md). Eye orientation decided by Erkka: mirror for the left eye. |

## Needs UX/UI design first

All eight are designed (2026-10-23) and have moved to the ready queue as R7 to
R14; the briefs are in [design/improvements](design/improvements/README.md).

Each needs a screen, panel or control the design artifacts do not have. The
designer adds it to the Claude Design plan in the existing design system, then
hands it to the developer queue.

| # | Item | What to design |
|---|---|---|
| D1 | **16b** Validation panel | Where findings live in the new shell, the count badge, sorting, and the jump from a finding to its tag (AC-046-10 to 14, reworded for the new layout). |
| D2 | **1b** Settings dialog | Categories and layout, built on R5. |
| D3 | **20** Raw element inspector | A byte view for binary, UN and undecodable elements: declared and actual length, text rendering. Where it opens from in the tags panel. |
| D4 | **17b** Pixel probe and named presets | Where the stored, rescaled and displayed values under the cursor appear; how named window presets (Window Center & Width Explanation) are offered. |
| D5 | **9** Tag diff | Differences between the two slots' files: only in A, only in B, changed, with an ignore list. Builds on the two-slot layout. |
| D6 | **14** Study and series grouping | A local folder grouped by patient, study and series in the explorer or strip, reusing the PACS scan-type grouping where it fits. DICOMDIR later. |
| D7 | **11** Undo, redo and pending changes | An edit history with a reviewable list of pending changes and *Revert to file*. |
| D8 | **18** Sector layouts | Generalised sector wheels, starting with the ETDRS 9-subfield grid. Thickness maps stay with 4. |

## Blocked on Erkka

Nothing here starts until the question is answered.

| Item | Open question |
|---|---|
| PACS follow-up | Which PACS comes first and whether it has DICOMweb, how it logs in, a test server or account, and intended use: research and review, or diagnosis. See [PACS_ACCESS.md](design/PACS_ACCESS.md) section 4. Until then the app keeps "Not for diagnostic use". |
| **7** Anonymisation | Whether to handle names inside encapsulated PDFs and burned-in pixels, or refuse those files. Then it needs design; it also needs R6. |
| **23** Save several files | Which reading the colleague meant: edits kept across files with one Save All (builds with D7), or one edit to many files (that is 8). |
| **5** Updates | Where the update channel is hosted (UPDATER_PLAN D1), and the signing key made on the developer's Mac. |
| M4 | Policy for edited files: a new SOP Instance UID, or in-place correction documented. |
| **4**, **6**, **13** | Research and product decisions, not build work. |
| **8** Batch | Waits on 7 and 14. |

## Done since the list was written

- **21** SOP class in the header strip (R1): SRS-069.
- **16a** Validation rules (R2): SRS-046, AC-046-1 to 9 and 15 to 17.
- **10** Remaining exports (R3): SRS-070.
- **17a** VOI LUT and actual size (R4): SRS-071.
- **1a** Settings store (R5): SRS-072.
- **3a** Private dictionary baseline (R6): SRS-073. DCMTK `private.dic` is BSD-3-Clause (OFFIS); bundled with its licence.
- **16b** Validation panel (R7): SRS-046 AC-046-10 to 14, in the bottom panel of SRS-074. The panel is at D1's recommended place, decided in one method, while the product owner's answer on placement is open.
- **1b** Settings dialog (R8): SRS-075. D4's pixel probe and presets add their rows to its Viewing page.
- **17b** Pixel probe and window presets (R10): SRS-077.
- **9** Tag diff (R11): SRS-078, the bottom panel's Differences tab.
- **14** Study and series grouping (R12): SRS-079, the explorer's Studies view. DICOMDIR reading is a later step.
- **11** Undo, redo and pending changes (R13): SRS-080, the Edit menu and the bottom panel's Changes tab.
- **18** Sector layouts (R14): SRS-081, layout definitions. The ETDRS grid it first read from a Macular Grid Thickness and Volume Report was withdrawn by SRS-082: Sector Analysis is for Topcon Maestro's JSON sector data only. Left-eye figures are mirrored, as Erkka decided on 2026-10-23.
- **22** Two files side by side: the two-slot layout, SRS-056, and four slots, SRS-058.
- **17** in part: drag to window, zoom, pan and frame scrolling are the tool rail's, SRS-059.
