# S3 — Sector write-back always assigns `str` to an element the read path expects may hold `bytes`

| | |
|---|---|
| **Severity** | Critical (compounds D2) |
| **Category** | Stability / Data safety |
| **Requirement** | SRS-032 (Known deviation 3) |
| **Source** | aidocs/code-review.md § Security & privacy |
| **Locked in by** | TC-SPANEL-11, TC-SAVE-15, TC-E2E-08 (un_vr) — xfail(strict) in tests/test_sector_panel.py / tests/test_save.py / tests/test_e2e.py |
| **Status** | **Fixed** on branch `test-automation`; the linked test(s) now pass with the xfail marker removed |

## Symptom

After a sector edit, `(3F93,1023)` holds a `str` (`json.dumps(...)`), regardless of whether it was read as `UN`/`bytes`. Saving that dataset is liable to raise at encode time; if it writes, the element's stored type has silently changed.

## Mechanism

Both read sites accept either type (`json.loads(raw if isinstance(raw, str) else raw.decode())`), a clear signal the element arrives as `bytes` in the wild (private tags with no dictionary entry are read with VR `UN`). The write is unconditional: `json_elem.value = json.dumps(data)`.

## Impact

A `str`→`UN` write raising inside `save_as` is precisely the mid-write failure that D2 turns into original-file destruction.

## Target fix

Capture `was_bytes = isinstance(raw, bytes)` on read; on write do `payload.encode()` when it was, so the element keeps its VR and type and `save_as` succeeds.

## Verification

The linked test asserts the **fixed** behaviour and currently `xfail(strict=...)`s. When the fix
lands, that test flips to a real pass with no edit; a strict-xfail that starts passing fails the
suite, which is the signal the regression net is now guarding the fix.
