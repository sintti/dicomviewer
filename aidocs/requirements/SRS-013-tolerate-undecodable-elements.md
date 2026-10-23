# SRS-013 — Continue rendering when an element cannot be decoded

| Field | Value |
|---|---|
| **ID** | SRS-013 |
| **Category** | Tag browsing, Robustness |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/tag_tree.py` |
| **Status** | Implemented |

## Requirement

The system shall render the tag tree element by element, so that an element that
cannot be retrieved or decoded is reported in place as an error row while all
remaining elements of the dataset are still displayed.

## Rationale

A single malformed element, such as a decimal string written with a comma
decimal separator, would abort a whole-dataset iteration. Diagnosing exactly
that kind of defect is a principal use of this viewer, so the malformed element
must not hide the rest of the file.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-013-1 | An element that raises when retrieved from the dataset produces a row showing its tag, a VR of `??`, a description of `<decode error>`, and a Value of `<unreadable: reason>`. |
| AC-013-2 | The Value text of such a row is drawn in red. |
| AC-013-3 | An element that is retrievable but raises while its tag, VR, description or value is being formatted produces a row with `<decode error>` as its description and `<unreadable: reason>` as its value. |
| AC-013-4 | In both cases every other element in the dataset is still rendered. |
| AC-013-5 | A dataset containing a DS element whose text uses a comma decimal separator renders completely, with the offending element shown as an error row and all others normal. |
| AC-013-6 | An SQ element whose item collection cannot be inspected is rendered as a non-expandable row rather than aborting the tree. |

## Traceability

- Implemented by the per-element try/except blocks in `DicomTagTree.populate`.
- Related: SRS-006 (lenient file reading), SRS-020 (the `n/a` marker workaround for the same class of device defect).
- Amended by [SRS-076](SRS-076-raw-element-inspector.md): an element that could not be decoded can be opened in the Bytes tab, which shows the bytes it was read with.
