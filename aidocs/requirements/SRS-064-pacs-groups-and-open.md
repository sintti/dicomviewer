# SRS-064 — Group PACS results by scan type and open them into the slots

| Field | Value |
|---|---|
| **ID** | SRS-064 |
| **Category** | PACS |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/pacs.py`, `dicomviewer/pacs/dicomweb.py`, `dicomviewer/pacs/retrieve.py`, `dicomviewer/app/pacs.py`, `dicomviewer/app/file_io.py`, `dicomviewer/app/session.py`, `dicomviewer/ui/theme.py` |
| **Status** | Implemented |

## Requirement

The system shall list the studies a PACS search found in groups by scan
type, each headed by the type and how many studies it holds, folding and
unfolding, with an Open button that retrieves the group's studies whole
and opens one in each slot; and shall keep what it retrieves only in a
temporary folder deleted when the window closes.

## Rationale

Step 20 of the UI redesign plan ("Group results by scan type"), on the PACS
board. Step 21 lists a study's series with an Open button on each; step 22
shows where each image came from.

**Groups.** A study is grouped under its first imaging modality from
*Modalities in Study* (SR, KO, PR and DOC hold no images of their own and
are passed over); a study with none is under *Other*. Groups appear in the
order their first study was found; a further page (*Load more*) adds to
them. A group's row reads "CT · 3 studies" in semibold, with Qt's branch
arrow to fold it, and cannot itself be selected; the studies under it are
the SRS-063 rows.

**Open.** Each group's row has a button in the Description column, in the
board's outlined style: *Open* for one study, *Open N in grid* for two to
four, *Open first 4 in grid* for more, as there are four slots. One study
opens in the active slot; more set the slot layout to as many slots (for
this session, not remembered) and fill A, B, C, D in order, A ending
active. Enter or a double-click on a study's row opens that study in the
active slot. The PACS page then gives way to the viewer. If the user keeps
unsaved edits when asked (SRS-009's guard), that slot and the ones after it
are left as they were.

**Retrieve.** For each study: QIDO-RS lists its series
(`studies/{uid}/series`), and WADO-RS fetches each series
(`studies/{uid}/series/{uid}`, `Accept: multipart/related;
type="application/dicom"`), through the same client and redirect rule as
the search (SRS-062). The answer is read as it arrives, at most 64 KB at a
time, and its multipart parts are found as they pass (`MultipartReader`):
each image is written straight to a `.part` file and renamed when whole,
so a series of any size needs the memory of one chunk, not of one image or
one series. Each file is named by series and instance number
(`0003-00012.dcm`) so the strip shows a study in order. A progress dialog,
modal to the window, counts the images as each lands against what the
server said to expect, with *Cancel*. Cancel is heeded between chunks, so
within moments even in the middle of a long series; the dialog says
*Cancelling…* and holds the window until the retrieve has stopped. Every
study is retrieved before any opens: if one fails, or is cancelled, every
file that open wrote is deleted (and a study folder it leaves empty; a
series retrieved by an earlier open is kept, SRS-065), nothing opens, and a failure is said ("The
study could not be retrieved." and the reason). A half-retrieved study is
never opened.

**Nothing kept.** Retrieved studies go to one temporary folder per window
(`dicomviewer-pacs-*` in the system's temporary folder, readable by the user
only), a folder per study inside it named by date and modality, never by
patient. The folder is deleted when the window closes or File → Quit runs,
and at process exit if neither did. A viewer that crashed or was killed
runs neither, so each window holds a lock on a `.lock` file in its folder
while it lives, and a viewer starting up deletes, off the UI thread, every
`dicomviewer-pacs-*` folder of the same user whose lock it can take (a
folder without a lock file is left for a minute after it was made, in case
its window is still starting). Retrieved files are not added to the
recent files. This is the interim answer `aidocs/design/PACS_ACCESS.md`
§5 records until the product owner answers §4.4.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-064-1 | Results are grouped by scan type, each group headed by its type and count; further pages join their groups. |
| AC-064-2 | Groups fold and unfold; a group's row is not a selectable study. |
| AC-064-3 | Open on a group fills a slot per study (at most four) in a matching layout; one study, or Enter on a study, fills the active slot. |
| AC-064-4 | A study opens only once all of it is retrieved; a failure or a cancel opens nothing and leaves no files. |
| AC-064-5 | Retrieving shows progress and can be cancelled. |
| AC-064-6 | Retrieved files live in a temporary folder deleted when the window closes, and stay off the recent files; a folder a crashed viewer left is deleted when the next one starts. |
| AC-064-7 | A series is written to disk as it arrives; memory holds a chunk, never a whole image or series. |

## Traceability

- Verified by `tests/test_pacs_open.py`, `TC-POPEN-01`, `TC-POPEN-01b`,
  `TC-POPEN-02` … `TC-POPEN-10`, `TC-POPEN-10b`, against `tests/fake_dicomweb.py`, which
  lists a study's series and sends them as multipart DICOM, an image at a
  time and as slowly as asked, and can fail a series on purpose.
- Implemented by `scan_type` and the group rows of `PacsPage` in
  `ui/pacs.py`; `series_of`, `stream_series`, `MultipartReader` and `split_multipart` in
  `pacs/dicomweb.py`; `RetrievedStudies`, `remove_stale_folders` and
  `retrieve_study` in
  `pacs/retrieve.py`; `open_pacs_studies` in `app/pacs.py`;
  `load_file(recent=False)` in `app/file_io.py`; the clean-up in
  `app/session.py`; and `pacsGroupOpen` in `ui/theme.py`.
