# D5 — Tag differences between slots

Feature 9. Canvas board: **D5 · Tag differences between slots (9)**. Adds the
**Differences** tab to the bottom panel from [D1](D1-validation-panel.md), and
builds on the slot model (SRS-055 to 058).

## What is compared

The **active slot's** file (side A in the table, whatever its letter) with one
**other slot's** file (side B). Right of the tabs: the active slot's badge,
"compared with", and a combo listing the other slots that hold a DICOM file
("B · vendor_b.dcm"). With exactly one other such slot the combo still shows,
with one entry. The choice is kept per pair while the slots keep their files.

Columns are headed with the real letters and file names, e.g. "A ·
vendor_a.dcm" and "B · vendor_b.dcm"; when the active slot is C, C is on the
left.

Opening: the Differences tab itself, and View › Compare Tags (Ctrl+Shift+D),
which opens the panel on that tab. With fewer than two DICOM files open the tab
reads "Open a DICOM file in a second slot to compare tags."

## Matching

- Top-level elements match by tag. Private elements match by tag too (their
  creator is part of what is compared).
- Sequence items match by **index**. A sequence whose item count differs is
  one Changed row ("2 items" / "3 items"); the elements inside the common items
  are compared and listed with their path `(0040,0555)[1] › (0040,A043)`.
- Values are compared as stored values (after VR decoding), not as displayed
  text; multi-valued elements compare value by value.
- Pixel Data is compared by length, then by content (a hash). Its row says
  "3 145 728 bytes, other content". Pixel Data is never decoded.

## The tab

**Filter row.** Toggle buttons with counts: "≠ Changed 12", "A only 3",
"B only 1" (on), "Same 186" (off). Then, right-aligned, the ignore summary
in `fg-muted` ("Ignoring UIDs, dates and times, file meta · 41 elements"),
**Ignore list…**, and **Export CSV**.

**Table.** Columns Difference (symbol and word: `≠ Changed`, `− A only`,
`+ B only`, `= Same`), Element (tag or path), Name, A value, B value. A missing
value is an em dash in `fg-muted`. Values are cut with an ellipsis and shown in
full in a tooltip. Order: document order of A, with B-only elements placed
where they fall in tag order. The Differences tab label carries the number of
rows shown.

No red/green colouring. The kinds are told apart by symbol and word.

**Selecting** a row (click, or arrows) selects that element in both slots' tags
panels, scrolling each to it and expanding parents; panels that are folded are
not opened, as that would change the layout under the reader. Double-click or
Enter also opens a folded panel. A side where the element is missing selects
nothing.

**Live.** The list recomputes when either slot loads a file or is edited.

## Ignore list

A popup from **Ignore list…** with category checkboxes and their counts in the
current pair:

| Category | Default |
|---|---|
| UIDs (VR UI) | on |
| Dates and times (DA, TM, DT) | on |
| File meta information (0002,xxxx) | on |
| Private elements | off |
| Pixel Data | off |
| These elements: (list) | on, empty |

Single elements are added by tag `(gggg,eeee)` or keyword and shown as
removable chips. The list is a setting (R5 store), applies to every comparison,
and is listed in Settings › Viewing as well. The empty state when only ignored
elements differ: "No differences outside the ignored elements. 41 elements
were ignored; Ignore list… shows which."

## Export

Export CSV writes the rows shown (respecting the toggles) with columns
difference, tag path, name, A value, B value, using R3's CSV conventions and a
header line naming both files.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-1 | With two or more DICOM files in slots, the Differences tab compares the active slot's file with the chosen other slot's and lists Changed, A only and B only elements with counts. |
| AC-2 | Sequence items match by index; differing item counts are one Changed row; inner differences show their path. |
| AC-3 | Pixel Data is compared by length and content without decoding. |
| AC-4 | The default ignore list skips UIDs, dates and times and file meta; categories and single elements can be changed, are saved, and the number ignored is shown. |
| AC-5 | Selecting a row selects the element in both slots' tags panels; Enter or double-click also opens folded panels. |
| AC-6 | Loading or editing either file updates the list. |
| AC-7 | The difference kind is shown as symbol and word; no meaning relies on colour. |
| AC-8 | Export CSV writes the shown rows and names both files. |

## Not in this design

Comparing more than two files at once, comparing files that are not in slots,
and pixel-level image differences.
