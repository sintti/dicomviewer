# SRS-026 — Provide window centre and width controls

| Field | Value |
|---|---|
| **ID** | SRS-026 |
| **Category** | Image viewing |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/image_panel.py`, `dicomviewer/render/pixmap.py` |
| **Status** | Implemented |

## Requirement

The system shall provide sliders that set the window centre and window width
applied to grayscale images, shall re-render the displayed image as either is
changed, and shall show the current numeric value of each.

## Rationale

A 12- or 16-bit acquisition cannot be shown meaningfully on an 8-bit display
without a windowing transform, and the clinically useful window depends on what
the user is looking for. Interactive control is the standard mechanism.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-026-1 | The window and level controls are shown for grayscale datasets and hidden for colour datasets and when no image is loaded. |
| AC-026-2 | Two horizontal sliders are provided, labelled `Center:` and `Width:`, each with a numeric read-out of its current value. |
| AC-026-3 | Grayscale rendering maps the value range from centre minus half the width, through centre plus half the width, onto 0 to 255, clamping values outside that range to the endpoints. |
| AC-026-4 | The rendering divisor is floored at 1, so a width of zero cannot cause a division by zero. |
| AC-026-5 | Moving either slider updates its read-out and re-renders the displayed image. |
| AC-026-6 | A width supplied by the width slider is floored at 1 before use. A width taken from the dataset is not floored; a dataset width of 0 is guarded only by the rendering divisor of AC-026-4. |
| AC-026-7 | The centre slider spans the initial centre plus and minus a span of at least 1000, or three times the initial width if that is larger. |
| AC-026-8 | The width slider spans 1 to four times the initial width. |
| AC-026-9 | Setting the initial slider positions does not itself trigger a re-render. |
| AC-026-10 | A window whose slider range would exceed what a slider holds (a signed 32-bit integer) still opens: the slider positions and ranges are clamped to that limit, and the image is rendered with its unclamped window. |

## Traceability

- Implemented by `DicomImagePanel._setup_ui`, `_init_wl_controls`, `_on_wc_changed`, `_on_ww_changed`, and the grayscale branch of `array_to_qpixmap`.
- Related: SRS-027 (initial values), SRS-024 (the Modality LUT is applied first, so these values are in rescaled units).
