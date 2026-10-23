# SRS-065 — List a PACS study's series by scan type and open them into the slots

| Field | Value |
|---|---|
| **ID** | SRS-065 |
| **Category** | PACS |
| **Verification method** | Test |
| **Source** | `dicomviewer/pacs/query.py`, `dicomviewer/pacs/retrieve.py`, `dicomviewer/ui/pacs.py`, `dicomviewer/app/pacs.py`, `dicomviewer/ui/file_strip.py`, `dicomviewer/app/folder_nav.py`, `dicomviewer/app/window.py`, `dicomviewer/ui/theme.py` |
| **Status** | Implemented |

## Requirement

The system shall list the selected PACS study's series in its details,
grouped by scan type, with an Open button on each series and on each
group; shall retrieve only the series asked for, keeping those retrieved
before; shall open one series in the active slot and several in a grid;
and shall show a retrieved study in the file strip as one preview per
series.

## Rationale

Step 21 of the UI redesign plan ("Study detail and open into slots"), on
the PACS board. Step 20 (SRS-064) opens whole studies; step 22 shows where
each image came from.

**Series.** Selecting a study asks the server for its series (QIDO-RS
`studies/{uid}/series`, with *Series Description*) off the UI thread; the
details say *Loading series…* until they come, and why if they cannot be
listed. An answer for a study no longer selected is dropped. Each series
row shows a square naming its modality (the server's images are not
fetched to preview them), its description, or *Series N* without one, and
its image count, with an *Open* button.

**Scan type.** A series is grouped by the first type in `SCAN_TYPES` whose
words its description holds, as whole words in any case (`_` parts words,
so `t2_tse_tra` is T2): Localizer, Diffusion, Perfusion, T2, T1,
Angiography, then the plane (Axial, Coronal, Sagittal). A description that
names none is grouped by its modality, or as *Other*. Groups follow the
order of their first series by series number, each headed "T2 · 2 series";
a group of more than one has *Open N in grid*, or *Open first 4 in grid*,
as SRS-064's (a group of one has only its series' own *Open*).

**Open.** *Open* on a series fills the active slot; a group, or *Open all
series in a grid* at the foot of the details, sets the layout to as many
slots (at most four, not remembered) and fills A, B, C, D, as SRS-064
does for studies. The foot's first button, *Open in slot A*, names the
active slot and opens the whole study there. Only the series asked for are
retrieved, into the study's folder: a study opened again reuses its
folder, and a series already retrieved whole is not fetched again. If a
retrieve fails or is cancelled, the files it wrote are deleted and those
retrieved before are kept.

**Strip.** For a file in a retrieved study the strip shows one preview per
series, its first image, under the series' name, with the slot badges of
the slots showing any of its images. Left and Right still step one image
at a time, and the counter counts images.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-065-1 | The selected study's series are listed in its details, grouped by scan type, each with Open. |
| AC-065-2 | Open on a series retrieves only that series and fills the active slot. |
| AC-065-3 | Open on a group, or Open all, fills a slot per series in a matching layout; a series retrieved before is not fetched again. |
| AC-065-4 | The strip shows a retrieved study as one preview per series, named after it; Left and Right still step through the images. |
| AC-065-5 | A series listing that fails says why; an answer for another study is dropped. |

## Traceability

- Verified by `tests/test_pacs_series.py`, `TC-PSER-01` … `TC-PSER-06`,
  against `tests/fake_dicomweb.py`, which lists each series' modality and
  description and can fail a study's listing.
- Implemented by `Series`, `series_from_json`, `SCAN_TYPES` and
  `series_type` in `pacs/query.py`; `retrieve`, `series_label` and
  `RetrievedStudies.folder_for`, `have`, `keep` and `series_label_of` in
  `pacs/retrieve.py`; the series section of `PacsPage` in `ui/pacs.py`;
  `list_pacs_series` and `open_pacs_series` in `app/pacs.py`; captions in
  `FileStrip.set_files` in `ui/file_strip.py`; `_strip_entries` in
  `app/folder_nav.py`; and the `pacsSeries*` and `pacsDetails*` names in
  `ui/theme.py`.
