# SRS-027 — Derive default window settings

| Field | Value |
|---|---|
| **ID** | SRS-027 |
| **Category** | Image viewing |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/image_panel.py` |
| **Status** | Implemented with known deviations |

## Requirement

The system shall take the initial window centre and width from the dataset's own
Window Center and Window Width attributes when they are present and usable, and
shall otherwise derive them from the intensity range of the first frame.

## Rationale

A device records the window it considers diagnostically appropriate; honouring
it means the image opens looking the way the acquiring system intended. When
that guidance is absent, a full-range window is the neutral fallback that at
least shows all the data.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-027-1 | When both Window Center and Window Width are present and numeric, they are used as the initial values. |
| AC-027-2 | When either attribute is multi-valued, the first value of each is used. |
| AC-027-3 | When either attribute is absent, the values are derived from the first frame. |
| AC-027-4 | When either attribute is present but cannot be converted to a number, the values are derived from the first frame. |
| AC-027-5 | Derived values place the centre midway between the first frame's minimum and maximum. |
| AC-027-6 | The derived width is the difference between the first frame's maximum and minimum, floored at 1. |
| AC-027-7 | Defaults are computed only for grayscale datasets; colour datasets do not compute or display them. |
| AC-027-8 | A Window Center or Window Width that is NaN or infinite is treated as not numeric (AC-027-4), and derived values use only the first frame's finite pixel values; a frame with none derives a centre of 0.5 and a width of 1. |

## Known deviations

1. **The dataset window is applied to inverted MONOCHROME1 data.** The
   MONOCHROME1 inversion of SRS-024 runs before the Window Center and Window
   Width attributes are read, so for MONOCHROME1 images the device-supplied
   window of AC-027-1 is applied to values that have already been inverted and
   is therefore wrong. The derived fallback of AC-027-5 is unaffected, because
   it is computed from the inverted data. See code review finding M5.
2. **Rescale Slope and Rescale Intercept are never applied.** The attribute
   values of AC-027-1, which the DICOM standard defines in rescaled output
   units, are applied to unrescaled stored values. On modalities with a
   non-identity rescale, notably CT, the resulting display window is
   incorrect. See code review finding M1 and SRS-024 deviation 3.

## Robustness note

Multi-valued attributes are detected with an iterability test. A `str` is
iterable, so a Window Center arriving as a plain string is taken through the
multi-value path and yields the float of its first character rather than
triggering the AC-027-4 fallback. A value such as `"128.0"` therefore becomes
1.0 with no error raised.

## Traceability

- Implemented by the window/level defaults block of `DicomImagePanel.load_dataset` and by `_auto_window`.
- AC-027-8 (audit P1 item 12) is verified by TC-IMG-57, TC-IMG-58 and TC-OPEN-29.
- Related: SRS-026 (interactive control), SRS-024 (photometric interpretation).
- Amended by [SRS-071](SRS-071-voi-lut-and-actual-size.md): with no window, a VOI LUT Sequence gives the default window (its output range), and an enhanced image's window is read from its functional groups.
- Amended by [SRS-075](SRS-075-settings-dialog.md): with Initial window set to the full pixel range, a greyscale image opens windowed over its first frame's full range, with no VOI LUT, whatever the file gives.
- Amended by [SRS-077](SRS-077-pixel-probe-and-window-presets.md): opening another file in a slot keeps a user or modality window preset in force when it fits the new file's modality, before the file's own window; every window and VOI LUT the file gives is offered as a preset.
