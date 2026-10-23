# SRS-063 — Search a PACS server's studies

| Field | Value |
|---|---|
| **ID** | SRS-063 |
| **Category** | PACS |
| **Verification method** | Test |
| **Source** | `dicomviewer/pacs/query.py`, `dicomviewer/pacs/dicomweb.py`, `dicomviewer/ui/pacs.py`, `dicomviewer/app/pacs.py`, `dicomviewer/ui/theme.py` |
| **Status** | Implemented |

## Requirement

The system shall let the user search the PACS server in use for studies by
patient name or ID, accession number, modality and study date, show the
studies found a page at a time, say plainly when nothing matched, when the
search failed and when the server is slow, keep the window usable while it
waits, and show the details of the study selected.

## Rationale

Step 19 of the UI redesign plan ("Search studies"), on the PACS board of the
design (`Viewer.dc.html`, mode `pacs`). Opening what is found is steps 20
and 21.

**The form.** Under the PACS heading, on `editor-bg` with a `border` line
under it, one row: *Patient name or ID*, *Accession number*, *Modality*
(Any, then CT, MR, OPT, OP, CR as on the board, and DX, US, MG, PT, NM, XA),
*Study date*, each with its label above in 12 px `fg-muted`, 28 px high,
then *Search* (filled) and *Clear*. Enter in a text field searches. Clear
empties the form and the results. The page opens with the cursor in the
patient field when there is a server to search.

**What is asked.** A QIDO-RS search, `GET {address}/studies`, with
`includefield` for the description, the series and image counts and the
institution:

- *Patient name or ID* is one field and QIDO-RS cannot ask for one or the
  other, so the search runs for `PatientName` and for `PatientID` and keeps
  each study once. The name matches from its start ("SMITH" finds
  "SMITH^JOHN") unless the user writes a `*` or `?` wildcard; the ID is
  sent as typed.
- *Accession number* as `AccessionNumber`, *Modality* as
  `ModalitiesInStudy`.
- *Study date* takes one day (`2026-10-01`), a range (`2026-10-01 –
  2026-10-22`; a hyphen, "to" or ".." also separate), or an open one
  (`2026-10-01 –`, `– 2026-10-22`), as `StudyDate`. Anything else is said
  under the form, with the format, and nothing is sent.
- A search names a patient, an accession number or a study date. An
  empty form, or a modality alone, would page through a large share of
  every patient's studies (and many servers refuse or time out on such a
  search), so it is not sent: the form says what to add.

**Pages.** 50 studies at a time for each patient key, by `offset` and
`limit`. While any key's last page was full, the footer offers *Load
more*; it says how many studies are shown. The order is the server's.
A page is fetched from a copy of where the search stands and only the
answer waited for moves the search on, so a page the user stopped waiting
for is asked for again by the next *Load more*, never skipped.

**The results.** The board's table: Patient, Patient ID, Study date, Mod.,
Description, Series, Images; headings in 11 px upper case, rows 36 px with a
`border` line under each, IDs and dates in the fixed-pitch face, the
modality in semibold, Series and Images to the right. The first study found
is selected.

**The selected study.** A 320 px panel beside the results on `chrome-bg`:
*Selected study*, the description in 15 px `fg-strong`, patient · date ·
modality, then Patient ID, Birth date, Sex, Accession number, Study date
and time, Modalities, Series, Images, Referring physician, Institution and
the Study UID, which can be selected and copied. A value the server did not
send shows "—". It says *Select a study to see its details.* while none is
selected. All of it comes from the search's answer: no further request.

**States.** In place of the table:

- before a search: what can be searched;
- while searching: *Searching {server}…* with *Stop*;
- after 2 s: *Still waiting for {server}…*, with *Stop*;
- nothing matched: *No studies match. Try fewer fields or a wider date range.*;
- failed: *Could not search.* with the reason (the same words as the
  connection test, SRS-062, and 400 for a search the server does not take),
  with *Try again*.

A page after the first says the same in the footer, keeping the studies
already shown, and its button becomes *Try again*. The heading's state says
*Connected* after a search answered, *Search failed* after one failed.

**Off the UI thread.** A search runs on a thread of its own and the page
stays usable; its answer comes back to the window as a signal. Stopping a
search, starting another, or choosing another server drops the earlier
answer when it comes. Choosing another server clears the results.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-063-1 | The form matches the PACS board: patient name or ID, accession number, modality, study date, Search and Clear, in one row. |
| AC-063-2 | Each field narrows the search as a QIDO-RS key; patient searches name and ID; a date it cannot read, or a search without a patient, accession number or date, is said and not sent. |
| AC-063-3 | The studies found fill the board's columns, and selecting one shows its details beside them. |
| AC-063-4 | Results load in pages, with Load more while the server has more. |
| AC-063-5 | Nothing found, a failed search and a slow server are each said in place of the results, with Try again or Stop. |
| AC-063-6 | The window stays usable while a search runs; a stopped or replaced search's answer is dropped, and a stopped page is fetched again rather than skipped. |

## Traceability

- Verified by `tests/test_pacs_search.py`, `TC-PSRCH-01`, `TC-PSRCH-01b`, `TC-PSRCH-04b`, `TC-PSRCH-06b`,
  `TC-PSRCH-02` … `TC-PSRCH-07`, against `tests/fake_dicomweb.py`, which
  matches patient name and ID, accession number, modality and date and
  answers a page at a time.
- Implemented by `StudyQuery`, `parse_date_range`, `Study` and
  `study_from_json` in `pacs/query.py`; `DicomWebClient.search_studies` and
  `StudySearch` (`fetch`, `commit`) in `pacs/dicomweb.py`; the form, results, states and
  details of `PacsPage` in `ui/pacs.py`; `search_pacs`, `load_more_pacs`
  and `stop_pacs_search` in `app/pacs.py`; and the `pacs*` names in
  `ui/theme.py`.
