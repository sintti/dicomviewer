# SRS-018 — Prevent editing of binary and pixel data elements

| Field | Value |
|---|---|
| **ID** | SRS-018 |
| **Category** | Tag editing, Data safety |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/tag_tree.py`, `dicomviewer/ui/tag_edit_dialog.py` |
| **Status** | Implemented |

## Requirement

The system shall not permit the user to modify Pixel Data or any element whose
value representation is binary, and shall state that the data is not editable if
such an element is inspected.

## Rationale

Binary payloads have no meaningful text representation, and a text round-trip
would corrupt them. Blocking the operation is safer than offering an edit that
cannot preserve the data.

## Precondition

These criteria describe an **editing session**. Under
[SRS-043](SRS-043-viewing-and-editing-modes.md) the application is read-only
unless editing is enabled (*File → Enable Editing*, or
`DICOMVIEWER_EDITING`), and in a read-only session no
element is editable, so what is specified here is the narrower refusal that
still applies when editing is on.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-018-1 | Double-clicking element `(7FE0,0010)` Pixel Data does not open an editing dialog. |
| AC-018-2 | Double-clicking an element whose VR is OB, OW, OD, OF, OL, OV or UN does not open an editing dialog. |
| AC-018-3 | If such an element is presented in the edit dialog by another path, the dialog shows the text `Binary data (N bytes) — not editable` in grey, with an em dash and the byte count formatted with thousands separators and provides no edit field. |
| AC-018-4 | In that case the dialog's OK button is disabled, so no value can be committed. |
| AC-018-5 | Blocking an edit produces no error message and no further action; the row is selected by the preceding mouse press as for any other row. |

## Traceability

- Implemented by the guard in `DicomTagTree._on_double_click` and the binary branch of `TagEditDialog._setup_ui`.
- Constant: `BINARY_VRS = {"OB", "OW", "OD", "OF", "OL", "OV", "UN"}`.
- Amended by [SRS-076](SRS-076-raw-element-inspector.md): the double-click AC-018-5 lets pass now opens the element's bytes in the Bytes tab, in either session mode; it still never opens an edit dialog, and the row menu's Edit Value… is disabled for these elements.
