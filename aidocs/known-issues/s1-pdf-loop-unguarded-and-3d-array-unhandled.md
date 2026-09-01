# S1 — The PDF render loop is unguarded and leaks the document on any error; a 3-D array under one declared frame raises

| | |
|---|---|
| **Severity** | Major |
| **Category** | Stability |
| **Requirement** | SRS-029 (Known deviation) / SRS-025 (Known deviation) |
| **Source** | aidocs/code-review.md § Security & privacy |
| **Locked in by** | TC-IMG-45 (PDF) and TC-IMG-21 (3-D array) — xfail(strict) in tests/test_image_panel.py; happy-path multi-page render is TC-IMG-40 |
| **Status** | **Fixed** on branch `test-automation`; the linked test(s) now pass with the xfail marker removed |

## Symptom

If PyMuPDF rasterising one page of an encapsulated PDF raises, the exception propagates out of `load_dataset` / `load_file`, `doc.close()` is skipped (MuPDF document leaked), and the rest of the load (sector detection, status bar, recent files) never runs. Separately, a dataset with `NumberOfFrames=1` but a 3-D grayscale `pixel_array` is passed on as one frame and the renderer's two-dimension unpack raises unguarded.

## Mechanism

The `for page in doc:` loop in `_load_pdf` is outside any `try`, and `doc` is closed by an explicit `doc.close()` that the raise skips. `load_dataset`'s frame-split logic only special-cases the `NumberOfFrames > 1` rank mismatch.

## Impact

One malformed page or one unusual array rank takes the whole load down and leaves a resource leak.

## Target fix

Catch per-page failures; use `with fitz.open(...)` so the document closes on every path; show an in-place message and let the rest of the load proceed. Detect the 1-declared-frame rank mismatch the same way the >1 case is handled.

## Verification

The linked test asserts the **fixed** behaviour and currently `xfail(strict=...)`s. When the fix
lands, that test flips to a real pass with no edit; a strict-xfail that starts passing fails the
suite, which is the signal the regression net is now guarding the fix.
