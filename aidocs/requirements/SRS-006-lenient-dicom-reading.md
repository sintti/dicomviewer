# SRS-006 — Read non-conformant DICOM files leniently

| Field | Value |
|---|---|
| **ID** | SRS-006 |
| **Category** | File access |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/file_io.py` |
| **Status** | Implemented |

## Requirement

The system shall read DICOM files without requiring a conformant file preamble
or file meta information, so that files missing the "DICM" magic bytes or a
complete meta group can still be inspected.

## Rationale

Acquisition devices and export tools routinely emit files that deviate from the
Part 10 file format: raw datasets with no preamble, truncated meta groups,
private transfer syntaxes. A tag browser whose purpose is diagnosing such files
must be able to open them.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-006-1 | A DICOM file with a valid 128-byte preamble and "DICM" marker loads and its tags are displayed. |
| AC-006-2 | A raw dataset with no preamble and no file meta group loads and its tags are displayed. |
| AC-006-3 | A file whose meta group is present but incomplete loads, and any elements that can be decoded are displayed. |
| AC-006-4 | Reading is performed in pydicom's forced mode, so no exception is raised solely because of a missing preamble. |
| AC-006-5 | Reading the file and decoding its image (pixel data, rescale, colour conversion, PDF pages) run on a worker thread. The window keeps painting while they run; user input is held until they finish, so it cannot start a second operation mid-load. If they take longer than 400 ms, a modal "Opening <file name>…" busy dialog is shown until they finish. Every other filesystem access that opening a file makes also runs there: resolving the path, checking that it is a file, its size and the folder listing of SRS-008. |
| AC-006-6 | A request to open a file that arrives while another is being read is opened after it, not interleaved with it. |

## Traceability

- Implemented by `DicomViewerApp.load_file` via `pydicom.dcmread(path, force=True)`, run on a worker thread by `app/background.py` (`run_in_background`); the image is decoded there by `prepare_image` and shown by `DicomImagePanel.show_prepared`.
- AC-006-5 and AC-006-6 (audit P2 item 16) are verified by TC-OPEN-32 .. 36 and TC-IMG-62; the filesystem half of AC-006-5 (audit P2 item 17) by TC-OPEN-37.
- Related: SRS-013 (per-element decode resilience), SRS-007 (unreadable file reporting).
- Consequence: an arbitrary non-DICOM file will also load, presenting whatever the parser makes of its bytes.
