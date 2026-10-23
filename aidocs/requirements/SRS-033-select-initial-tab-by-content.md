# SRS-033 — Select the initial right-hand tab by content

| Field | Value |
|---|---|
| **ID** | SRS-033 |
| **Category** | Sector analysis |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/file_io.py`, `dicomviewer/app/window.py` |
| **Status** | Implemented |

## Requirement

The system shall present the image and the sector analysis in two tabs, and on
loading a file shall raise the Sector Analysis tab when sector data was detected
and the Image tab otherwise.

## Rationale

For an OCT report the sectors are the point of the file, and for everything else
the image is. Selecting the tab from the file's content removes a manual step on
every open.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-033-1 | The right-hand panel presents exactly two tabs, labelled "Image" and "Sector Analysis", in that order. |
| AC-033-2 | Loading a file in which either wheel found data raises the Sector Analysis tab. |
| AC-033-3 | Loading a file in which neither wheel found data raises the Image tab. |
| AC-033-4 | Sector detection reports found when either the RNFL-12 or the Macula-6 wheel was populated, not only when both were. |
| AC-033-5 | The user may switch tabs at any time; the automatic selection applies only at load. |
| AC-033-6 | Both tabs remain present and selectable regardless of what the file contains. |

## Traceability

- Implemented by `DicomViewerApp._setup_ui` and the tab-selection line of `DicomViewerApp.load_file`, driven by the boolean returned from `SectorPanel.load_dataset`.
- Related: SRS-030, SRS-031 (detection), SRS-023 (image rendering).

## Notes

[SRS-082](SRS-082-sector-analysis-topcon-only.md) amends AC-033-6: the
Sector Analysis tab is present only for a file with Topcon Maestro's sector
data, and hidden otherwise; the Image tab is always there.

SRS-046 once planned a third tab here, Validation. Its findings went to the
bottom panel instead ([SRS-074](SRS-074-bottom-panel.md), improvements backlog
R7), so the criteria above stand as written and the automatic choice still
chooses only between Image and Sector Analysis.
