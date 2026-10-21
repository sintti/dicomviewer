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

## Pending amendment

[SRS-046](SRS-046-validate-the-open-file.md) adds a third tab, Validation, after
these two. When it is implemented, AC-033-1 becomes three tabs in the order
Image, Sector Analysis, Validation, and AC-033-6 covers all three. The automatic
choice in AC-033-2 and AC-033-3 is unchanged: it never selects Validation
(AC-044-11). Until then the criteria above stand as written.
