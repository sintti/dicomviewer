# L-SRS-036 — Limitation: File → Quit does not persist window geometry / splitter layout

| | |
|---|---|
| **Severity** | Low (documented limitation) |
| **Category** | Usability |
| **Requirement** | SRS-036 (Known deviation) |
| **Source** | TEST_CASES.md § SRS-036 |
| **Locked in by** | TC-SHELL-05 — xfail(strict=False, Qt-version-dependent) in tests/test_shell.py; the geometry round-trip on `closeEvent` is covered by TC-SHELL-01 |
| **Status** | **Fixed** on branch `test-automation`; the linked test(s) now pass with the xfail marker removed |

## Symptom

Resize the window / move the splitter, then quit via File → Quit: next launch restores the *previous* session's layout, not this one.

## Mechanism

`quit_action` is wired to `QApplication.quit`, which ends the event loop without going through `closeEvent()` — where the geometry / `splitter_state` write lives. (Closing the window normally does persist.)

## Impact

Layout changes made in a session that ends with File → Quit are lost. Runtime-dependent: whether Qt closes top-level windows during shutdown has varied across Qt 6 releases.

## Target fix

Route Quit through `close()`, or persist settings in an `app.aboutToQuit` handler.

## Verification

The linked test asserts the **fixed** behaviour and currently `xfail(strict=...)`s. When the fix
lands, that test flips to a real pass with no edit; a strict-xfail that starts passing fails the
suite, which is the signal the regression net is now guarding the fix.
