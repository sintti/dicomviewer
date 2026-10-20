# SRS-020 — Accept the "n/a" marker in numeric elements

| Field | Value |
|---|---|
| **ID** | SRS-020 |
| **Category** | Tag editing, Device compatibility |
| **Verification method** | Test |
| **Source** | `dicomviewer/core/values.py` |
| **Status** | Implemented |

## Requirement

The system shall accept the literal marker `n/a` as the value of a numeric
element, bypassing the strict numeric validation that would otherwise reject it,
so that files in which a device records a missing measurement this way can be
edited and written back.

## Rationale

Acquisition devices in this domain write `n/a` into numeric private tags to
denote a measurement that was not obtained. A viewer that refused the marker
could not round-trip such a file: it would have to either fail the edit or
silently replace a "missing" marker with a number, which would misrepresent the
measurement.

## Precondition

These criteria describe an **editing session**. Under
[SRS-043](SRS-043-viewing-and-editing-modes.md) the application is read-only
unless editing is enabled (*File → Enable Editing*, or
`DICOMVIEWER_EDITING`), and in a read-only session no
value reaches this parsing, because no edit is accepted.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-020-1 | The marker is recognised case-insensitively and ignoring surrounding whitespace, so `n/a`, `N/A` and ` N/a ` are all accepted. |
| AC-020-2 | Entering the marker for a DS or IS element assigns the string `n/a` rather than raising a conversion error. For a VR stored as a binary number (FL, FD, US, SS, UL, SL, UV, SV) the marker is refused per SRS-019 AC-019-10, naming the VR, because it cannot be encoded and would make every later save fail. |
| AC-020-3 | A multi-value entry mixing numbers and the marker is assigned with a string element type, so both survive. |
| AC-020-4 | Assignment of a value containing the marker to a DS or IS element bypasses pydicom's value validation. |
| AC-020-5 | An assignment that contains no marker uses the normal validated assignment path. |
| AC-020-6 | A sector value entered as `n/a` is accepted and written into the sector JSON as the marker rather than a number. |
| AC-020-7 | A sector total read as the marker is displayed as `Total: n/a` rather than formatted as a number. |

## Known constraint

Validation is bypassed by assigning to pydicom's private `DataElement._value`
attribute. This is not a supported interface and may break on a pydicom upgrade,
and the resulting file is not conformant, since `n/a` is not a legal decimal
string. See code review finding Q2.

## Traceability

- Implemented by `_is_na`, `_has_na`, `_parse_sector_value`, `_set_element_value`, and `_parse_number` under `parse_edit_str`.
- Constants: `NA_VALUE = "n/a"`, `TEXT_NUMERIC_VRS`.
- Related: SRS-019 (VR parsing, and its integer-VR gap), SRS-032 (sector editing).
