# D6 — Study and series grouping

Feature 14, smallest useful version (headers only; DICOMDIR later). Canvas
board: **D6 · Study and series grouping (14)**. Builds on the explorer
(SRS-061), the file strip (SRS-049 to 051) and the PACS page's scan-type
grouping and per-series strip (SRS-064, SRS-065).

## A second explorer view

Two toggle icon buttons in the EXPLORER heading, before Refresh: **Folders**
(today's tree) and **Studies**. Exactly one is pressed. The choice is
remembered. View › Explorer › Folders / Studies offer the same.

**Studies** reads the headers of every file under the explorer's folder (the
Open Folder root, or the open file's folder when there is no root),
**subfolders included**, without pixel data (`stop_before_pixels`). The scan
runs off the UI thread:

- A progress block replaces the tree until the first study is found, then sits
  above it: "Reading headers · 312 of 840 files", a thin `accent` bar, and
  **Stop** (keeps what was read). Studies appear as they are found.
- The result is cached per folder (path, size and modification time of each
  file); Refresh, or reopening the folder, re-reads only files that changed.
- Under the heading, a summary line in `fg-muted`: "SAMPLE-STUDIES · 3
  patients, 4 studies".

## The tree

| Level | Row | Right side (`fg-muted`, 11px) | Grouped by |
|---|---|---|---|
| Patient | `PatientName · PatientID`, `fg-strong` 600 | — | PatientID, then name |
| Study | `StudyDate · StudyDescription` (date as YYYY-MM-DD) | `CT · 3 series` | StudyInstanceUID |
| Scan type | The PACS page's scan type (`pacs/query.py` SCAN_TYPES), in `ui-label` capitals | — | Only shown when the study has more than one scan type |
| Series | `SeriesNumber · SeriesDescription` | file count | SeriesInstanceUID |

Files are not leaves: the strip lists them. Missing values show "(no
description)", "(no date)". Patients sort by name, studies newest first,
series by number.

**Not grouped, never dropped.** Two closing rows at the root: **Other files**
(images and PDFs, step 24's kinds, with their counts) and **Not readable** (with
the warning icon and a count). Choosing either fills the strip with those
files. A PatientID that appears with more than one Patient's Name gets a
warning row under that patient: "S-000103 has 2 patient names".

## The file strip follows

- **Choosing a series** fills the strip with its files in Instance Number
  order (then file name) and opens the first in the active slot, unless the
  active slot already shows one of them. A **scope chip** sits at the strip's
  left edge: the series description in `fg-strong`, "Series 4 · 250 files"
  under it, and a × button "Show the whole folder" that restores the folder's
  files. Arrow keys move within the series. The status bar adds "Series 4".
- **Choosing a study** fills the strip with one preview per series, as a PACS
  study does (SRS-065), chip "CT Chest · 3 series".
- **Choosing a patient** expands it; it does not change the strip.
- The Folders view and Open File clear the scope.

## Opening into slots

Context menu (and the keyboard menu key) on rows:

- Series: *Open in slot A…D* (the slots of the current layout), *Show in
  folders* (switches to Folders with the first file selected).
- Study and scan-type group: *Open N series in a grid*, which picks the layout
  as the PACS page does (2 → two slots, 3–4 → four).
- Layout presets (SRS-067) apply to a local study the same way as to a PACS
  study, matching slots by scan type.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-1 | The explorer heading switches between Folders and Studies; the choice persists across restarts. |
| AC-2 | Studies groups every DICOM file under the explorer folder, subfolders included, by patient, study, scan type (when more than one) and series, reading headers only and never pixel data. |
| AC-3 | The scan runs off the UI thread with progress and Stop; partial results show while it runs; a later visit re-reads only changed files. |
| AC-4 | Choosing a series scopes the file strip to its files in instance order, with a chip whose × restores the folder; choosing a study shows one preview per series. |
| AC-5 | A series opens in a chosen slot; a study or scan-type group opens its series in a grid. |
| AC-6 | Non-DICOM files and unreadable files are listed under their own rows; a patient ID with more than one name is flagged. |

## Not in this design

DICOMDIR reading (a later step; when present it would only replace the header
scan as the data source), grouping across folders that are not under the
explorer root, and actions on a whole study (batch, item 8).
