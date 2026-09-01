# D3 — Sector edits can silently no-op, and a failed write-back desynchronises the wheel

| | |
|---|---|
| **Severity** | Critical |
| **Category** | Data safety |
| **Requirement** | SRS-032 (Deviation — Known deviations 1 & 2) |
| **Source** | aidocs/code-review.md § Data safety |
| **Locked in by** | TC-SPANEL-09, TC-SPANEL-10 — xfail(strict) in tests/test_sector_panel.py; the Save Failed dialog itself is covered positively by TC-SPANEL-13 |
| **Status** | **Fixed** on branch `test-automation`; the linked test(s) now pass with the xfail marker removed |

## Symptom

(1) If a wheel was populated but has no originating tag recorded (`item_idx` is None / `json_keys` empty), editing a sector repaints the wheel to the new value and then returns silently — no write-back, no `data_modified`, no message. The user believes an edit was saved that was not. (2) If the JSON write-back raises, the wheel already shows the new value while the dataset still holds the old one.

## Mechanism

`_edit_sector()` calls `widget.set_values(...)` (repaint) *before* it attempts the `(3F93,1023)` JSON write, and its early-return for the no-tag case is a bare `return` after the repaint.

## Impact

Display and stored data diverge; the next Save would persist the stale value. In the no-tag case the user has no signal at all that nothing was saved.

## Target fix

Attempt the write first and repaint only on success. For the no-tag case, show an explicit "this wheel is not backed by an editable tag" message and do not repaint.

## Verification

The linked test asserts the **fixed** behaviour and currently `xfail(strict=...)`s. When the fix
lands, that test flips to a real pass with no edit; a strict-xfail that starts passing fails the
suite, which is the signal the regression net is now guarding the fix.
