# SRS-078 — Show how two slots' files differ, tag by tag

| Field | Value |
|---|---|
| **ID** | SRS-078 |
| **Category** | Tag browsing |
| **Verification method** | Test |
| **Source** | `dicomviewer/core/tag_diff.py`, `dicomviewer/core/tag_export.py`, `dicomviewer/ui/diff_view.py`, `dicomviewer/ui/bottom_panel.py`, `dicomviewer/app/differences.py`, `dicomviewer/app/problems.py`, `dicomviewer/app/window.py`, `dicomviewer/app/settings.py`, `dicomviewer/app/settings_store.py` |
| **Status** | Implemented |

## Requirement

The system shall compare the active slot's DICOM file with another slot's,
element by element, in a Differences tab of the bottom panel. The tab shall
list which elements changed, which only one file has and, on request, which
are the same. It shall leave out an ignore list of categories and single
elements, which the user can change. It shall select a chosen element in both
slots' tags panels, keep up with loads and edits, and export the rows it
shows as CSV.

## Rationale

Improvements backlog R11, feature idea 9, design D5
([`../design/improvements/D5-tag-diff.md`](../design/improvements/D5-tag-diff.md)),
built on the bottom panel (SRS-074) and the slots (SRS-055 to 058). It is
how a reader checks what an edit or an export pipeline changed, and how two
vendors' files of one kind differ.

**What is compared.** The active slot's file (side A, the left of the
table, whatever its letter) is compared with one other slot on screen that
holds a DICOM file (side B). By default that is the first such slot. The
combo right of the tabs ("compared with B · vendor_b.dcm") chooses another,
and the choice is kept for that pair while both slots keep their files.
With fewer than two DICOM files the tab says "Open a DICOM file in a second
slot to compare tags." View › Compare Tags (Ctrl+Shift+D) opens the panel on
the tab.

**Matching.**

- **Elements.** Elements match by tag at every level, a private one too. Its
  creator is an element of its own, compared like any other.
- **Sequence items.** Items match by index. A different item count is one
  Changed row on the sequence ("2 items" / "3 items"). The items both files
  hold are compared below it, each row with its path:
  `(0008,1032)[1] › (0008,0100)`.
- **Values.** Values are compared as pydicom holds them, not as displayed
  text, and a multi-valued element is compared value by value. A DS of "1.0"
  and one of "1" are the same number.
- **Pixel Data.** Pixel Data is compared by its length, then a SHA-256 of its
  bytes, and never decoded ("…bytes, other content" / "other length"). A
  file's digest is kept while it stays open and unedited, so stepping through
  a folder in one slot hashes only the file opened, not the other slot's.
- **File Meta Information.** It is compared too, ahead of the dataset.

**The tab.**

- **Toggles.** Changed, A only, B only and Same, with their counts. Same is off
  at first.
- **Right of the toggles.**
  - The ignore summary in muted text: "Ignoring UIDs, dates and times, file
    meta · 41 elements".
  - Ignore list… and Export CSV.
- **The table.**
  - Columns: Difference, Element, Name, and one column for each file, headed
    with its letter and name.
  - The kind is a symbol and a word (`≠ Changed`, `− A only`, `+ B only`,
    `= Same`), so no meaning rests on colour.
  - A missing value is an em dash in muted text.
  - A long value is cut, and its tooltip shows it in full.
- **Order.** Rows follow A's document order, with B's own elements where
  they fall in tag order.
- **Badge.** The tab's badge is the number of rows shown.

**Selecting.** A row selected by a click or the arrows selects its element in
both slots' tags panels, expanding its parents and scrolling to it. A folded
panel is left folded. Enter or a double-click also opens a folded panel. A
side that lacks the element selects nothing.

**Live.** The comparison runs again when either slot opens, edits or closes
a file, when the active slot or the layout changes, and when the ignore list
changes. It runs only while the panel is open; a closed panel is compared
when it opens.

**Ignore list.** The ignore list is a setting, applied to every comparison:

| Category | At first |
|---|---|
| UIDs (VR UI) | on |
| Dates and times (DA, TM, DT) | on |
| File Meta Information (0002,xxxx) | on |
| Private elements | off |
| Pixel Data | off |
| These elements | empty |

Ignore list…, also in Settings › Viewing, shows the categories with how many
of the current pair's elements each holds. Single elements are added by tag
(`(gggg,eeee)`, `gggg,eeee`, `ggggeeee`) or keyword, and removed by their
chips' ×. A single element is ignored wherever it is, inside sequences too.
OK keeps the list; Cancel keeps nothing. When only ignored elements differ the
tab says "No differences outside the ignored elements. N elements were
ignored; Ignore list… shows which."

**Export.** Export CSV writes the rows shown, with the toggles applied, under
a line naming both files. Its columns are Difference, Tag path, Name, A value
and B value, written in R3's CSV conventions (SRS-070): UTF-8 with a byte
order mark, CRLF, and formula-safe cells. The kind is written as a word alone,
since a leading + or − would read as a formula. It refuses to overwrite
either compared file.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-078-1 | With two or more DICOM files in slots on screen, the Differences tab compares the active slot's file with the chosen other slot's, values as stored and value by value, and lists Changed, A only and B only elements with counts, Same on request, in A's order. |
| AC-078-2 | Sequence items match by index; a different item count is one Changed row; the common items' differences show their path. |
| AC-078-3 | Pixel Data is compared by length and content without being decoded. |
| AC-078-4 | The default ignore list leaves out UIDs, dates and times and file meta; categories and single elements can be changed, are kept as a setting, and the number ignored is shown. |
| AC-078-5 | Selecting a row selects the element in both slots' tags panels, leaving a folded panel folded; Enter or a double-click also opens it. |
| AC-078-6 | Opening, editing or closing a file in either slot updates the list. |
| AC-078-7 | The difference kind is shown as a symbol and a word; no meaning relies on colour. |
| AC-078-8 | Export CSV writes the rows shown and names both files. |

## Traceability

- Verified by `tests/test_tag_diff.py`, `TC-DIFF-01` … `TC-DIFF-16`, each
  citing the criterion it covers. As with the other post-Round-3
  requirements these IDs are not in [`../TEST_CASES.md`](../TEST_CASES.md),
  which is closed.
- The comparison: `core.tag_diff` (`compare`, `DiffRow`, `IgnoreList`,
  `summarise`, `diff_csv`, `parse_tag`, `pixel_digest`), free of Qt; the CSV through
  `core.tag_export.csv_bytes` and `value_text`.
- The tab: `ui.diff_view.DiffView`, `DiffTable` and `IgnoreListDialog`.
- The window: `app.differences.DifferencesMixin` (`diff_pair`,
  `choose_diff_other`, `_refresh_differences`, `_show_diff_row`,
  `edit_diff_ignore`, `export_differences_csv`, `compare_action`,
  `_pixel_digest`), kept
  current from `_mark_findings`, `activate_slot`, `set_slot_layout` and
  `set_bottom_panel_shown`.
- The settings: `DIFF_IGNORE`, and `DIFFERENCES_TAB` among `PANEL_TABS`, in
  `app.settings_store`.

## Notes

Amends SRS-074 (the panel gains its Differences tab; a tab with nothing to
count shows no badge, where before an empty pill could show), SRS-070 (its CSV
writer takes lines before the header) and SRS-075 (Viewing gains Tag
comparison ignore list…).

**Readings of the design.**

- Only the slots on screen in the layout are offered: a hidden slot keeps
  its file but is not one the reader can see beside the table.
- With equal item counts, a sequence's own row is Same, and its items'
  differences are rows below it, so a count is never shown as changed when it
  is not.
- The File Meta Information has no rows in the tags panel, so selecting one
  of its differences selects nothing there.
- The ignore list's categories apply to a single element by its own VR and
  tag, inside sequences too; File Meta and Pixel Data are the top-level ones.
- Selecting a row does not clear the tags filter. Problems' jump does (D1),
  but a comparison is walked row by row, and clearing the filter on every
  arrow key would undo the reader's filter.
