# P1 — Every window/level slider tick re-windows and re-encodes every frame in the series

| | |
|---|---|
| **Severity** | Major (performance) |
| **Category** | Performance |
| **Requirement** | SRS-026 (limitation — no functional AC) |
| **Source** | aidocs/code-review.md § Performance |
| **Locked in by** | TC-IMG-35 — xfail(strict) in tests/test_image_panel.py |
| **Status** | **Fixed** on branch `test-automation`; the linked test(s) now pass with the xfail marker removed |

## Symptom

Dragging the Center or Width slider on a 20-frame series triggers ~20 `array_to_qpixmap` passes per tick. On large multi-frame data the sliders are effectively unusable.

## Mechanism

`_rebuild_pixmaps()` rebuilds the pixmap for every entry of `_raw_frames` on every `valueChanged`.

## Impact

Unusable W/L interaction on cine / volume data; also doubles resident memory (all frame pixmaps held).

## Target fix

Make the pixmap cache lazy and per-frame: one slider tick triggers exactly one windowing pass (the displayed frame). This case is the machine check for whether P1 is fixed.

## Verification

The linked test asserts the **fixed** behaviour and currently `xfail(strict=...)`s. When the fix
lands, that test flips to a real pass with no edit; a strict-xfail that starts passing fails the
suite, which is the signal the regression net is now guarding the fix.
