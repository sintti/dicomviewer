# SRS-081 — Draw sector values from layout definitions, ETDRS first

| Field | Value |
|---|---|
| **ID** | SRS-081 |
| **Category** | Sector analysis |
| **Verification method** | Test |
| **Source** | `dicomviewer/sectors/layouts.py`, `dicomviewer/data/sectors/layouts.json`, `dicomviewer/sectors/etdrs.py`, `dicomviewer/sectors/readouts.py`, `dicomviewer/sectors/widgets.py`, `dicomviewer/sectors/panel.py`, `dicomviewer/sectors/detection.py`, `dicomviewer/ui/theme.py`, `dicomviewer.spec` |
| **Status** | Implemented |

## Requirement

The system shall draw every sector figure from a layout definition shipped as
data, shall detect the ETDRS grid in a Macular Grid Thickness and Volume
Report and draw it beside the Topcon RNFL-12 and Macula-6 figures, and shall
show each layout on a card that names the layout, what it measures, the eye,
and where the values came from, with every value in a table.

## Rationale

Improvements backlog R14, feature idea 18's "generalise the sector wheels"
bullet, design D8
([`../design/improvements/D8-sector-layouts.md`](../design/improvements/D8-sector-layouts.md)).
RNFL-12 and Macula-6 were two hard-wired widgets; the ETDRS 9-subfield grid,
the standard macular layout, could not be shown at all. Thickness maps stay
with feature idea 4, and laterality in the header strip is SRS-040.

**Layout definitions.** `dicomviewer/data/sectors/layouts.json` holds one
entry per layout, read once at start:

| Field | Meaning |
|---|---|
| `rings` | each ring's outer radius as a share of the figure's |
| `rings_mm` | the same circles' diameters on the retina, when the layout fixes them (ETDRS: 1, 3 and 6 mm) |
| `sectors` | how many sectors each ring has: 0 an empty ring, 1 a whole disc |
| `start_deg` | where a divided ring's first sector begins, clockwise from 12 o'clock, for a right eye |
| `orient` | `fundus` (mirrored by eye) or `fixed` |
| `labels`, `names` | each value's short label and full name, ring by ring, inner first, clockwise |

RNFL-12 (`sectors: [12]`) and Macula-6 (`sectors: [0, 6]`, an empty fovea
showing the total) keep today's labels, order, value formats and hit areas.
ETDRS-9 is `sectors: [1, 4, 4]`, the rings divided at 45°, 135°, 225° and
315° into superior, nasal, inferior and temporal.

**Sources.** Where values come from is separate from how they are drawn:

| Layout | Source | Writable |
|---|---|---|
| RNFL-12, Macula-6 | Topcon private payload in (3F93,101F) (SRS-030, SRS-031) | Yes (SRS-032) |
| ETDRS-9 | Macular Grid Thickness and Volume Report (PS3.16 TID 2100) | No |

The report holds one measurement container (TID 2101) per eye. Each has
the nine subfield thicknesses, the centre point thickness and the total
volume, as NUM items with LOINC codes 57108-3 to 57118-2, and the eye as a
Laterality modifier (SCT, or the retired SRT codes). A report with both eyes
gives two cards, right eye first. A subfield with no value shows "n/a".

**The Sector Analysis tab.** The tab keeps its name and place, and SRS-033
still chooses it on load for a file with sector data. Its content is a flow
of cards, one per layout found, two columns when the slot is at least 900 px
wide and one when narrower. A card has:

- **A header.** The layout's title in `fg-strong`, then the quantity and unit
  in `fg-muted` ("Retinal thickness · µm", "GCL+ · µm"). On the right, the
  eye badge: "OD · right eye" or "OS · left eye", shortened to "OD" or "OS"
  on a card under 360 px, or "Eye not recorded". A Topcon card's eye is
  the file's Image Laterality, then its Laterality, as SRS-040 reads them;
  an ETDRS card's is the report's own Laterality for that grid.
- **The figure** on the `viewport` surface. Each ring has one neutral fill,
  lighter toward the centre. Sector lines are black and values white. S, I,
  N and T sit outside the outer ring. There is no colour scale. The ETDRS
  centre subfield has a dashed `overlay-fg` outline. RNFL-12 and Macula-6
  keep their caption under the figure (SRS-030, SRS-031).
- **A values table.** It sits beside the figure on a card of at least 520 px,
  and under it otherwise. It lists each value's full name and value with its
  unit, then the summary values the source gives: the Total for RNFL-12 and
  Macula-6; the centre point thickness and the total volume (mm³) for ETDRS.
- **A footer.** The ring sizes, when the layout fixes them, and the source:
  "1, 3 and 6 mm circles · from Macular Grid Thickness and Volume Report", or
  "Topcon private · (3F93,101F) item 2".

**Orientation.** A `fundus` figure is drawn as a fundus image is, nasal
toward the optic disc: on the right for OD and on the left for OS. RNFL-12
and Macula-6 included. With no laterality nasal is on the right. A mirrored
figure is clicked where it is drawn. The figure's accessible name says the
layout, the eye and which side nasal is on: "RNFL-12, left eye, nasal on the
left".

**Editing.** In an editing session a Topcon value is edited by clicking its
sector, as before, or by double-clicking its value in the table. Both open
SRS-032's dialog and write back the same way, as one step on the history
(SRS-080). ETDRS values from a report are read-only. Their figure and table
cells say "Read-only: values come from a structured report".

**No sector data.** "No sector data in this file. Looked for RNFL-12 and
Macula-6 (Topcon private data) and the ETDRS grid (Macular Grid Thickness and
Volume Report)."

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-081-1 | RNFL-12 and Macula-6 are drawn from layout definitions with today's labels, order, values and editing; SRS-030 to 032 hold. |
| AC-081-2 | An ETDRS grid in a Macular Grid Thickness and Volume Report is detected and drawn with its nine subfield values, centre point thickness and volume when present. |
| AC-081-3 | Each card shows layout, quantity, unit, eye (or "Eye not recorded") and source. |
| AC-081-4 | Every value shown in a figure is also in the card's table, with full subfield names. |
| AC-081-5 | Figures with `fundus` orientation put nasal toward the disc for the recorded eye; with no laterality, nasal is on the right. |
| AC-081-6 | Values from writable sources are editable from the figure and the table in an editing session; SR-sourced values are read-only and say so. |
| AC-081-7 | A file with no sector data says which layouts and sources were looked for. |

## Traceability

- Verified by `tests/test_sector_layouts.py`, `TC-SLAY-01` … `TC-SLAY-10`,
  each citing the criterion it covers, and by the unchanged SRS-030 to 033
  cases (`tests/test_sector_wheels.py`, `tests/test_sector_panel.py`,
  `tests/test_sector_detection.py`). As with the other post-Round-3
  requirements these IDs are not in [`../TEST_CASES.md`](../TEST_CASES.md),
  which is closed.
- Definitions and geometry: `sectors.layouts` (`Layout`, `load_layouts`,
  `LAYOUTS`, `nasal_on_right`, `MIRROR_LEFT_EYE`, `sector_at`, `ring_radii`,
  `shown_deg`, `eye_of`), free of Qt.
- The report: `sectors.etdrs` (`detect_etdrs`, `EtdrsGrid`), free of Qt.
- The cards' content: `sectors.readouts` (`Readout`, `find_readouts`,
  `file_eye`, `LOOKED_FOR`, `READ_ONLY`), free of Qt.
- Drawing: `sectors.widgets.SectorFigure`, with `RNFL12Widget` and
  `Macula6Widget` as its two Topcon layouts.
- The tab: `sectors.panel.SectorPanel` and `SectorCard`.
- Theme names: `SECTOR_CARD`, `SECTOR_CARD_HEAD`, `SECTOR_CARD_TITLE`,
  `SECTOR_CARD_FOOT`, `SECTOR_EYE`, `SECTOR_TABLE` in `ui.theme`.
- Packaging: `dicomviewer/data/sectors` in `dicomviewer.spec`.

## Notes

Amends SRS-030 and SRS-031: the wheels are cards, and a left eye's figure is
mirrored. It also amends SRS-032 (a value can also be edited from the table)
and SRS-033 (an ETDRS report counts as sector data).

**Readings of the design.**

- **Mirroring for the left eye.** This is still to be decided by the product
  owner. D8's recommended answer, the fundus view, is built for now. The
  choice is made in one place, `MIRROR_LEFT_EYE` with `nasal_on_right` in
  `sectors/layouts.py`. Setting it to `False` keeps nasal on the right for
  both eyes and changes nothing else.
- The brief's `rings_mm` is "the outer radius of each ring" with the values
  1, 3 and 6. Those are the ETDRS circles' diameters. Here `rings` gives the
  drawn radii as shares of the figure's, and `rings_mm` the diameters for the
  footer. RNFL-12 and Macula-6 fix no circle sizes, so their footers name
  only the source.
- RNFL-12 stays a whole disc divided in twelve, as today, rather than the
  brief's "ring with an empty centre". This keeps its sectors' hit areas and
  SRS-030's cases unchanged.
- Each ring's sector labels (S, SN, …) stay inside RNFL-12 and Macula-6, as
  SRS-030 and SRS-031 have them. ETDRS draws only the values; its table has
  the names.
- The figure's own title is left out on a card, whose header names it. Drawn
  on its own, a figure keeps it.
- An ETDRS card's eye comes from the report's measurement, not the file's
  laterality, because one report can hold both eyes.
- Sector values as CSV (SRS-070) still cover the Topcon layouts only; the
  ETDRS values are not yet exported.
