# P3 — float64 intermediates and an avoidable full buffer copy per windowing pass

| | |
|---|---|
| **Severity** | Minor (performance, non-gating) |
| **Category** | Performance |
| **Requirement** | — (no requirement; Phase 7 guard) |
| **Source** | aidocs/code-review.md § Performance |
| **Locked in by** | TC-A2P-06 — xfail(strict) in tests/test_rendering_math.py |
| **Status** | **Fixed** on branch `test-automation`; the linked test(s) now pass with the xfail marker removed |

## Symptom

`array_to_qpixmap` and `_auto_window` cast pixel data to float64 where float32 is ample for an 8-bit output.

## Mechanism

`arr.astype(float)` promotes to float64 (8 bytes/pixel). On a 4096×4096 image that is ~134 MB of transient allocation per pass, compounding with P1. `_auto_window` casts purely to call `.min()`/`.max()`, which don't need it.

## Impact

Memory pressure and GC churn on large images. Not release-gating.

## Target fix

Use `np.float32` intermediates; drop the cast in `_auto_window`.

## Verification

The linked test asserts the **fixed** behaviour and currently `xfail(strict=...)`s. When the fix
lands, that test flips to a real pass with no edit; a strict-xfail that starts passing fails the
suite, which is the signal the regression net is now guarding the fix.
