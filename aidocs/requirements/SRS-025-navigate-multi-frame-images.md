# SRS-025 — Navigate multi-frame images

| Field | Value |
|---|---|
| **ID** | SRS-025 |
| **Category** | Image viewing |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/image_panel.py` |
| **Status** | Implemented with known deviation |

## Requirement

The system shall split multi-frame pixel data into individual frames and shall
provide controls to step to the previous and next frame, showing the current
position within the series.

## Rationale

OCT volumes, cine loops and multi-slice acquisitions carry many frames in one
file. Without per-frame navigation only the first would ever be seen.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-025-1 | Number of Frames is read from the dataset and coerced to an integer; a missing or non-numeric value is treated as 1. |
| AC-025-2 | A grayscale dataset declaring more than one frame whose decoded array is three-dimensional is split into one frame per element of the array's first axis, which need not equal the declared frame count. |
| AC-025-3 | A dataset declaring more than one frame whose decoded array is four-dimensional is split along its first axis, unconditionally; unlike the three-dimensional case this branch does not test whether the dataset is colour. |
| AC-025-4 | A dataset declaring one frame is presented as a single frame. |
| AC-025-5 | A dataset declaring more than one frame whose decoded array has an unexpected rank is presented as a single frame rather than failing. |
| AC-025-6 | The navigation controls are visible only when more than one frame is present. |
| AC-025-7 | The frame indicator reads `Frame n / N` using 1-based numbering. |
| AC-025-8 | The previous control is disabled on the first frame and the next control on the last. |
| AC-025-9 | Activating previous or next displays the adjacent frame and updates the indicator. |
| AC-025-10 | A frame index outside the valid range is clamped to the nearest valid frame rather than raising. |
| AC-025-11 | The first frame is displayed automatically once the dataset is loaded. |
| AC-025-12 | Rendered frames are kept so that returning to one is immediate, up to 256 MB for the open image; past that the least recently shown frame is dropped and rendered again if it is shown again. The frame on screen is always kept. |

## Known deviation

A dataset that declares a single frame but decodes to a three-dimensional
grayscale array is not detected. It is passed on as one frame and then raises
during rendering, because the renderer unpacks exactly two dimensions. The
frame-count mismatch handling of AC-025-5 covers only the case where more than
one frame is declared. See SRS-023 and code review finding S1.

## Traceability

- Implemented by the frame-splitting block of `DicomImagePanel.load_dataset`, and by `_show_frame`, `_prev_frame`, `_next_frame`.
- The same frame mechanism carries the pages of an encapsulated PDF, per SRS-029.
- AC-025-12 (audit P2 item 15) is implemented by `render.pixmap._FramePixmaps` and `MAX_CACHED_PIXMAP_BYTES`, and verified by TC-IMG-65 and TC-IMG-66.
