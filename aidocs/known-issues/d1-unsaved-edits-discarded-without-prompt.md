# D1 — Unsaved edits are discarded without a prompt on five of six switch/close paths

| | |
|---|---|
| **Severity** | Critical |
| **Category** | Data safety |
| **Requirement** | SRS-009 (Deviation) |
| **Source** | aidocs/code-review.md § Data safety |
| **Locked in by** | TC-FOLDER-16 (5 params) — xfail(strict) in tests/test_folder_browse.py; positive coverage of the one working path in TC-E2E-06 |
| **Status** | **Fixed** on branch `test-automation`; the linked test(s) now pass with the xfail marker removed |

## Symptom

Load another file (File → Open, an Open Recent entry, drag-and-drop, or the macOS FileOpen event) while the current dataset has unsaved edits, or close the window, and the edits vanish with no "Unsaved Changes" prompt.

## Mechanism

`_confirm_discard_if_modified()` exists and is correct, but it is only called from `_navigate()` (folder prev/next). `open_file_dialog`, the Open Recent actions, `dropEvent` and `DicomApplication.event(FileOpen)` all call `load_file()` directly, and `closeEvent()` never inspects `_modified`.

## Impact

A user who has corrected a measurement and then opens the next study in the folder list — or just closes the app — loses the correction silently. Only the ◀/▶ buttons are safe.

## Target fix

Move the guard to the `load_file()` entry point and add a `closeEvent` override that calls `event.ignore()` when the guard returns "abort". All six paths then prompt with the existing dialog.

## Verification

The linked test asserts the **fixed** behaviour and currently `xfail(strict=...)`s. When the fix
lands, that test flips to a real pass with no edit; a strict-xfail that starts passing fails the
suite, which is the signal the regression net is now guarding the fix.
