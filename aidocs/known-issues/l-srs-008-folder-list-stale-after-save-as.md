# L-SRS-008 — Limitation: the folder sibling list is not rebuilt after Save As to another directory

| | |
|---|---|
| **Severity** | Low (documented limitation) |
| **Category** | Usability |
| **Requirement** | SRS-008 (Limitation) |
| **Source** | aidocs/code-review.md / TEST_CASES.md § SRS-008 |
| **Locked in by** | TC-FOLDER-09 — xfail(strict) in tests/test_folder_browse.py; Save As success itself is covered by TC-SAVE-12 |
| **Status** | **Fixed** on branch `test-automation`; the linked test(s) now pass with the xfail marker removed |

## Symptom

After Save As into a different folder, `current_file` points at the new location but the ◀/▶ sibling list, the `n / N` indicator and the prev/next targets still refer to the original folder.

## Mechanism

`_scan_folder()` is only called from `load_file()`, never from `_write_dataset()`.

## Impact

Confusing navigation state after a Save As; ◀/▶ jump back into the old directory.

## Target fix

Have Save As rescan the new containing folder, or invalidate the indicator/targets until the next `load_file`.

## Verification

The linked test asserts the **fixed** behaviour and currently `xfail(strict=...)`s. When the fix
lands, that test flips to a real pass with no edit; a strict-xfail that starts passing fails the
suite, which is the signal the regression net is now guarding the fix.
