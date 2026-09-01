# M2 — PALETTE COLOR images render as raw palette indices in grayscale

| | |
|---|---|
| **Severity** | Major |
| **Category** | Medical correctness |
| **Requirement** | SRS-024 (Known deviation 2) |
| **Source** | aidocs/code-review.md § Medical correctness |
| **Locked in by** | TC-IMG-52 and TC-A2P-04 — xfail(strict) in tests/test_image_panel.py / tests/test_rendering_math.py. Classification (colour, W/L hidden) conforms today — TC-IMG-54. |
| **Status** | **Fixed** on branch `test-automation`; the linked test(s) now pass with the xfail marker removed |

## Symptom

A `PALETTE COLOR` dataset renders as a grayscale image whose pixel values are the raw palette indices, not the LUT colours. Relatedly, a single-channel array passed on the colour branch is painted as grayscale indices instead of being rejected.

## Mechanism

The colour LUT (`apply_color_lut`) is never invoked. The 2-D index array falls through `array_to_qpixmap` to `Format_Grayscale8`.

## Impact

False-colour / wrong-image display for any palette-indexed data.

## Target fix

Run `apply_color_lut(arr, ds)` for `PALETTE COLOR` before the renderer and treat the result as RGB; have `array_to_qpixmap` reject a single-channel array when `is_color` is True.

## Verification

The linked test asserts the **fixed** behaviour and currently `xfail(strict=...)`s. When the fix
lands, that test flips to a real pass with no edit; a strict-xfail that starts passing fails the
suite, which is the signal the regression net is now guarding the fix.
