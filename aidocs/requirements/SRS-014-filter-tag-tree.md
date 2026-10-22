# SRS-014 — Filter the tag tree by substring

| Field | Value |
|---|---|
| **ID** | SRS-014 |
| **Category** | Tag browsing |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/tag_tree.py`, `dicomviewer/app/window.py` |
| **Status** | Implemented |

## Requirement

The system shall provide a filter field in the toolbar that hides every tree row
which neither matches the entered text itself nor stands in an ancestor or
descendant relationship to a matching row, updating as the text is typed.

## Rationale

Datasets routinely contain several hundred elements. Locating one by scrolling
is impractical, and a filter that hid the parents of matches would break the
sequence context a match depends on for meaning.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-014-1 | The tags panel contains a filter field under its heading, with the placeholder "Filter tags" and a clear button (SRS-054; before step 9 it was in the toolbar, after a `" Filter: "` label). |
| AC-014-2 | A row matches when the filter text occurs, case-insensitively, in any of its four columns, or in the search text SRS-041 adds for that row. |
| AC-014-3 | Filtering by a tag fragment such as `0010` shows the matching elements. |
| AC-014-4 | Filtering by a description fragment such as `patient` shows the matching elements. |
| AC-014-5 | Filtering by a value fragment shows the elements holding that value. |
| AC-014-6 | A row with a matching descendant remains visible even when it does not match itself. |
| AC-014-7 | All descendants of a matching row remain visible even when they do not match themselves. |
| AC-014-8 | A matching row is expanded automatically so its matching descendants are reachable. |
| AC-014-9 | Leading and trailing whitespace in the filter text is ignored. |
| AC-014-10 | Clearing the field restores every row to visible. |
| AC-014-11 | Loading a new file keeps the filter field's text and applies it to the new tree once, never to the previous one (SRS-054; before step 9 the field was cleared). |
| AC-014-12 | Rows that a filter has auto-expanded per AC-014-8 are not returned to their previous expansion state when the filter is cleared. |
| AC-014-13 | On a tree of 5,000 rows or more, the filter is applied 150 ms after the last change to the field rather than on every keystroke; on a smaller tree it is applied on every keystroke. Clearing the field is applied at once, and stepping to the next or previous match applies a pending filter first. |
| AC-014-14 | Re-applying the filter after an edit keeps the current match current if it still matches, so stepping continues from it rather than from the first match. (Audit P3 item 24; TC-ROB-07.) |

## Traceability

- Implemented by `DicomTagTree.filter`, `DicomViewerApp._on_filter_changed`, `_apply_filter`. Each row's lower-cased text is stored when the row is built or edited (`ROW_TEXT_ROLE`), so a pass is one substring test per row.
- AC-014-13 (audit P2 item 18) is verified by TC-TREE-25 .. 27.
- `load_file` fills the tree through `_populate_tags`, which applies the field's text to the new tree (SRS-054).
- Extended by [SRS-041](SRS-041-search-across-the-dataset.md), which widens what
  a row is matched against beyond its four displayed columns and adds the match
  count and next/previous stepping. The hiding behaviour specified here is
  unchanged: SRS-041 steps through the rows this filter leaves visible.
- Limitation: the filter re-walks the entire tree on every keystroke. See code review finding P4. SRS-041 adds one stored-string test per row to that walk and keeps the stored string case-folded so the walk does not fold it; measured at about 7 ms per keystroke on a 3000-element dataset.
- The filter is re-applied after a tag edit, so rows created by an SQ edit are tested against an active filter and an edited value is re-tested against it. This was a documented limitation (L-SRS-014/017) until that finding was fixed; see SRS-017.
