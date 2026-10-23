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

## Traceability

- Implemented by `DicomImagePanel._setup_ui`, `_init_wl_controls`, `_on_wc_changed`, `_on_ww_changed`, the grayscale branch of `array_to_qpixmap` and `window_to_uint8`.
- Related: SRS-027 (initial values), SRS-024 (deviation 3: the Modality LUT is not applied, so these values operate on stored rather than rescaled units).
- Each slider movement re-renders only the displayed frame (code review finding P1, fixed). Integer frames of up to 16 bits are windowed through a 2⁸- or 2¹⁶-entry lookup table built per window, which gives the same bytes as AC-026-3's per-pixel arithmetic in about half the time per step on a 4096 × 4096 image (audit P2 item 13; TC-A2P-07). A whole-number Rescale Slope/Intercept is applied in integers so CT data takes that path too (TC-A2P-08, TC-A2P-09).
- Amended by [SRS-077](SRS-077-pixel-probe-and-window-presets.md): a preset combo stands at the left of the sliders, and moving a slider marks the window Custom.
