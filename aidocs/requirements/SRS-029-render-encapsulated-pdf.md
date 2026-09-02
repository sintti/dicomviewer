# SRS-029 — Render encapsulated PDF documents

| Field | Value |
|---|---|
| **ID** | SRS-029 |
| **Category** | Image viewing |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/image_panel.py`, `dicomviewer/render/pdf.py` |
| **Status** | Implemented with known deviation |

## Requirement

The system shall detect a dataset carrying an encapsulated PDF document, shall
render each page of that document as a frame in the Image tab in preference to
any pixel data, and shall report in place any failure to extract or open it.

## Rationale

Ophthalmic and cardiology reports are frequently distributed as an encapsulated
PDF inside a DICOM wrapper. Such a dataset usually has no pixel data at all, so
the report is invisible unless the PDF itself is rendered.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-029-1 | A dataset whose SOP Class UID is `1.2.840.10008.5.1.4.1.1.104.1` is detected as an encapsulated PDF. |
| AC-029-2 | A dataset whose MIME Type of Encapsulated Document contains `pdf`, in any letter case, is detected as an encapsulated PDF. |
| AC-029-3 | A dataset whose Encapsulated Document begins with the bytes `%PDF` is detected as an encapsulated PDF, even when neither of the above applies. |
| AC-029-4 | Detection precedes pixel-data decoding, so a detected PDF is rendered instead of any pixel data present. |
| AC-029-5 | Each page of the document is rendered as one frame, at twice nominal scale, in document order. |
| AC-029-6 | The pages are navigable using the frame controls of SRS-025, and the frame indicator reports the page count. |
| AC-029-7 | Encapsulated document data that cannot be extracted displays `Cannot extract PDF data:` followed by the error. |
| AC-029-8 | Data that is not openable as a PDF displays `Cannot open PDF:` followed by the error. |
| AC-029-9 | A document that opens but yields no renderable pages displays "PDF contains no renderable pages." |
| AC-029-10 | Rendered pages are treated as colour, so the window and level controls remain hidden. |

## Known deviation

The page render loop sits outside any exception handler, so any failure during
rendering escapes the load path instead of being reported per AC-029-7 or
AC-029-8, aborting the remainder of the file load. The document is closed by a
bare call after the loop rather than in a `finally` block, so the same failure
also leaks the open PyMuPDF document.

The reshape hardcodes three channels, which is safe as written only because the
render call omits a colour space argument and PyMuPDF therefore defaults to RGB.
It is an undocumented coupling: adding a colour space argument, or any future
change to that default, breaks the reshape. See code review finding S1.

## Traceability

- Implemented by `DicomImagePanel._is_encapsulated_pdf` and `DicomImagePanel._load_pdf`, using PyMuPDF.
- Limitation: every page is rendered and retained at load time with no page-count limit. See code review finding P2.
