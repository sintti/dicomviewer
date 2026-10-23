# SRS-070 — Export the tags as CSV or DICOM JSON, and the sector values as CSV

| Field | Value |
|---|---|
| **ID** | SRS-070 |
| **Category** | Export |
| **Verification method** | Test |
| **Source** | `dicomviewer/core/tag_export.py`, `dicomviewer/app/export.py`, `dicomviewer/ui/tag_tree.py` |
| **Status** | Implemented |

## Requirement

The system shall write the open dataset's elements to a CSV file or to a
DICOM JSON file, limited to what the tags panel's filter shows, and the
values of its sector wheels to a CSV file; shall offer each only when the
open file has something for it; and shall hold to SRS-045's rules for every
export: never over the open DICOM file, never a partial file, and no value
in the log.

## Rationale

The second half of feature idea 10 (improvements backlog R3). SRS-045 took
the PDF and the frames out of the file; this takes out the tags and the
numbers. A reader comparing an export with a vendor's specification, or
sending a colleague "what this file says", wants the elements in a
spreadsheet. Sector values feed downstream analysis, which is done in a
spreadsheet or a script, not in this viewer.

**"Export what I am looking at."** FEATURE_IDEAS item 10 asks for the
export to respect the active tag filter. So the export writes the elements
whose rows the filter leaves showing, and a sequence when its own row shows,
with only the items that hold a row that shows. A cleared filter writes the
whole dataset. The status bar says "(filtered)" when the filter applied, so
an export of twelve elements is not mistaken for the file.

**CSV.** One row per element, in document order, sequences included and
followed by their items' elements. Columns: *Location* (the tag, and for an
element inside a sequence the path to it, `(0008,1032)[0] > (0008,0100)`, as
SRS-046 writes locations), *Tag*, *Name* (the dictionary name), *VR* and
*Value*. Values are written in full, not cut at the panel's 200 characters,
with multiple values joined by `\` as DICOM stores them. Binary values and
Pixel Data are described as the panel describes them (`[Pixel Data: N
bytes]`); a spreadsheet cannot use the bytes, and the JSON export carries
them. The file is UTF-8 with a byte-order mark, so a spreadsheet on any
platform reads `Ä` and `µ` as they are.

**Values that a spreadsheet would run.** The values come from the file, and
a cell that starts with `=`, `+`, `@`, a tab or a carriage return is taken
for a formula by Excel and LibreOffice. One like `=HYPERLINK(…)` from a
crafted file would run when the export is opened. Such a cell is written
with a leading apostrophe, which spreadsheets read as "this is text". A
leading `-` gets one too, unless the whole value is a number: `-1.5` is a
negative decimal and is left alone.

**DICOM JSON.** The DICOM JSON Model of PS3.18 F.2, as the idea asks: "an
interoperable format costs no more than an ad-hoc one". Binary values are
written inline, base64, as `InlineBinary`, so the JSON is the whole dataset
(under the filter) and reads back with any DICOM JSON reader, pydicom's
`Dataset.from_json` among them. An element pydicom cannot encode is left out
and counted, and the status bar says how many; one bad element must not cost
the export, as it must not cost the tree (SRS-013).

**Sector values.** One row per sector and one for each Total, for each wheel
the file carries (RNFL-12, Macula-6): *Layout*, *Sector* (the label the wheel
shows), *Key* (the payload key) and *Value* in µm, with `n/a` written as
stored. The values are read from the dataset as it now is, so an export
after an edit carries the edit. No patient identifier is written; the file's
name, which the user chose, is the export's.

**Deliberately excluded:** XML (PS3.19 Native DICOM Model), BulkDataURI
references in the JSON, exporting several files at once (that is feature
idea 8), and the validation findings (they come with the validation panel).

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-070-1 | The File menu carries **Export Tags as CSV…**, **Export Tags as DICOM JSON…** and **Export Sector Values as CSV…** in both an editing and a read-only session. The tag exports are enabled when a DICOM dataset is open; the sector export when the dataset carries an RNFL-12 or Macula-6 wheel (SRS-030, SRS-031). With no file open none is enabled. |
| AC-070-2 | The tag CSV has the header *Location, Tag, Name, VR, Value* and one row per element in document order, each sequence followed by its items' elements with their locations. Values are written in full, multiple values joined by `\`; binary values and Pixel Data are described by size, as the tags panel shows them. The file is UTF-8 with a byte-order mark. |
| AC-070-3 | A CSV cell whose text starts with `=`, `+`, `@`, a tab or a carriage return, or with `-` and is not a number, is written with a leading apostrophe. Every other cell is written as it is. |
| AC-070-4 | The JSON export follows the DICOM JSON Model of PS3.18 F.2: keys of eight upper-case hex digits, each with `vr` and its `Value`, `InlineBinary` or `Alphabetic` name, sequences as arrays of item objects. It reads back with pydicom's `Dataset.from_json`. An element that cannot be encoded is left out and counted, and the count is shown. |
| AC-070-5 | With a filter applied in the tags panel, both tag exports write only the elements whose rows show, sequences with only the items that hold one; the status bar says the export was filtered. With no filter, every element is written. |
| AC-070-6 | The sector CSV has the header *Layout, Sector, Key, Value*, one row per sector and one per Total for each wheel the dataset carries, values in µm or `n/a`, read from the dataset as it is at the time of the export. |
| AC-070-7 | Each command offers, in the DICOM file's folder, `<name>_tags.csv`, `<name>.json` or `<name>_sectors.csv`, where `<name>` is the DICOM file's name without its extension. A cancelled dialog writes nothing. |
| AC-070-8 | AC-045-10 to 13 hold for these exports: the open DICOM file is refused as a target, each file is written through a temporary file and moved into place, a failure is reported and leaves nothing behind, and the dataset and its unsaved-changes state are not changed. |
| AC-070-9 | A completed export is logged with what was written (the kind and the number of elements, or the wheels) and where, and never an element value; it is confirmed in the status bar. |

## Traceability

- Verified by `tests/test_tag_export.py`, `TC-TEX-01` … `TC-TEX-10` with
  lettered variants, each citing the criterion it covers. As with the other
  post-Round-3 requirements these IDs are not in
  [`../TEST_CASES.md`](../TEST_CASES.md), which is closed.
- The files: `dicomviewer.core.tag_export` (`tags_csv`, `tags_json`,
  `sectors_csv`), free of Qt.
- What the filter shows: `DicomTagTree.shown_elements`.
- The commands and their enabling: `dicomviewer.app.export.ExportMixin`,
  beside SRS-045's three, enabled after each load and each edit by
  `_update_export_actions`. The write is SRS-045's `write_bytes_atomically`.
- Amended by [SRS-073](SRS-073-private-dictionary.md): a private element's Name is its private dictionary name.
- Amended by [SRS-078](SRS-078-tag-differences.md): the CSV writer (`csv_bytes`) takes lines before the header, and the tag differences export is written with it.

## Notes

This requirement completes feature idea 10 from
[`../FEATURE_IDEAS.md`](../FEATURE_IDEAS.md); SRS-045 is its first half.
