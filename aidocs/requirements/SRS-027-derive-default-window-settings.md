# SRS-027 — Derive default window settings

| Field | Value |
|---|---|
| **ID** | SRS-027 |
| **Category** | Image viewing |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/image_panel.py` |
| **Status** | Implemented |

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
| AC-027-8 | NaN and infinite values take no part: a non-finite Window Center or Window Width is unusable under AC-027-4, values are derived from the first frame's finite pixels only, and a NaN pixel renders as the bottom of the window. |

## Traceability

- Implemented by the window/level defaults block of `DicomImagePanel.load_dataset` and by `_auto_window`.
- Related: SRS-026 (interactive control), SRS-024 (photometric interpretation).
