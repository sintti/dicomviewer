# M3 — YBR→RGB conversion failure is swallowed, via the legacy pydicom import path

| | |
|---|---|
| **Severity** | Major |
| **Category** | Medical correctness |
| **Requirement** | SRS-024 (Known deviation 1) |
| **Source** | aidocs/code-review.md § Medical correctness |
| **Locked in by** | TC-IMG-51 — xfail(strict=False, version-dependent) in tests/test_image_panel.py. Classification/robustness conforms today — TC-IMG-56. |
| **Status** | Open — automated test asserts the post-fix target and is `xfail` until then |

## Symptom

On pydicom 3 a `YBR_FULL` image renders in false colour with no error message.

## Mechanism

`load_dataset` does `from pydicom.pixel_data_handlers.util import convert_color_space` inside a `try` whose `except: pass` swallows any failure. That module is deprecated/relocated to `pydicom.pixels` on pydicom 3, so the import or the call fails and the raw YBR bytes are shown as RGB.

## Impact

Wrong colours, silently, on a pydicom version bump. Confirmed still failing on the 3.0.2 deprecation shim in this repo's venv.

## Target fix

Module-scope import with a `pydicom.pixels` fallback; surface an in-place error on conversion failure instead of `except: pass`.

## Verification

The linked test asserts the **fixed** behaviour and currently `xfail(strict=...)`s. When the fix
lands, that test flips to a real pass with no edit; a strict-xfail that starts passing fails the
suite, which is the signal the regression net is now guarding the fix.
