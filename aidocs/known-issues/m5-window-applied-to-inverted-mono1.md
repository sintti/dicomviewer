# M5 — The dataset's window settings are applied to inverted MONOCHROME1 data

| | |
|---|---|
| **Severity** | Major |
| **Category** | Medical correctness |
| **Requirement** | SRS-027 (Known deviation 1 + robustness note) |
| **Source** | aidocs/code-review.md § Medical correctness |
| **Locked in by** | TC-IMG-08, TC-IMG-14 — xfail(strict) in tests/test_image_panel.py. Inversion *direction* and the whole-array reference conform today — TC-IMG-02 / TC-IMG-09 / TC-IMG-55. |
| **Status** | **Fixed** on branch `test-automation`; the linked test(s) now pass with the xfail marker removed |

## Symptom

A MONOCHROME1 file that supplies `WindowCenter`/`WindowWidth` opens visibly mis-windowed. Separately, a `WindowCenter` that arrives as a bare `str` (e.g. "128.0") is treated as multi-value: its first character is parsed, giving `float("1") == 1.0` with no fallback.

## Mechanism

`arr = arr.max() - arr` (the MONOCHROME1 inversion) runs *before* the window attributes are read, so the device window is applied to inverted values. The multi-value check is `hasattr(x, "__iter__")`, which is True for `str`.

## Impact

Windowed MONOCHROME1 images (many CR/DX) open wrong; a string window value yields a nonsense window with no error.

## Target fix

Read the window before inversion (or invert alongside the data); replace the `hasattr(__iter__)` check with an explicit `MultiValue`/`list` check so a bare `str` triggers the AC-027-4 derived-window fallback.

## Verification

The linked test asserts the **fixed** behaviour and currently `xfail(strict=...)`s. When the fix
lands, that test flips to a real pass with no edit; a strict-xfail that starts passing fails the
suite, which is the signal the regression net is now guarding the fix.
