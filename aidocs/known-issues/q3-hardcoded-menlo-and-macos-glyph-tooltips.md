# Q3 — Menlo is hardcoded as the monospace face; tooltips hardcode macOS key glyphs

| | |
|---|---|
| **Severity** | Minor |
| **Category** | Code quality |
| **Requirement** | SRS-010 (Known deviation) / SRS-038 (Known deviation) |
| **Source** | aidocs/code-review.md § Code quality |
| **Locked in by** | TC-TREE-04 (font) and TC-SHELL-11 (tooltips) — xfail(strict, non-darwin) in tests/test_tag_tree.py / tests/test_shell.py |
| **Status** | **Fixed** on branch `test-automation`; the linked test(s) now pass with the xfail marker removed |

## Symptom

Off macOS the tag tree does not render in a fixed-pitch font (`QFont("Menlo")` does not resolve), and toolbar tooltips read `⌘O` / `⌥←` on Windows and Linux where those keys do not exist.

## Mechanism

`DicomTagTree.__init__` sets `QFont("Menlo", 12)`; the toolbar sets literal glyph strings in `setToolTip`.

## Impact

Cosmetic but visibly wrong on the primary target platform (Windows).

## Target fix

`QFontDatabase.systemFont(FixedFont)` for the tree; build tooltip hints from `QKeySequence.toString(QKeySequence.SequenceFormat.NativeText)`.

## Verification

The linked test asserts the **fixed** behaviour and currently `xfail(strict=...)`s. When the fix
lands, that test flips to a real pass with no edit; a strict-xfail that starts passing fails the
suite, which is the signal the regression net is now guarding the fix.
