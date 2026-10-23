# D8 — Sector layouts, ETDRS first

Feature 18, the "generalise the sector wheels" bullet. Canvas board: **D8 ·
Sector layouts, ETDRS first (18)**. Thickness maps stay with item 4;
laterality in the header strip is already done (SRS-040).

> **Decided by Erkka, 2026-10-23:** figures mirror for the left eye (the
> fundus view, below). Also decided the same day: Sector Analysis is shown
> only for Topcon Maestro files with their JSON sector data (SRS-082). The
> ETDRS grid from a Macular Grid Thickness and Volume Report below was built
> and then withdrawn; the layout definitions stand.

## Layout definitions

Each figure is drawn from a definition, not a widget class per layout:

```json
{ "id": "etdrs-9", "title": "ETDRS grid",
  "rings_mm": [1, 3, 6], "sectors": [1, 4, 4],
  "start_deg": 45, "orient": "fundus",
  "labels": ["C", "IS", "IN", "II", "IT", "OS", "ON", "OI", "OT"],
  "names": ["Centre (CST)", "Inner superior", "Inner nasal", "..."] }
```

- `rings_mm`: outer radius of each ring; `sectors`: how many sectors in each
  (1 = undivided disc); `start_deg`: where the first sector boundary of a
  divided ring lies, clockwise from 12 o'clock; `orient`: `fundus` (mirrors
  by eye) or `fixed`.
- RNFL-12 (`sectors: [12]`, a ring with an empty centre) and Macula-6
  (`sectors: [0, 6]`, an empty fovea ring and six sectors) move onto
  definitions with today's labels, order and values. The existing tests for
  the wheels (SRS-030 to 032) must still pass.
- Definitions ship with the app as data. User-supplied definitions are not in
  this version.
- Where the values come from is separate from how they are drawn: a
  *source* reads values for a layout from a dataset (Topcon private payload
  for RNFL-12 and Macula-6, as today; the **Macular Grid Thickness and Volume
  Report** SR, TID 2100, for ETDRS) and says whether it can write them back.

## The Sector Analysis tab

The tab keeps its name and place in the slot (SRS-033 still chooses it on
load for files with sector data). Its content becomes a **flow of cards**, one
per layout found, two columns when the slot is wide, one when narrow.

A **card**:

- **Header**, `editor-bg`: layout title in `fg-strong`, the quantity and unit
  in `fg-muted` ("Retinal thickness · µm", "GCL+ · µm"), then the **eye
  badge** right-aligned: an outlined label "OD · right eye" / "OS · left
  eye" (the short form "OD"/"OS" on narrow cards), or "Eye not recorded".
  Laterality is read from Image Laterality, then Laterality, as SRS-040 does.
- **Figure** on `viewport` black, as today. One neutral fill per ring
  (blues near today's wheel colour), black sector lines, values in white,
  S / I / N / T letters outside the outer ring. No colour scale and no
  normal/abnormal colouring.
- **Values table** beside the figure on a wide card, under it on a narrow
  one: each subfield's full name and value, then summary values the source
  provides (ETDRS: centre point thickness, total volume in mm³; RNFL: the
  total, as today).
- **Footer**: ring sizes and the source ("from Macular Grid Thickness and
  Volume Report", "Topcon private · (3F93,101F)").

**ETDRS specifics.** Circles of 1, 3 and 6 mm; inner and outer rings divided
at 45°, 135°, 225°, 315° into superior, nasal, inferior and temporal. The
centre subfield has a dashed outline in `overlay-fg`, as the value read most
often. Full names: Centre (CST), Inner superior/nasal/inferior/temporal, Outer
superior/nasal/inferior/temporal. Missing values show "n/a", as SRS-020 allows.

**Orientation.** `fundus` layouts are drawn as in a
fundus image: nasal toward the optic disc, so on the right for OD and on the
left for OS. This applies to RNFL-12 and Macula-6 too, which today always put
nasal on the right. With no laterality: nasal on the right, and the badge says
"Eye not recorded". The figure's accessible name includes the eye and which
side nasal is on.

**Editing.** In an editing session, clicking a sector or double-clicking its
table value opens the existing value dialog (SRS-032), for sources that can
write back (the Topcon payloads). ETDRS from an SR is read-only in this
version: the table cells and sectors show a tooltip "Read-only: values come
from a structured report".

**Empty tab.** "No sector data in this file. Looked for RNFL-12 and Macula-6
(Topcon private data) and the ETDRS grid (Macular Grid Thickness and Volume
Report)."

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-1 | RNFL-12 and Macula-6 are drawn from layout definitions with today's labels, order, values and editing; SRS-030 to 032 hold. |
| AC-2 | An ETDRS grid in a Macular Grid Thickness and Volume Report is detected and drawn with its nine subfield values, centre point thickness and volume when present. |
| AC-3 | Each card shows layout, quantity, unit, eye (or "Eye not recorded") and source. |
| AC-4 | Every value shown in a figure is also in the card's table, with full subfield names. |
| AC-5 | Figures with `fundus` orientation put nasal toward the disc for the recorded eye; with no laterality, nasal is on the right. |
| AC-6 | Values from writable sources are editable from the figure and the table in an editing session; SR-sourced values are read-only and say so. |
| AC-7 | A file with no sector data says which layouts and sources were looked for. |

## Not in this design

Thickness maps (item 4), normative colouring, user-defined layouts, and other
vendors' private ETDRS payloads until sample files exist.
