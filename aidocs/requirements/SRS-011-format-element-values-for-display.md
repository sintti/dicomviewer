# SRS-011 — Format element values for display

| Field | Value |
|---|---|
| **ID** | SRS-011 |
| **Category** | Tag browsing |
| **Verification method** | Test |
| **Source** | `main.py:59-88`, `main.py:39-40` |
| **Status** | Implemented |

## Requirement

The system shall render each element's value as a bounded, human-readable string,
substituting a size or count summary for values that are binary or structural
rather than textual.

## Rationale

Pixel data and other binary elements are megabytes long and meaningless as text;
rendering them literally would make the tree unusable and consume unbounded
memory. The user still needs to know they are present and how large they are.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-011-1 | Element `(7FE0,0010)` Pixel Data displays as `[Pixel Data: N bytes]`, where N is the byte length with thousands separators. |
| AC-011-2 | An element whose VR is one of OB, OW, OD, OF, OL, OV or UN displays as `[Binary: N bytes]` with thousands separators. |
| AC-011-3 | An element whose VR is SQ displays as `[Sequence: N item]` for one item and `[Sequence: N items]` otherwise. |
| AC-011-4 | Any other element displays the string form of its value. |
| AC-011-5 | A displayed value longer than 200 characters is truncated to 200 characters followed by a horizontal-ellipsis character. |
| AC-011-6 | A Pixel Data or binary-VR element whose length cannot be determined reports a size of 0 rather than raising. The item count of an SQ element is not guarded in the same way; a sequence whose length raises propagates the error to the caller, which SRS-013 handles. |
| AC-011-7 | An element whose value cannot be converted to a string displays `<unreadable>` rather than raising. |

## Traceability

- Implemented by `format_value`.
- Constants: `MAX_VALUE_LENGTH = 200`, `BINARY_VRS`.
- Also used to refresh the Value column after an edit, per SRS-017.
