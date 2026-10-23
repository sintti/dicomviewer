# SRS-082 — Show Sector Analysis only for Topcon Maestro sector data

| Field | Value |
|---|---|
| **ID** | SRS-082 |
| **Category** | Sector analysis |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/file_io.py`, `dicomviewer/app/slot.py`, `dicomviewer/sectors/readouts.py`, `dicomviewer/sectors/panel.py`, `dicomviewer/sectors/layouts.py`, `dicomviewer/data/sectors/layouts.json` |
| **Status** | Implemented |

## Requirement

The system shall show the Sector Analysis tab only for a file holding Topcon
Maestro's sector values as JSON in its private data, the RNFL-12 or Macula-6
payload of SRS-030 and SRS-031, and shall show no sector analysis for any
other file.

## Rationale

Erkka, 2026-10-23: "Sector analysis should be shown only for the specific
Topcon Maestro Dicom file that contains the raw data in json format in private
tags." For every other file the tab was an empty page, and R14's ETDRS cards
from a Macular Grid Thickness and Volume Report put sector figures on files
the feature was never meant for.

**When the tab is there.** The tab exists in each slot, after Image, but is
shown only while that slot's file has the payload: a (3F93,101F) item whose
(3F93,1023) JSON holds the RNFL-12 or Macula-6 keys, as SRS-030 and SRS-031
detect them. It is hidden:

- with no file in the slot, and once the file is closed;
- for any other DICOM file, including one with the (3F93,101F) sequence but
  no readable sector JSON;
- for an image or a PDF (SRS-068), as before;
- after an edit takes the sector data away. An edit that brings it back
  shows the tab again.

When the tab goes, the slot shows Image. When a file with sector data opens,
the tab is raised, as SRS-033 has it.

**What was removed.** The ETDRS source of SRS-081: the report reader, the
ETDRS layout definition and its cards.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-082-1 | The Sector Analysis tab is shown for a file with Topcon's RNFL-12 or Macula-6 JSON payload, in each slot for that slot's file, and for no other file. |
| AC-082-2 | With no file, or once the file is closed, the tab is hidden and Image is shown. |
| AC-082-3 | An edit that removes the sector data hides the tab and shows Image. |
| AC-082-4 | A Macular Grid Thickness and Volume Report, or any other structured report, shows no sector analysis. |

## Traceability

- Verified by `tests/test_sector_tab.py`, `TC-STAB-01` … `TC-STAB-05`, and
  by `TC-SHELL-13` and `TC-PLAIN-03` as amended. As with the other
  post-Round-3 requirements these IDs are not in
  [`../TEST_CASES.md`](../TEST_CASES.md), which is closed.
- `FileIoMixin._show_sector_tab`, called on load, on close, for an image or
  PDF, and after every edit with what `SectorPanel.reload` found.
- `Slot.__init__` hides the tab until a file has sector data.
- `sectors.readouts.find_readouts` reads only the Topcon payload.

## Notes

Amends SRS-033: AC-033-6 ("Both tabs remain present and selectable
regardless of what the file contains") now holds for the Image tab only; the
Sector Analysis tab is present only as AC-082-1 says. Withdraws SRS-081's
AC-081-2 (the ETDRS grid).

**Reading of the request.** "Topcon Maestro file" is read as "a file with the
JSON sector payload in Topcon's private (3F93,101F) data", which is what
Maestro writes. The manufacturer and model names are not checked, so a file
from another Topcon device with the same payload also shows the tab.
