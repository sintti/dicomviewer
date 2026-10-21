# SRS-045 — Export the encapsulated document and the displayed frames

| Field | Value |
|---|---|
| **ID** | SRS-045 |
| **Category** | Export |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/export.py`, `dicomviewer/core/export.py`, `dicomviewer/render/pdf.py`, `dicomviewer/render/pixmap.py`, `dicomviewer/ui/image_panel.py`, `dicomviewer/app/window.py`, `dicomviewer/app/file_io.py` |
| **Status** | Implemented |

## Requirement

The system shall write the open dataset's encapsulated PDF to a file exactly as
it was encapsulated, and shall write the frame on screen, or every frame, to PNG
files exactly as the Image tab displays them; shall offer each only when the
open file has something for it; and shall never write over the open DICOM file
or leave a partial file behind.

## Rationale

Before this, an encapsulated report could only be read inside the viewer, and a
frame could only be shared as a screenshot. Both are what people actually do
with a report and an image — forward it, attach it, put it in a slide — and
both were missing.

**The PDF byte for byte, not re-rendered.** The document is the report the
device produced; a verification tool that handed back a re-rendered, re-encoded
copy would be vouching for bytes it made itself. DICOM pads an odd-length value
with one NUL, so "as it was encapsulated" means trimming that pad: to
Encapsulated Document Length (0042,0015) when the file declares it, and
otherwise only a single NUL after the final `%%EOF`, which no PDF writer puts
there.

**Offered even when it will not render.** A document PyMuPDF cannot open may
open in another reader, and "take it out and look at it elsewhere" is the
natural next step after *Cannot open PDF*. What is *not* offered is a `.pdf`
that is not one: an encapsulated document with no `%PDF-` header in its first
kilobyte, the window PDF readers themselves search.

**The frame as displayed, not the stored values.** An 8-bit PNG cannot carry a
16-bit CT frame, and any choice of how to squeeze it is a window. The one the
reader has already chosen, on screen, is the only one that needs no
explanation. The export is a picture of what the viewer shows; the stored data
stays in the DICOM file, which is where anyone who needs it should get it.
Full resolution, though, never the viewport's scaled copy.

**PNG only.** It is lossless and every tool reads it. JPEG would add
compression artefacts to a medical image and a quality setting to explain.

**Pixels only.** The PNG carries no text chunks and no element value. Its name
defaults to the DICOM file's own, which the user already chose; nothing from
inside the dataset is written into it.

**Not an edit.** An export writes another file and leaves the open one and the
dataset alone, so it exists in both session modes of SRS-043. A read-only
session is exactly the one most likely to want the report out of its wrapper.

**Never over the open file.** The save dialog will happily accept the DICOM
file's own name; the command refuses it, because a PNG where a clinical file
used to be is the one outcome that cannot be undone.

**Deliberately excluded:** exporting the stored pixel values (16-bit PNG,
TIFF, NumPy), extracting compressed frames in their original encoding,
encapsulated documents other than PDF (CDA, STL, OBJ), binary private elements
that happen to hold an image or a PDF, and burnt-in annotations. Each is a
reasonable feature; none is what a user means by "save the report" or "save
this image".

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-045-1 | The File menu carries **Export Document as PDF…**, **Export Frame as PNG…** and **Export All Frames as PNG…** in both an editing and a read-only session. With no file open, none of them is enabled. |
| AC-045-2 | *Export Document as PDF* is enabled exactly when the open dataset is detected as an encapsulated PDF per SRS-029 and its Encapsulated Document holds `%PDF-` within its first 1024 bytes. It is enabled whether or not the document rendered. |
| AC-045-3 | The exported PDF is the Encapsulated Document byte for byte, ending at Encapsulated Document Length when that is present and within the value. When it is absent, one NUL byte that follows the final `%%EOF` (and any end-of-line after it) in an even-length value is removed; nothing else ever is. |
| AC-045-4 | An Encapsulated Document Length larger than the value exports the value whole and records a problem per SRS-042. |
| AC-045-5 | *Export Frame as PNG* is enabled when the Image tab shows at least one frame — decoded pixel data or a rendered PDF page — and *Export All Frames as PNG* when it shows more than one. Neither is enabled when the tab shows a render failure instead of a frame. |
| AC-045-6 | An exported frame is at the frame's full resolution, 8-bit grayscale for a grayscale frame and 8-bit RGB for a colour one, and each pixel is the pixel the display renders at the current window and level, MONOCHROME1 inversion and colour conversion included. |
| AC-045-7 | *Export Frame as PNG* exports the frame on screen, and offers it in the DICOM file's folder as `<name>.png` for a single-frame image or `<name>_frameNNN.png` for a frame of a multi-frame one, where `<name>` is the DICOM file's name without its extension. |
| AC-045-8 | *Export All Frames as PNG* writes one file per frame, in frame order, named `<name>_frameNNN.png` and numbered from 1, zero-padded to at least three digits and to as many as the frame count needs, into a folder the user chooses. If any of those files exists it asks once for the whole set, and a refusal writes nothing. |
| AC-045-9 | An exported PNG carries no text, iTXt, zTXt or EXIF chunk, and no element value from the dataset. |
| AC-045-10 | No export writes to the open DICOM file. A target that is that file — by name or through a link — is refused with a warning and recorded as a problem, and the file is unchanged; for *Export All Frames* the whole set is refused before any frame is written. |
| AC-045-11 | Each file is written through a temporary file beside it and then moved into place, so a failure leaves any existing file at the target unchanged and no temporary file behind; the failure is reported in a dialog and recorded as a problem. *Export All Frames* stops at the first failure and says which frame it reached and how many were written. A new file gets the permissions any new file in that folder would; a replaced one keeps its own. |
| AC-045-12 | A cancelled dialog writes nothing. A completed export is logged, naming what was written and where — the path redacted per SRS-042 — and confirmed in the status bar by file name. |
| AC-045-13 | An export does not change the dataset, the unsaved-changes state of SRS-022, or the open file on disk. |

## Traceability

- Verified by `tests/test_export.py`, `TC-EXP-01` … `TC-EXP-22`, each citing
  the acceptance criteria it covers. As with SRS-039 … SRS-043, these IDs live
  with the tests and not in [`../TEST_CASES.md`](../TEST_CASES.md), which is
  closed at Round 3.
- The document bytes: `dicomviewer.render.pdf.encapsulated_pdf_bytes`, beside
  the SRS-029 detection it builds on.
- The frame as displayed: `DicomImagePanel.frame_count`, `current_frame` and
  `frame_image`, which renders through
  `dicomviewer.render.pixmap.array_to_qimage` — the same function the display's
  pixmaps are made from, so the two cannot drift apart.
- Naming, the open-file check and the atomic write:
  `dicomviewer.core.export`, free of Qt and pydicom.
- The commands, their enabling and their dialogs:
  `dicomviewer.app.export.ExportMixin`; enabled after each load by
  `FileIoMixin.load_file`.
- Not gated by SRS-043. The mode decides whether the open file may change, and
  an export never changes it.

## Notes

**Why frames are rendered again rather than taken from the display cache.** The
cache holds `QPixmap`s, which Qt converts to the screen's 32-bit format; a
grayscale frame exported from one would be a 32-bit RGB PNG of grey pixels.
Rendering through the same function to a `QImage` keeps the 8-bit grayscale
format and costs one frame's windowing, which the display pays on every slider
tick anyway.

**One temp-and-replace, not two.** The save routine of SRS-034 has its own,
written around `Dataset.save_as`. The export's takes bytes. They could be one
helper; they are not yet, because changing the only code in the application
that writes DICOM files was not this requirement's business.

This requirement is the PDF and PNG half of feature idea 10 from
[`../FEATURE_IDEAS.md`](../FEATURE_IDEAS.md). The tag tree as CSV or DICOM
JSON, and the sector values as CSV, remain there.
