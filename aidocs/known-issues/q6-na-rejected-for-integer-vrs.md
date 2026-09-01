# Q6 — `n/a` is accepted for DS/FL/FD but rejected for the integer VRs

| | |
|---|---|
| **Severity** | Minor |
| **Category** | Code quality |
| **Requirement** | SRS-019 (Known deviation) |
| **Source** | aidocs/code-review.md § Code quality |
| **Locked in by** | TC-PARSE-12 — xfail(strict) in tests/test_pure_helpers.py; the DS/FL/FD path is covered by TC-PARSE-13 |
| **Status** | **Fixed** on branch `test-automation`; the linked test(s) now pass with the xfail marker removed |

## Symptom

`parse_edit_str("n/a", "IS")` raises (and any `IS`/`SL`/`SS`/`UL`/`US` sector or tag edited to `n/a` fails) where the same input on a `DS` VR is accepted as the marker string.

## Mechanism

The integer branch of `parse_edit_str` is `[int(p) for p in parts if p]` with no `_is_na` check; the float branch has one.

## Impact

Inconsistent handling of the device "missing measurement" marker across VR families.

## Target fix

Add the `_is_na` → `NA_VALUE` short-circuit to the integer branch, matching the float branch.

## Verification

The linked test asserts the **fixed** behaviour and currently `xfail(strict=...)`s. When the fix
lands, that test flips to a real pass with no edit; a strict-xfail that starts passing fails the
suite, which is the signal the regression net is now guarding the fix.
