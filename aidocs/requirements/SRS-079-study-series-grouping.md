# SRS-079 — Group a folder's files by patient, study and series

| Field | Value |
|---|---|
| **ID** | SRS-079 |
| **Category** | Folder navigation |
| **Verification method** | Test |
| **Source** | `dicomviewer/core/study_index.py`, `dicomviewer/ui/study_browser.py`, `dicomviewer/ui/explorer.py`, `dicomviewer/ui/file_strip.py`, `dicomviewer/app/studies.py`, `dicomviewer/app/folder_nav.py`, `dicomviewer/app/file_io.py`, `dicomviewer/app/pacs.py`, `dicomviewer/app/presets.py`, `dicomviewer/app/window.py`, `dicomviewer/app/session.py`, `dicomviewer/app/settings_store.py`, `dicomviewer/ui/theme.py`, `dicomviewer/ui/icons.py` |
| **Status** | Implemented |

## Requirement

The system shall offer, beside the explorer's folder tree, a Studies view
that groups every file under the explorer's folder, subfolders included, by
patient, study, scan type and series, reading headers only, off the UI
thread. Choosing a series shall narrow the file strip to its files; choosing
a study shall show one preview per series. A series shall open in a chosen
slot, and a study's series in a grid. Files that are not DICOM, or cannot be
read, shall be listed apart and never dropped.

## Rationale

Improvements backlog R12, feature idea 14's smallest useful version (headers
only; DICOMDIR later), design D6
([`../design/improvements/D6-study-series-grouping.md`](../design/improvements/D6-study-series-grouping.md)).
It builds on the explorer (SRS-061), the file strip (SRS-049 to 051) and the
PACS page's scan types and per-series strip (SRS-064, SRS-065). A folder of
exports becomes something a reader can find their way around, the step that
makes batch work (feature idea 8) feel safe.

**Two views.** The EXPLORER heading has two toggle buttons before Refresh,
**Folders** (the folder tree of SRS-061) and **Studies**; exactly one is
pressed. View › Explorer View › Folders / Studies does the same, opening the
explorer if it is closed. The choice is remembered across restarts.

**What is read.** Studies reads the header of every file under the
explorer's folder: the Open Folder root, or the open file's folder when there
is none. Subfolders are included; dot-files and dot-folders, and files the
strip would not offer (SRS-008), are not. Pixel data is never read
(`stop_before_pixels`, and only the elements the grouping needs).

**The scan.** It runs on a thread of its own. A progress block sits under
the summary: "Listing files · 120 found", then "Reading headers · 312 of
840 files", a thin `accent` bar, and **Stop**, which keeps what was read.
Studies appear as they are found; until the first row there is only the
progress. What was read is kept for each folder for the session, with each
file's size and modification time: Refresh, or coming back to the folder,
reads only the files that changed or are new, and files removed since are
gone. Under the heading, a summary in `fg-muted`: "SAMPLE-STUDIES · 3
patients, 4 studies"; a long folder name gives way, the counts do not.

**The tree.**

| Level | Row | Right side (`fg-muted`, 11 px) | Grouped by |
|---|---|---|---|
| Patient | `PatientName · PatientID`, `fg-strong`, semibold | — | Patient ID, else name |
| Study | `StudyDate · StudyDescription`, the date as YYYY-MM-DD | `CT · 3 series` | Study Instance UID |
| Scan type | SRS-065's scan type in 11 px capitals | — | Only when the study has more than one |
| Series | `SeriesNumber · SeriesDescription` | the file count | Series Instance UID |

- **Not leaves.** Files are not rows: the strip lists them.
- **Missing values.** Shown as "(no description)", "(no date)", "(no name)".
- **Narrow rows.** The right side takes at most a third of the row; a longer
  one is cut, whole in its tooltip, so the date before it keeps its room.
- **Order.** Patients by name, studies newest first, series by number.
- **Folding.** Patients and scan types start unfolded and studies folded;
  what the reader unfolds or folds stays so as the rows fill in.
- **Following the file.** The active slot's file's series is selected, its
  rows unfolded down to it.

**Not grouped, never dropped.** Two closing rows: **Other files** (images and
PDFs, SRS-068) and **Not readable** (the warning icon), each with its count.
A file is not readable when it cannot be read as DICOM, or holds none of the
UIDs a DICOM file has. Choosing either fills the strip with those files. A
Patient ID that comes with more than one Patient's Name has a warning row
under that patient: "S-000103 has 2 patient names"; the patient row shows
the name most of their files give.

**The file strip follows.**

- **A series.** Choosing a series fills the strip with its files in Instance
  Number order (then file name), and opens the first in the active slot,
  unless the active slot already shows one of them. A **scope chip** sits at
  the strip's left edge: the series description in `fg-strong`, "Series 4 ·
  250 files" under it, and a × button, "Show the whole folder", that
  restores the open file's folder. The arrow keys and ◀ ▶ move within the
  series. The status bar adds "Series 4".
- **A study.** Choosing a study fills the strip with one preview per
  series, each under its series' name, as a PACS study does (SRS-065), with
  the chip "CT Chest", "3 series · 40 files". It opens nothing.
- **A patient or scan type.** Choosing one unfolds or folds it; the strip is
  left as it is.
- **What ends it.** The Folders view, a file chosen there, Open File and a
  file opened from outside the scope show the folder again. Making another
  slot active keeps the scope, with no preview ringed if that slot's file is
  not in it.

**Opening into slots.** A row's context menu, from the mouse or the keyboard
menu key:

- **A series.** *Open in Slot A … D*, the slots of the layout in force, and
  *Show in Folders*, which switches to Folders with the series' first file
  selected.
- **A study or a scan type.** *Open N Series in a Grid* opens its series, up
  to four, one per slot, as the PACS page does: the layout is set to as many
  slots, A first. The strip shows the study.
- **Layout presets.** A preset (SRS-067) applied to a study the Studies view
  has grouped takes its series from the grouping, subfolders included,
  matched by scan type as for a PACS study, and the strip shows the study.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-079-1 | The explorer heading switches between Folders and Studies, exactly one pressed, as View › Explorer View does; the choice persists across restarts. |
| AC-079-2 | Studies groups every DICOM file under the explorer folder, subfolders included, by patient, study, scan type (when more than one) and series, reading headers only and never pixel data. |
| AC-079-3 | The scan runs off the UI thread with progress and Stop; partial results show while it runs; Stop keeps what was read; a later visit re-reads only changed files. |
| AC-079-4 | Choosing a series narrows the file strip to its files in instance order and opens the first, with a chip whose × restores the folder; choosing a study shows one preview per series. |
| AC-079-5 | A series opens in a chosen slot; a study or scan-type group opens its series in a grid; a layout preset applies to a grouped local study. |
| AC-079-6 | Non-DICOM files and unreadable files are listed under their own rows; a patient ID with more than one name is flagged. |

## Traceability

- Verified by `tests/test_study_grouping.py`, `TC-STUDY-01` … `TC-STUDY-11`,
  each citing the criterion it covers. As with the other post-Round-3
  requirements these IDs are not in [`../TEST_CASES.md`](../TEST_CASES.md),
  which is closed.
- Reading and grouping: `core.study_index` (`read_header`, `HeaderIndex`,
  `list_files`, `scan_folder`, `group`, `Grouping`, `PatientGroup`,
  `StudyGroup`, `SeriesGroup`), free of Qt.
- The view: `ui.study_browser.StudyBrowser` and its `HeaderScan` thread;
  `ui.explorer.ExplorerPanel` (`set_view`, `view_buttons`, `studies_folder`,
  `refresh_view`, `reveal`).
- The strip: `ui.file_strip.ScopeChip` and `FileStrip.set_scope`;
  `app.folder_nav.StripScope`, `_set_strip_scope`, `_show_scope`,
  `clear_strip_scope`, and `_scan_folder`'s `keep_scope`.
- The window: `app.studies.StudiesMixin` (`set_explorer_view`,
  `choose_study_series`, `choose_local_study`, `choose_ungrouped_files`,
  `open_series_in_slot`, `open_series_grid`, `show_in_folders`,
  `_grouped_study_series`); `PresetsMixin._apply_preset_to_open_study`;
  `PacsMixin._open_in_slots` (`recent`).
- The setting: `EXPLORER_VIEW` in `app.settings_store`.

## Notes

Amends SRS-061 (the explorer heading gains Folders and Studies), SRS-049
(the strip can be narrowed to a series, a study or the files Studies could
not group, with a chip at its left end and, for a series, its number in the
status bar) and SRS-067 (a preset applied on the viewer takes a grouped
study's series from Studies).

**Readings of the design.**

- The design's "View › Explorer › Folders / Studies" is a submenu of its own,
  *Explorer View*, beside the *Explorer* toggle, which keeps its place and
  shortcut.
- "Picks the layout as the PACS page does": the PACS page sets the layout to
  as many slots as series, so three series open in One Large, Two Small, not
  in four slots.
- A study or scan type with more than four series opens its first four, and
  its menu says so ("Open 4 of 7 Series in a Grid").
- What was read is kept for the session, not across restarts.
- A file that pydicom reads only with `force` but that holds no Study,
  Series or SOP Class UID is counted as not readable rather than grouped
  under an empty study.
