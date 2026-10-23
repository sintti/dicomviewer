# SRS-028 — Fit the displayed image to the viewport

| Field | Value |
|---|---|
| **ID** | SRS-028 |
| **Category** | Image viewing |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/image_panel.py` |
| **Status** | Implemented |

## Requirement

The system shall scale the displayed frame to fit the available viewport while
preserving its aspect ratio, and shall rescale it when the panel is resized.

## Rationale

Acquired images range from thumbnails to many thousands of pixels across. Fitting
to the panel means the whole frame is visible without manual zooming, and
preserving aspect ratio keeps measurements visually proportionate.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-028-1 | The displayed frame is scaled to fit within the scroll area's viewport. |
| AC-028-2 | The aspect ratio of the source frame is preserved; the image is never stretched. |
| AC-028-3 | Scaling uses a smooth transformation rather than nearest-neighbour sampling. |
| AC-028-4 | Resizing the window or moving the splitter rescales the displayed frame to the new viewport size. |
| AC-028-5 | Changing frame or window settings redisplays at the current viewport size. |
| AC-028-6 | The image is centred within the scroll area. |
| AC-028-7 | When no frame is loaded, a resize does not raise. |
| AC-028-8 | Placeholder text styling is removed when a frame is displayed, so grey helper text does not persist over the image. |

## Traceability

- Implemented by `DicomImagePanel._update_display` and `DicomImagePanel.resizeEvent`.
- Scaling is applied to the rendered pixmap for display only; the underlying frame data is unmodified.
- Amended by [SRS-071](SRS-071-voi-lut-and-actual-size.md): View › Actual Size shows the image one image pixel to one screen point instead, and View › Fit to Window fits it again.
- Amended by [SRS-075](SRS-075-settings-dialog.md): with Image size on open set to actual size, an image opens at actual size rather than fitted.
