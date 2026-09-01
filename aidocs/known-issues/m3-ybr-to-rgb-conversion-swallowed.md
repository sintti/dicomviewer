# M3 — YBR→RGB is converted twice on pydicom 3, giving false colour

| | |
|---|---|
| **Severity** | Major |
| **Category** | Medical correctness |
| **Requirement** | SRS-024 (Known deviation 1) |
| **Source** | aidocs/code-review.md § Medical correctness |
| **Locked in by** | TC-IMG-51 — xfail(strict=False, version-dependent) in tests/test_image_panel.py. Classification/robustness conforms today — TC-IMG-56. |
| **Status** | **Fixed** on branch `test-automation`; the linked test(s) now pass with the xfail marker removed |

## Symptom

On pydicom 3 a `YBR_FULL` image renders in false colour with no error message.

## Mechanism

Investigated during the fix; the original diagnosis below was wrong in its details.

`load_dataset` called `convert_color_space` inside a `try` with a bare `except: pass`. The
suspicion was that the legacy `pydicom.pixel_data_handlers.util` import fails on pydicom 3 and the
failure is swallowed. It does not: on pydicom 3.0.2 that module is a working deprecation shim
re-exporting `pydicom.pixels.processing.convert_color_space`.

The real fault is a **double conversion**. pydicom 3's pixel backend decodes `YBR_FULL` /
`YBR_FULL_422` straight to RGB (`pixel_array`'s `as_rgb=True` default), so `ds.pixel_array` already
returns RGB. The app then ran YBR→RGB over data that was already RGB, and the second pass turned
pure red (255, 0, 0) into roughly (75, 0, 0). The `except: pass` is still a real defect -- it would
hide a genuine failure -- but it was not what produced the wrong colours here.

## Impact

Wrong colours, silently, on pydicom 3. Confirmed on 3.0.2 in this repo's venv.

## Target fix

Module-scope import with a `pydicom.pixels` fallback; convert only when the decoder has not
already done so; and surface an in-place error on conversion failure instead of `except: pass`.

## Verification

The linked test asserts the **fixed** behaviour and currently `xfail(strict=...)`s. When the fix
lands, that test flips to a real pass with no edit; a strict-xfail that starts passing fails the
suite, which is the signal the regression net is now guarding the fix.
