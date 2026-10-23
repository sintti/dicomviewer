# SRS-068 — Open ordinary images and PDFs beside the scans

| Field | Value |
|---|---|
| **ID** | SRS-068 |
| **Category** | Folder navigation |
| **Verification method** | Test |
| **Source** | `dicomviewer/core/paths.py`, `dicomviewer/render/plain.py`, `dicomviewer/render/pdf.py`, `dicomviewer/render/thumbnail.py`, `dicomviewer/app/file_io.py`, `dicomviewer/app/document.py`, `dicomviewer/app/slot.py`, `dicomviewer/app/window.py`, `dicomviewer/ui/image_panel.py`, `dicomviewer/ui/tool_rail.py` |
| **Status** | Implemented |

## Requirement

The system shall list ordinary images and PDFs in a folder beside its DICOM
files, with a square preview of each (a PDF's first page); shall open them
in a slot as it opens a scan, without window/level, DICOM tags or anything
else that only a DICOM file has; and shall offer on the tool rail only the
tools that apply to the active slot's file.

## Rationale

Step 24 of the UI redesign plan ("Images and PDFs"): "As a user, I want to
open ordinary images and PDFs from the same folder, so that I can keep
reports and photos together with the scans."

**Which files.** Images are `.png`, `.jpg`, `.jpeg`, `.bmp`, `.gif`,
`.tif`, `.tiff` and `.webp`; PDFs are `.pdf`; any case. They are told
apart by extension only: a file with no extension, or with `.dcm` or
`.dicom`, is read as DICOM as before (SRS-008). The folder list, the file
strip, the explorer and *File → Open* (a second filter, *Images and PDFs*)
take them.

**Previews.** An image's preview is the image, read scaled down, and a
PDF's is its first page, drawn small. Each is fitted into the square on
black as a scan's is. A file that cannot be read gets the warning mark
(SRS-051).

**Opening.** An image is read with Qt's image reader: turned upright as its
EXIF says, transparency on white, one RGB frame. One larger than the
viewer's decode limit (`MAX_DECODED_BYTES`) is refused. A PDF
(which must carry `%PDF-` in its first kilobyte) shows its pages as frames,
each drawn when reached, as an encapsulated PDF's are. Both are
colour, so there is no window/level. Neither has a dataset, so:

- the tags panel says "A PNG image has no DICOM tags." in place of tags;
- the header strip is empty;
- the Sector Analysis tab is hidden;
- Save and Save As are not offered, and *Export Encapsulated PDF* is not
  offered for a PDF that is already one;
- *Export Frame as PNG* still works.

The status bar says the path, size and what the file is ("PNG image", "PDF
document, 3 pages"), and the slot header names it in place of a series. A
file that cannot be read is reported as an unreadable DICOM file is
(SRS-007), and folder navigation steps past it.

**Tool rail.** For the active slot's file, *Window/Level* is offered only
for a greyscale image, and *Scroll* only for more than one frame or page.
A tool that does not apply is greyed out and its hint ends "(not for this
file)". With no file open, everything is offered as before. Rotate, flip,
invert and reset apply to everything.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-068-1 | Images and PDFs are listed with DICOM files and previewed in the strip; a PDF by its first page. |
| AC-068-2 | An image or PDF opens in a slot with no window/level, tags, header, sector analysis or Save; a PDF page by page; the status bar and slot header say what the file is. |
| AC-068-3 | The tool rail offers window/level only for a greyscale image and scroll only for more than one frame or page. A tool that does not apply is never the one in force: Pan stands in for it, and the tool last chosen comes back once it applies again. |

## Traceability

- Verified by `tests/test_images_pdfs.py`, `TC-PLAIN-01`, `TC-PLAIN-01b`,
  `TC-PLAIN-02`, `TC-PLAIN-03`, `TC-PLAIN-03b`, `TC-PLAIN-04`,
  `TC-PLAIN-05`; and `TC-BROW-04` in `tests/test_pure_helpers.py`, whose
  excluded example `preview.png` became `report.docx`.
- Implemented by `IMAGE_EXTS`, `PDF_EXTS`, `file_kind` and `is_browsable`
  in `core/paths.py`; `render/plain.py`; `PdfPages.render(fit=)` in
  `render/pdf.py`; `thumbnail_for_path` in `render/thumbnail.py`;
  `_open_plain` in `app/file_io.py`; `Document.kind` and `label`;
  `_show_applicable_tools` in `app/window.py`; `ImagePanel.windowable`; and
  `ToolRail.set_applicable`.
