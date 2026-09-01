# D2 — Save writes in place; a failure mid-write destroys the original file

| | |
|---|---|
| **Severity** | Critical |
| **Category** | Data safety |
| **Requirement** | SRS-034 (Deviation — Known deviation 1) |
| **Source** | aidocs/code-review.md § Data safety |
| **Locked in by** | TC-SAVE-08 — xfail(strict) in tests/test_save.py; successful-save path covered by TC-SAVE-05/06/12 |
| **Status** | **Fixed** on branch `test-automation`; the linked test(s) now pass with the xfail marker removed |

## Symptom

If `Dataset.save_as` raises partway through the write (full disk, dropped network share, an element pydicom refuses to encode — see S3), the original file is left truncated or corrupted. There is no backup and no temp file to recover from.

## Mechanism

`_write_dataset()` calls `self._dataset.save_as(path)` directly on the target path, which opens the original for writing and truncates it before the new content is complete. The `except` shows a dialog, but the source is already gone.

## Impact

The one failure mode that can destroy a patient's original file. Realistically reachable via S3 (a `str` assigned to a `UN` element raises at encode time).

## Target fix

Write to a temp file in the same directory, then `os.replace()` onto the target. On failure, `unlink` the temp file so the original is byte-for-byte unchanged. ~10 lines in `_write_dataset()`.

## Verification

The linked test asserts the **fixed** behaviour and currently `xfail(strict=...)`s. When the fix
lands, that test flips to a real pass with no edit; a strict-xfail that starts passing fails the
suite, which is the signal the regression net is now guarding the fix.
