# SRS-030 — Detect and display RNFL-12 sector data

| Field | Value |
|---|---|
| **ID** | SRS-030 |
| **Category** | Sector analysis |
| **Verification method** | Test |
| **Source** | `dicomviewer/sectors/panel.py`, `dicomviewer/sectors/detection.py`, `dicomviewer/sectors/widgets.py` |
| **Status** | Implemented |

## Requirement

The system shall search the loaded dataset for Topcon TSNIT/RNFL sector data
held as JSON within private sequence `(3F93,101F)`, and shall display the twelve
sector values on a clock-face wheel oriented clockwise from the twelve o'clock
position.

## Rationale

Retinal nerve fibre layer thickness is reported per clock hour, and its spatial
arrangement is the information. A twelve-row table of numbers does not convey
which part of the disc is thinning; the wheel does.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-030-1 | Items of sequence `(3F93,101F)` are examined in order for one whose `(3F93,1020)` is `TSNIT` and whose `(3F93,1021)` is `RNFL`. |
| AC-030-2 | The JSON payload is read from `(3F93,1023)` and accepted whether it is stored as text or as bytes, including bytes padded to even length with a trailing NUL. |
| AC-030-3 | An item is used only if its JSON contains all twelve keys `12_S`, `12_SN`, `12_NS`, `12_N`, `12_NI`, `12_IN`, `12_I`, `12_IT`, `12_TI`, `12_T`, `12_TS`, `12_ST`. |
| AC-030-4 | Sector values are ordered clockwise from twelve o'clock in the key order of AC-030-3 and labelled with the key names stripped of the `12_` prefix. |
| AC-030-5 | Sector 0 is centred on the twelve o'clock position and each sector spans 30 degrees, with boundaries falling on the half hours. |
| AC-030-6 | Sectors holding a value are drawn in the filled colour and sectors without one in the empty colour. |
| AC-030-7 | Each sector displays its numeric value rounded to a whole number, and `n/a` where the marker is recorded. Sector labels and values are drawn only when the wheel radius is at least 30 pixels; below a radius of 10 pixels nothing but the title is drawn. |
| AC-030-8 | A `Total` key, when present, is appended to the caption as `  ·  Total: N µm` using a micro sign U+00B5, or as `  ·  Total: n/a` for the marker. |
| AC-030-9 | An item whose JSON is unparseable, or whose values cannot be converted, is skipped and the search continues with the next item. |
| AC-030-10 | When no matching item is found, the wheel is drawn empty with no caption and no error. |
| AC-030-11 | Loading a different file clears the wheel, its total and its caption before the new dataset is examined. |
| AC-030-12 | The (3F93,1020) and (3F93,1021) markers are recognised whether they are read as text or, for a private element read without its dictionary, as UN bytes (trailing NUL and spaces ignored). (Audit P3 item 24; TC-ROB-05.) |

## Traceability

- Implemented by `detect_rnfl` (returning `SectorData`), `RNFL12Widget`, `SectorWheel`, `SectorPanel.load_dataset`.
- Value parsing via `parse_sector_value`, per SRS-020.
- Related: SRS-032 (editing), SRS-033 (tab selection).
