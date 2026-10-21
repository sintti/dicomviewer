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
| AC-029-5 | Each page of the document is one frame, in document order, drawn when it is first shown rather than at load: at twice nominal scale, or smaller where that would exceed `MAX_PAGE_PIXELS` (40 million pixels), so a page declaring an enormous size is drawn within that budget. |
| AC-029-6 | The pages are navigable using the frame controls of SRS-025, and the frame indicator reports the page count. |
| AC-029-7 | Encapsulated document data that cannot be extracted displays `Cannot extract PDF data:` followed by the error. |
| AC-029-8 | Data that is not openable as a PDF displays `Cannot open PDF:` followed by the error. |
| AC-029-9 | A document that opens but yields no renderable pages displays "PDF contains no renderable pages." |
| AC-029-10 | Rendered pages are treated as colour, so the window and level controls remain hidden. |
| AC-029-11 | At most `MAX_PDF_PAGES` (1,000) pages are offered; a document with more offers its first 1,000, and the frame indicator says how many it has, e.g. `Frame 1 / 1000 (of 5,000 pages)`. |
| AC-029-12 | A page that cannot be drawn displays `Frame N could not be rendered:` followed by the error when it is reached; the other pages, and the frame controls, remain usable. |

## Known deviation

None. The deviations first recorded here (an unguarded render loop that leaked
the document, and a three-channel reshape coupled to an undocumented default,
code review finding S1) went with the PyMuPDF renderer. The colour order is now
asked for explicitly and tested (TC-PDF-01).

## Traceability

- Implemented by `is_encapsulated_pdf` and `PdfPages` (`render/pdf.py`), `prepare_image` and `DicomImagePanel.show_prepared`, using pypdfium2 (PDFium; BSD-3-Clause / Apache-2.0), which replaced PyMuPDF (AGPL-3.0) so the application can be released under a permissive licence.
- AC-029-5, 11 and 12 (audit P1 item 8, PDF half; code review finding P2) are verified by TC-PDF-01 .. 05 and TC-IMG-45.
