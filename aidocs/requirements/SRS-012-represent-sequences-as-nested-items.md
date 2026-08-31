# SRS-012 — Represent sequences as nested tree items

| Field | Value |
|---|---|
| **ID** | SRS-012 |
| **Category** | Tag browsing |
| **Verification method** | Test |
| **Source** | `main.py:335-344`, `main.py:346-347` |
| **Status** | Implemented |

## Requirement

The system shall expose the contents of sequence elements as nested rows, with
one intermediate row per sequence item and the item's own elements beneath it,
to arbitrary nesting depth.

## Rationale

Structured reports, measurement sequences and the Topcon private data this
viewer targets all carry their payload inside nested sequences. A browser that
stops at the top level cannot show them.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-012-1 | An element with VR SQ and at least one item is expandable. |
| AC-012-2 | Each item of a sequence produces one child row whose Tag column reads `Item i`, numbered from 0. |
| AC-012-3 | The `Item i` rows carry no VR, description or value text, and are drawn in the palette's mid colour to distinguish them from element rows. |
| AC-012-4 | The elements of each sequence item appear as children of that item's row, formatted per SRS-010 and SRS-011. |
| AC-012-5 | Sequences nested inside sequence items are themselves expanded by the same rules, to arbitrary depth. |
| AC-012-6 | An SQ element with no items is not expandable. |
| AC-012-7 | On loading a file, top-level rows are expanded, so each sequence's `Item i` rows are visible; the `Item i` rows themselves remain collapsed. |

## Traceability

- Implemented by the recursive branch of `DicomTagTree.populate`.
- `Item i` rows deliberately carry no `DataElement`, which is what makes them non-editable per SRS-017, AC-017-8.
- Limitation: population is eager and recursive, so very deep or very large sequences are built in full at load time. See code review finding P4.
