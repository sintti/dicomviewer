# SRS-019 — Parse edited values according to value representation

| Field | Value |
|---|---|
| **ID** | SRS-019 |
| **Category** | Tag editing |
| **Verification method** | Test |
| **Source** | `dicomviewer/core/values.py`, `dicomviewer/ui/tag_edit_dialog.py` |
| **Status** | Implemented with known deviation |

## Requirement

The system shall convert text entered in the edit dialog into a Python value
appropriate to the element's value representation, shall treat the backslash as
the multi-value separator, and shall reject text it cannot convert without
altering the element.

## Rationale

DICOM value representations are typed. Assigning a string where a float is
required produces a file other parsers reject, so the conversion must happen at
the point of entry, where the user can still correct it.

## Precondition

These criteria describe an **editing session**. Under
[SRS-043](SRS-043-viewing-and-editing-modes.md) the application is read-only
unless editing is enabled (*File → Enable Editing*, or
`DICOMVIEWER_EDITING`), and in a read-only session no
value reaches this parsing, because no edit is accepted.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-019-1 | Text is split on the backslash character and each part is stripped of surrounding whitespace. |
| AC-019-2 | For VR DS, FL or FD, each part is converted to a float. |
| AC-019-3 | For VR IS, SL, SS, UL, US, SV or UV, each part is converted to an integer. |
| AC-019-4 | For every other VR, each part is kept as a string. |
| AC-019-5 | For a float VR, a comma is accepted in place of the decimal point and converted, so `1,5` yields 1.5. |
| AC-019-6 | Text yielding one part is assigned as a single scalar value, not as a list. |
| AC-019-7 | Text yielding two or more parts is assigned as a multi-value whose element type is that of the first converted part, or `str` when any part is the `n/a` marker per SRS-020. |
| AC-019-8 | For a numeric VR, empty parts are discarded, so empty text and text consisting only of separators both yield an empty string value. |
| AC-019-9 | For a non-numeric VR, empty parts are retained, so a lone separator yields a two-element multi-value of empty strings rather than an empty string value. |
| AC-019-10 | Text that cannot be converted for the element's VR displays a warning titled "Invalid Value" naming the VR and the conversion error, and the dialog stays open with the element unchanged. |

## Known deviation

The comma-for-decimal-point tolerance of AC-019-5 and the `n/a` tolerance of
SRS-020 are applied only in the DS, FL and FD branch. Entering `n/a` for an
integer VR fails AC-019-3 and is reported per AC-019-10, even though
`_set_element_value` is written to accept the marker for all numeric VRs. See
code review finding Q6.

## Traceability

- Implemented by `parse_edit_str`, `_lenient_float`, `TagEditDialog._on_accept`.
- Constant: `NUMERIC_VRS`.
- Related: SRS-020 (the `n/a` marker), SRS-021 (sequence parsing).
