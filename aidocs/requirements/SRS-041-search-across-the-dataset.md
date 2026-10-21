# SRS-041 — Search across the dataset

| Field | Value |
|---|---|
| **ID** | SRS-041 |
| **Category** | Tag browsing |
| **Verification method** | Test |
| **Source** | `dicomviewer/core/search.py`, `dicomviewer/ui/tag_tree.py`, `dicomviewer/app/window.py` |
| **Status** | Implemented |

## Requirement

The system shall match a filter query against the full stored value of every
element and against a text reading of binary element contents, in addition to
the four displayed columns, and shall report how many rows match and allow the
user to step through them in document order.

## Rationale

SRS-014 already matches a query against all four columns, so a value search of
a kind exists. It has two blind spots, and both fall exactly where this product
claims its ground.

The first is truncation. `format_value` caps a displayed value at
`MAX_VALUE_LENGTH`, and a filter matching the displayed text cannot see past
the cap. The second, and the one that matters more, is binary content: a
binary or UN element displays as `[Binary: N bytes]`, so nothing inside it can
be found at all. A private UN block is precisely where a vendor stores what
someone goes looking for — the Topcon sector payloads this viewer already reads
are JSON inside `(3F93,1023)` — which made "where is this patient ID actually
stored?" the one question the filter could not answer.

Stepping through matches is the other half. A filter that hides non-matching
rows answers "which rows match" by elimination, but a reader who wants the
third of eleven matches has to find it by eye. A count and next/previous turn
the filter into the jump that a header inspector is for.

**Deliberately excluded:** regular expressions, field-scoped queries
(`PatientName:Doe`), and search across files. The first two are a query
language, which is a bigger feature than the gap being closed here and should
follow evidence that substring search is insufficient. The third belongs with
feature idea 14, which is what would make a file set navigable in the first
place.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-041-1 | A query matches an element whose stored value contains it beyond the point at which the displayed value is truncated. |
| AC-041-2 | A query matches text held inside a binary or UN element, whether that element's value is `bytes` or, following finding S3, a `str`. The row continues to *display* its byte-count caption. |
| AC-041-3 | Pixel Data `(7FE0,0010)` is never read for search, whatever its size, and a sequence element contributes no search text of its own; each item's elements are rows in their own right and are searched as those. |
| AC-041-4 | A binary value larger than the decode limit is not read at all. Text is taken from binary content as runs of at least `MIN_PRINTABLE_RUN` printable characters, and a query cannot match across the gap between two runs. A value that is valid UTF-8 is read as UTF-8; one that is not, but whose bytes are nearly all (`TEXT_FRACTION`) printable single-byte text, is read as latin-1; any other value is binary, and only its printable ASCII runs are kept. |
| AC-041-5 | An element that raises on value access yields no search text and does not raise; the remaining rows keep their own matches. |
| AC-041-6 | Search text is retained on a row only when it differs from the displayed value, and is retained already case-folded. |
| AC-041-7 | The match set contains the rows that match in their own right, in document order. An ancestor kept visible only for a descendant's context is not a match. |
| AC-041-8 | Next and previous step through the match set and wrap at each end. From a fresh query, next selects the first match and previous the last. Stepping makes the match the current row. |
| AC-041-9 | A query matching nothing, and an empty query, leave nothing to step through; next and previous then do nothing and report that they did nothing. |
| AC-041-10 | Repopulating the tree discards the match set, so it never outlives the rows it names, and the new state is reported. |
| AC-041-11 | The match count is shown beside the filter field: the total while no match is current, the 1-based position and total once one is, and an explicit statement when nothing matches. The step controls are enabled only when there is something to step to. |
| AC-041-12 | The platform's standard Find sequence moves focus to the filter field and selects what it holds; the standard find-next and find-previous sequences step the match set; and Return in the filter field steps to the next match. |
| AC-041-13 | Editing an element's value refreshes that row's search text along with its displayed value, so the row stops matching what it previously held; a value edited down to one the columns already carry retains no search text at all. |

## Traceability

- Verified by `tests/test_search.py`, `TC-SEARCH-01` … `TC-SEARCH-25`, each
  citing the acceptance criterion it covers. As with SRS-039 and SRS-040 these
  IDs are not in [`../TEST_CASES.md`](../TEST_CASES.md), which is closed at
  Round 3 against commit `e10dfd5`; the cases live with the tests.
- Extracted by `dicomviewer.core.search.search_text`, which is pure and holds
  the decode limit, the printable-run heuristic and the exclusions.
- Matched by `DicomTagTree.filter`, which reads the per-row text stored under
  `SEARCH_ROLE` alongside the four columns.
- Stepped by `DicomTagTree.next_match` / `previous_match`, reported by
  `matches_changed` and rendered by `DicomViewerApp._on_matches_changed`.
- Kept current by `DicomTagTree.refresh_row`, which the edit path in
  `DicomViewerApp._on_edit_requested` calls in place of setting the Value
  column directly, so the display text and the search text cannot drift apart.

## Notes

Search text is stored lower-cased and only when it differs from the displayed
value. Both are consequences of SRS-014's filter re-walking the whole tree on
every keystroke (code review finding P4): case-folding a multi-kilobyte value
per row per keystroke would be the dominant cost, and duplicating every short
value the columns already carry would roughly double the tree's share of a
large dataset for no gain. Measured on a 3000-element dataset carrying forty
five-kilobyte binary blobs, a keystroke costs about 7 ms.

The binary reading is the heuristic `strings` uses, for the same reason: text
embedded in binary content is worth finding and the bytes around it are not.
Runs are newline-joined rather than concatenated so a query cannot match across
material that is not adjacent in the data. UTF-8 is tried first. Latin-1 is
the fallback only for values that are nearly all printable single-byte text,
such as a private text element in ISO_IR 100 that was read as UN. Every other
non-UTF-8 value is binary, and only its printable ASCII runs are kept.

Audit P2 item 19 changed this. Latin-1 used to be the fallback for every
value, but three random bytes in four are printable latin-1, so the run filter
did not discard binary content: it kept most of it as noise that short queries
matched by coincidence. The runs were also found one character at a time in
Python, on the UI thread, while the tree was being built. They are now found
by a compiled regular expression. On random binary that keeps about a ninth
of the text and is about five times faster, and on a UTF-8 JSON payload it is
about fourteen times faster. Building a tree with 5,000 two-kilobyte private
blobs fell from 2.1 s to 0.8 s. UTF-8 text embedded in otherwise binary
content loses its non-ASCII characters at the edges of a run, as it did when
latin-1 turned them into mojibake. Verified by TC-SEARCH-26 .. 29.

This requirement is feature idea 15 from [`../FEATURE_IDEAS.md`](../FEATURE_IDEAS.md).
Its "lookup by tag number or keyword" bullet needed no new mechanism: SRS-014
already matches the Tag and Description columns, so `0010,0010` and
`PatientName` were already queries. What they lacked, and now have, is the jump.
