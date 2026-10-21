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
| AC-014-1 | The toolbar contains a filter field preceded by the label `" Filter: "`, with a leading and a trailing space, with the placeholder "Tag, name, or value…" and a clear button. |
| AC-014-2 | A row matches when the filter text occurs, case-insensitively, in any of its four columns, or in the search text SRS-041 adds for that row. |
| AC-014-3 | Filtering by a tag fragment such as `0010` shows the matching elements. |
| AC-014-4 | Filtering by a description fragment such as `patient` shows the matching elements. |
| AC-014-5 | Filtering by a value fragment shows the elements holding that value. |
| AC-014-6 | A row with a matching descendant remains visible even when it does not match itself. |
| AC-014-7 | All descendants of a matching row remain visible even when they do not match themselves. |
| AC-014-8 | A matching row is expanded automatically so its matching descendants are reachable. |
| AC-014-9 | Leading and trailing whitespace in the filter text is ignored. |
| AC-014-10 | Clearing the field restores every row to visible. |
| AC-014-11 | Loading a new file clears the filter field without re-running the filter on the previous tree. |
| AC-014-12 | Rows that a filter has auto-expanded per AC-014-8 are not returned to their previous expansion state when the filter is cleared. |
| AC-014-13 | The filter is applied once typing in the field pauses for 150 ms, not on every keystroke. Stepping through matches (Return, next, previous; SRS-041) applies a filter still waiting first, and the step controls stay enabled while one waits. |
| AC-014-14 | A filter equal to the one applied, such as the same text with a trailing space, is not run again. When typing extends the applied filter, only the rows that matched it are tested again, with the same result as a fresh filter. |

## Traceability

- Implemented by `DicomTagTree.filter`, `DicomViewerApp._on_filter_changed`, `_apply_filter` and `_flush_filter`.
- The field is cleared with signals blocked during `load_file`.
- Extended by [SRS-041](SRS-041-search-across-the-dataset.md), which widens what
  a row is matched against beyond its four displayed columns and adds the match
  count and next/previous stepping. The hiding behaviour specified here is
  unchanged: SRS-041 steps through the rows this filter leaves visible.
- Each filter still walks the entire tree to set every row's visibility (code review finding P4). SRS-041 adds one stored-string test per row to that walk and keeps the stored string case-folded so the walk does not fold it; measured at about 7 ms on a 3000-element dataset. Audit P2 item 18 stopped the walk running on every keystroke (AC-014-13) and limits the string tests to the previous matches when a query is extended (AC-014-14). On a 25,000-row dataset a walk takes about 110 ms from scratch and about 65 ms narrowed. Verified by TC-SEARCH-30 .. 33.
- The filter is re-applied after a tag edit, so rows created by an SQ edit are tested against an active filter and an edited value is re-tested against it. This was a documented limitation (L-SRS-014/017) until that finding was fixed; see SRS-017.
