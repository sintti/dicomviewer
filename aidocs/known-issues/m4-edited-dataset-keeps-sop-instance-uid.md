# M4 — Edited datasets keep the original SOP Instance UID

| | |
|---|---|
| **Severity** | Minor (policy) |
| **Category** | Medical correctness |
| **Requirement** | SRS-034 (Known deviation 3) |
| **Source** | aidocs/code-review.md § Medical correctness |
| **Locked in by** | TC-SAVE-16 — xfail(strict) in tests/test_save.py |
| **Status** | Open — **deferred**: the UID policy is a requirements decision, not a code choice. TC-SAVE-16 stays `xfail(strict=True)` until the requirements owner rules |

## Symptom

Edit a measurement, Save, re-read: the written file carries the same `SOPInstanceUID` as the original despite different content — two instances with one identity.

## Mechanism

Nothing in the save path regenerates the UID or records provenance.

## Impact

Downstream PACS / archival systems that key on `SOPInstanceUID` cannot distinguish the edited instance from the original. Rated Minor by the code review but P1 by the test plan because the requirement status is Deviation.

## Target fix

On first modification, generate a new `SOPInstanceUID` and record the original in a Source Image / Derivation sequence — or document an explicit in-place correction policy in the README and retire this case.

## Verification

The linked test asserts the **fixed** behaviour and currently `xfail(strict=...)`s. When the fix
lands, that test flips to a real pass with no edit; a strict-xfail that starts passing fails the
suite, which is the signal the regression net is now guarding the fix.
