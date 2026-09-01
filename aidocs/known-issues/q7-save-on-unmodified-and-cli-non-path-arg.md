# Q7 — Save is offered on an unmodified file; a non-path CLI argument pops a dialog at startup

| | |
|---|---|
| **Severity** | Minor |
| **Category** | Code quality |
| **Requirement** | SRS-034 (Known deviation 2) / SRS-003 (Known deviation) |
| **Source** | aidocs/code-review.md § Code quality ("Assorted small things") |
| **Locked in by** | TC-SAVE-04 and TC-OPEN-27 / TC-E2E-11 — xfail(strict) in tests/test_save.py / tests/test_open.py / tests/test_e2e.py |
| **Status** | **Fixed** on branch `test-automation`; the linked test(s) now pass with the xfail marker removed |

## Symptom

(1) `save_action` is enabled on a freshly loaded, never-edited file and Save rewrites the original for no reason. (2) `python main.py -psn_0_123` (a bogus non-path token, e.g. from macOS LaunchServices) is passed straight to `load_file`, which pops a "File Not Found" dialog before the window is usable.

## Mechanism

`save_action` is not gated on `_modified`. `main()` does `window.load_file(sys.argv[1])` with no `os.path.isfile` guard.

## Impact

Needless rewrites (interacts with M4 / D2); a broken first-run experience when the OS passes a process-serial-number argument.

## Target fix

Gate `save_action` on `_modified` (or make Save a no-op when unmodified); guard the first `sys.argv` entry with `os.path.isfile` and ignore it otherwise.

## Verification

The linked test asserts the **fixed** behaviour and currently `xfail(strict=...)`s. When the fix
lands, that test flips to a real pass with no edit; a strict-xfail that starts passing fails the
suite, which is the signal the regression net is now guarding the fix.
