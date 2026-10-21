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
| AC-024-7 | The MONOCHROME1 inversion holds no second copy of the image: the decoded frames keep their stored values and each is inverted as it is windowed, giving the same pixels as inverting the data first. Integer data is inverted in a type wide enough that a full-range signed image does not wrap. |

## Known deviations

1. **YBR conversion failures are silent.** The conversion is wrapped in a bare
   exception handler that discards the error, so AC-024-5 fails with no
   indication and the image renders in false colour. The import targets
   `pydicom.pixel_data_handlers.util`, relocated in pydicom 3, which makes the
   failure likely on a current install. See code review finding M3.
2. **PALETTE COLOR is not resolved.** It satisfies AC-024-3 and is classed as
   colour, but its colour lookup table is never applied, so palette indices are
   rendered as grayscale brightness. See code review finding M2.
3. **The Modality LUT is not applied.** Rescale Slope and Rescale Intercept are
   not read anywhere, so stored values are windowed in the wrong value space on
   rescaled modalities. See code review finding M1 and SRS-027.

## Traceability

- Implemented in `DicomImagePanel.load_dataset`.
- AC-024-7 (audit P2 item 14) is verified by TC-IMG-63, TC-IMG-64 and TC-IMG-64b; the inversion itself is `render.pixmap.inverted`, applied by `window_to_uint8` to the lookup table's codes, or to one frame at a time off the table path.
