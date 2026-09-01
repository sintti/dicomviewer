# L-SRS-014-017 — Limitation: an active tag filter is not re-applied after an edit

| | |
|---|---|
| **Severity** | Low (documented limitation) |
| **Category** | Usability |
| **Requirement** | SRS-014 / SRS-017 (Limitation) |
| **Source** | TEST_CASES.md § SRS-014 / SRS-017 |
| **Locked in by** | TC-EDIT-04 — xfail(strict) in tests/test_edit_integration.py |
| **Status** | **Fixed** on branch `test-automation`; the linked test(s) now pass with the xfail marker removed |

## Symptom

With a filter active, editing a value so it no longer matches leaves the row visible; new `Item i` rows created by an SQ edit appear regardless of the filter.

## Mechanism

`_on_edit_requested()` refreshes the row text and rebuilds SQ children but never re-runs `tag_tree.filter(...)`.

## Impact

The filtered view drifts out of sync with the filter after any edit.

## Target fix

Re-apply the current filter string at the end of `_on_edit_requested()`.

## Verification

The linked test asserts the **fixed** behaviour and currently `xfail(strict=...)`s. When the fix
lands, that test flips to a real pass with no edit; a strict-xfail that starts passing fails the
suite, which is the signal the regression net is now guarding the fix.
