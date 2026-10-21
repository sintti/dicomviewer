# SRS-021 — Edit sequence elements as DICOM JSON

| Field | Value |
|---|---|
| **ID** | SRS-021 |
| **Category** | Tag editing |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/tag_edit_dialog.py`, `dicomviewer/app/file_io.py` |
| **Status** | Implemented with known deviation |

## Requirement

The system shall present a sequence element's items as an editable DICOM JSON
array, shall reconstruct the sequence from the edited JSON on confirmation, and
shall rebuild that row's children to match the new structure.

## Rationale

A sequence has no single scalar value to edit. DICOM JSON is the standard
textual encoding of a dataset, so it lets the user restructure items, add them or
remove them in one operation without a bespoke structural editor.

## Precondition

These criteria describe an **editing session**. Under
[SRS-043](SRS-043-viewing-and-editing-modes.md) the application is read-only
unless editing is enabled (*File → Enable Editing*, or
`DICOMVIEWER_EDITING`), and in a read-only session the
sequence editor is never opened.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-021-1 | Double-clicking an SQ element opens a dialog containing a multi-line text area, at least 320 pixels tall, in the font requested for code display. |
| AC-021-2 | The text area is pre-filled with a JSON array holding one object per sequence item, in DICOM JSON form, indented by two spaces. |
| AC-021-3 | A sequence that cannot be serialised pre-fills the text area with a comment line naming the error, instead of failing to open. |
| AC-021-4 | Confirming valid JSON replaces the element's value with a sequence built from the array, one dataset per array entry. |
| AC-021-5 | Confirming JSON whose top-level value is not an array displays a warning titled "Invalid JSON" and the dialog stays open with the element unchanged. |
| AC-021-6 | Confirming text that is not valid JSON, or whose entries are not valid DICOM JSON datasets, displays the same warning and leaves the element unchanged. |
| AC-021-7 | After a confirmed edit the row's Value column shows the new item count per SRS-011. |
| AC-021-8 | After a confirmed edit the row's existing child rows are discarded and rebuilt from the new sequence, and the row is left expanded. |

## Known deviation

The code font of AC-021-1 is requested as the family "Menlo", which exists only
on macOS. On the Windows build the request falls back silently to the default
proportional interface font, so the JSON is not displayed monospaced. This is
the same defect recorded in SRS-010 and code review finding Q3, at a different
call site.

## Traceability

- Implemented by the SQ branches of `TagEditDialog._setup_ui` and `TagEditDialog._on_accept`, and by `DicomViewerApp._on_edit_requested`.
- Serialisation uses `Dataset.to_json`; reconstruction uses `pydicom.Dataset.from_json` and `pydicom.Sequence`.
