# M1 — Rescale Slope/Intercept is never applied — stored window settings used in the wrong value space

| | |
|---|---|
| **Severity** | Major |
| **Category** | Medical correctness |
| **Requirement** | SRS-024 (Known deviation 3) / SRS-027 (deviation 2) |
| **Source** | aidocs/code-review.md § Medical correctness |
| **Locked in by** | TC-IMG-53 — xfail(strict) in tests/test_image_panel.py |
| **Status** | **Fixed** on branch `test-automation`; the linked test(s) now pass with the xfail marker removed |

## Symptom

A CT frame with `RescaleIntercept=-1024`, `RescaleSlope=1` and a Hounsfield soft-tissue window (`WindowCenter=40`, `WindowWidth=400`) renders with the window applied to raw stored values (~1064), landing far outside the intended range. The image displays and looks plausible but is wrong.

## Mechanism

`RescaleSlope` / `RescaleIntercept` appear nowhere in the load or render path. The dataset window and the sliders both operate on raw stored pixel values.

## Impact

Every rescaled modality (CT especially) opens mis-windowed. A plausible-looking but wrong image is the worst failure mode for a viewer.

## Target fix

Apply `slope * arr + intercept` (or `apply_modality_lut`) once at load, before `_raw_frames` is built, so the dataset window and the sliders both work in rescaled (Hounsfield) units.

## Verification

The linked test asserts the **fixed** behaviour and currently `xfail(strict=...)`s. When the fix
lands, that test flips to a real pass with no edit; a strict-xfail that starts passing fails the
suite, which is the signal the regression net is now guarding the fix.
