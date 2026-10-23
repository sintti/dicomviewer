# SRS-054 — Filter the tags from the panel, and keep the filter across files

| Field | Value |
|---|---|
| **ID** | SRS-054 |
| **Category** | Tag browsing |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/tags_panel.py`, `dicomviewer/ui/tag_tree.py`, `dicomviewer/app/window.py`, `dicomviewer/app/file_io.py`, `dicomviewer/ui/theme.py` |
| **Status** | Implemented |

## Requirement

The system shall place the tag filter (SRS-014) and its match stepping
(SRS-041) in the tags panel, under its heading; shall match a tag's name,
number or value; shall keep the filter text when the open file changes and
apply it to the new file's tags; and shall say "No tags match" when the filter
leaves no row.

## Rationale

Step 9 of the UI redesign plan ("Filter tags"). A filter is most often used to
follow one tag through a whole folder: the patient ID across a series, the
slice location from scan to scan. Cleared on every file, as it was, it had to
be typed again at each step.

**In the panel.** The field, ▲, the match count and ▼ sit in a row under the
`TAGS` heading, the design's `dv-tags-filter`, beside the rows they act on; the
title bar keeps only Open and ◀ ▶. Find (Ctrl+F) still reaches the field and
opens a folded panel (SRS-053). The step actions stay the window's too, so F3
and Shift+F3 work while the panel is folded or hidden, and open it.

**What matches.** A row's four columns, its search text (SRS-041), and now the
name the panel shows ("Patient's Name") as well as the keyword
(`PatientName`), so what is read can be typed.

**Kept across files.** Opening another file leaves the field as it is and
filters the new tree by it once, as part of filling it. A filter still waiting
for a pause in typing (large trees, SRS-014) is applied to the new tree, not
to the old one.

**Groups and nothing.** A group with no row left is hidden (SRS-052), and each
heading counts the rows it still shows. When the filter leaves none at all, the
panel says "No tags match" in muted text where the rows were; the count beside
the field is then empty rather than saying it a second time. Clearing the field
brings every row back.

**Slots.** The plan says the filter applies to every slot. There is one slot
until step 10; the filter belongs to the window, not to a file, so later slots
inherit it.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-054-1 | The filter field (placeholder "Filter tags", with a clear button), ▲, the match count and ▼ are in a row under the tags panel's heading; the title bar has no filter field. |
| AC-054-2 | A row matches when the text occurs, case-insensitively, in its name as shown, its keyword, its `(gggg,eeee)` number or its value. |
| AC-054-3 | Opening another file keeps the filter text and applies it to the new file's tags once; a filter waiting for a pause in typing is applied to the new tree. |
| AC-054-4 | Groups with no matching row are hidden, and each heading shows how many rows it still holds. |
| AC-054-5 | When nothing matches, the panel shows "No tags match" in the muted colour, and hides it again when something does or the field is cleared; clearing the field shows every row again. |
| AC-054-6 | The next and previous match keys work while the panel is folded or hidden, and open it. |

## Traceability

- Verified by `tests/test_tags_filter.py`, `TC-FILT-01` … `TC-FILT-06`.
- Implemented by `TagsPanel.filter_bar`, `filter_row` and `show_no_match`;
  `DicomViewerApp._setup_toolbar` (which now places the filter in the panel),
  `_match_button` and `_on_matches_changed`; `FileIOMixin._populate_tags`; and
  `_row_text` in `ui/tag_tree.py`.
- Changes [SRS-014](SRS-014-filter-tag-tree.md) AC-014-1 (where the field is)
  and AC-014-11 (cleared on load), [SRS-041](SRS-041-search-across-the-dataset.md)
  AC-041-11 (how nothing matching is said), and
  [SRS-052](SRS-052-tags-panel.md) AC-052-3 (what a heading counts).
- Amended by [SRS-046](SRS-046-validate-the-open-file.md) (R7): a jump to a finding that the filter hides clears the filter and says so under the field, with Restore.

## Also in this change

[SRS-053](SRS-053-fold-tags-panel.md) AC-053-5 now holds across sessions: the
open panel's width is saved (`tags_panel_width`), so a panel folded at 420px
and the application restarted opens 420px wide again rather than at the
default. The splitter alone saved the hidden panel as nothing. Verified by
`TC-FOLD-08`.
