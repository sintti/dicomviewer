# SRS-024 — Apply photometric interpretation

| Field | Value |
|---|---|
| **ID** | SRS-024 |
| **Category** | Image viewing |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/image_panel.py` |
| **Status** | Implemented with known deviations |

## Requirement

The system shall interpret the dataset's Photometric Interpretation attribute to
determine whether the image is grayscale or colour, shall invert MONOCHROME1
images so that low stored values render bright, and shall convert YBR colour
data to RGB before display.

## Rationale

Photometric Interpretation is what makes stored pixel values mean something.
MONOCHROME1 assigns white to the minimum stored value, the opposite of
MONOCHROME2, so rendering it without inversion produces a photographic
negative, and rendering YBR as RGB produces false colour; both look like an
image and are
wrong.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-024-1 | The attribute is read defensively: a missing value defaults to MONOCHROME2, a byte-string value is decoded, and surrounding whitespace is stripped. |
| AC-024-2 | MONOCHROME1 and MONOCHROME2 are treated as grayscale; the window and level controls are shown for them. |
| AC-024-3 | Any other value is treated as colour; the window and level controls are hidden. |
| AC-024-4 | A MONOCHROME1 image is inverted by subtracting each value from the maximum of the whole decoded array, taken before any frame splitting, so low stored values render bright. |
| AC-024-5 | A YBR_FULL or YBR_FULL_422 image is converted to RGB before display. |
| AC-024-6 | A dataset whose photometric interpretation is absent renders as MONOCHROME2 rather than failing. |
| AC-024-7 | A grayscale image's Rescale Slope and Intercept are applied before inversion and windowing, and the result keeps one copy of the image in memory: a whole-number rescale of integer data in the smallest signed integer type that holds the result and its inversion, a fractional rescale of 8- or 16-bit data in float32, anything else as pydicom computes it. Once the frames are a copy of their own, pydicom's cached decode of the pixel data is released. |

## Known deviations

1. **YBR conversion failures are silent.** The conversion is wrapped in a bare
   exception handler that discards the error, so AC-024-5 fails with no
   indication and the image renders in false colour. The import targets
   `pydicom.pixel_data_handlers.util`, relocated in pydicom 3, which makes the
   failure likely on a current install. See code review finding M3.
2. **PALETTE COLOR is not resolved.** It satisfies AC-024-3 and is classed as
   colour, but its colour lookup table is never applied, so palette indices are
   rendered as grayscale brightness. See code review finding M2.
3. ~~**The Modality LUT is not applied.**~~ Fixed (code review finding M1): the
   rescale is applied by `apply_rescale` per AC-024-7.

## Traceability

- Implemented in `prepare_image` (`ui/image_panel.py`) and `apply_rescale` (`render/pixmap.py`).
- AC-024-7 (audit P2 items 13 and 14) is verified by TC-A2P-08 .. 10, TC-IMG-63 and TC-IMG-64.
