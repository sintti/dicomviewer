# SRS-023 — Render pixel data as a viewable image

| Field | Value |
|---|---|
| **ID** | SRS-023 |
| **Category** | Image viewing |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/image_panel.py`, `dicomviewer/render/pixmap.py` |
| **Status** | Implemented with known deviation |

## Requirement

The system shall decode the pixel data of a loaded dataset and display it in the
Image tab, and shall report the reason in place when the pixel data cannot be
decoded.

## Rationale

Tag values alone cannot tell a user whether an image is what they expect. A
decode failure is itself diagnostic information and must be shown rather than
producing a blank panel.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-023-1 | A dataset with decodable pixel data displays the image in the Image tab. |
| AC-023-2 | A grayscale dataset is rendered as an 8-bit grayscale image after windowing per SRS-026. |
| AC-023-3 | A colour dataset with three samples per pixel is rendered in RGB. |
| AC-023-4 | A dataset whose pixel data raises during decoding displays the text `Cannot render image:` followed by the underlying error, in place of an image. |
| AC-023-5 | A dataset with no pixel data displays the `Cannot render image:` text of AC-023-4, because the absent pixel data raises during decoding. The string "No image data" set by the panel clear is shown only when a file is closed without another taking its place (Discard, SRS-009 AC-009-7); at the start of a load it is always overwritten. |
| AC-023-6 | Loading a new file clears the previous image and frame list and hides the frame and window/level controls before the new dataset is rendered. The window centre and width values themselves are not reset; they are recomputed for grayscale datasets per SRS-027. |
| AC-023-7 | A failure of the pixel data decode itself does not raise out of the load path; it is confined to the image panel and the tag tree still populates. |
| AC-023-8 | Before any dataset is loaded the panel shows the placeholder "Open a DICOM file" and "to view its image" on two lines, in grey. |
| AC-023-9 | Before decoding, the pixel data's decoded size is computed from the header (Rows × Columns × frames × samples per pixel × bytes per sample). Over 1 GB, the pixel data is not decoded: the panel says what the image declares and that only the tags are shown, and the rest of the file opens normally. |
| AC-023-10 | Colour samples wider than 8 bits are scaled from their Bits Stored range onto 0 to 255, rounded, rather than cut to their low byte. (Audit P3 item 24; TC-ROB-06.) |

## Known deviation

AC-023-7 holds only for the decode call. Frame splitting and pixmap construction
are unguarded, so a decoded array of unexpected rank raises out of the image
panel, through the load path, and aborts the remainder of the load, including
sector detection, the status bar update and the recent files update. See code
review finding S1 for the equivalent gap on the PDF path.

## Traceability

- Implemented by `DicomImagePanel.load_dataset`, `DicomImagePanel.clear`, `array_to_qpixmap`, and `render/limits.py` (AC-023-9).
- AC-023-9 (audit P1 item 8, pixel data part) is verified by TC-IMG-59 .. 61 and TC-OPEN-31.
- Related: SRS-024 (photometric interpretation), SRS-025 (frames), SRS-026 (windowing), SRS-029 (encapsulated PDF).
- Limitation: decoding runs on the user-interface thread with no progress indication. See code review finding P2.
