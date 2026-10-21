# SRS-031 — Detect and display Macula-6 sector data

| Field | Value |
|---|---|
| **ID** | SRS-031 |
| **Category** | Sector analysis |
| **Verification method** | Test |
| **Source** | `dicomviewer/sectors/detection.py`, `dicomviewer/sectors/widgets.py`, `dicomviewer/sectors/panel.py` |
| **Status** | Implemented |

## Requirement

The system shall search the loaded dataset for Topcon Macula6 sector data held
as JSON within private sequence `(3F93,101F)`, and shall display the six sector
values on a wheel with a central fovea circle carrying the total.

## Rationale

Macular ganglion cell measurements are reported in six sectors around a central
fovea. As with the RNFL wheel, the spatial arrangement is what makes the numbers
interpretable.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-031-1 | Items of sequence `(3F93,101F)` are examined for one whose JSON contains all six keys `S`, `NS`, `NI`, `I`, `TI`, `TS`; item index 2 is examined first, then the remaining items in order. |
| AC-031-2 | The JSON payload is read from `(3F93,1023)` and accepted whether it is stored as text or as bytes, including bytes padded to even length with a trailing NUL. |
| AC-031-3 | The six sectors are drawn as 60-degree segments, with S centred at twelve o'clock and the remainder proceeding clockwise in the key order of AC-031-1. |
| AC-031-4 | Sectors holding a value are drawn in the filled colour and sectors without one in the empty colour. |
| AC-031-5 | Each sector displays its numeric value to one decimal place, and `n/a` where the marker is recorded. |
| AC-031-6 | A central fovea circle is drawn at one fifth of the wheel radius, with a floor of 6 pixels, and is excluded from the sectors. |
| AC-031-7 | A `Total` key, when present, is displayed inside the fovea circle rounded to a whole number, or as `n/a` where the marker is recorded. |
| AC-031-8 | The caption shows the layer name from `(3F93,1021)`, defaulting to `Macula6` when it is absent, followed by `  ·  Total: N µm` using a micro sign U+00B5, or `  ·  Total: n/a` for the marker. |
| AC-031-9 | An item whose JSON is unparseable, or whose values cannot be converted, is skipped and the search continues with the next item. |
| AC-031-10 | When no matching item is found, the wheel is drawn empty with no caption and no error. |
| AC-031-11 | Loading a different file clears the wheel, its total and its caption before the new dataset is examined. |

## Traceability

- Implemented by `detect_macula` (returning `SectorData`), `Macula6Widget`, `SectorWheel`, `SectorPanel.load_dataset`.
- Value parsing via `parse_sector_value`, per SRS-020.
- Related: SRS-032 (editing), SRS-033 (tab selection).
