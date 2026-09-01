# T2 — DicomTagTree.filter() does not expand the ancestor chain of a matching descendant

| | |
|---|---|
| **Severity** | Minor |
| **Category** | Usability |
| **Requirement** | SRS-014 (AC-014-8) |
| **Source** | Discovered during test automation (PR: test-automation branch) |
| **Locked in by** | TC-TREE-19 — xfail(strict) in tests/test_tag_tree.py |
| **Status** | **Fixed** on branch `test-automation`; the linked test(s) now pass with the xfail marker removed |

## Symptom

Type a filter that matches only an element nested inside a collapsed SQ / Item. The row's hidden flag is cleared but its parents stay collapsed, so the match is not actually reachable in the tree.

## Mechanism

`filter()` calls `item.setExpanded(True)` only when `self_match and text` — i.e. only on rows that match the text themselves, never on their ancestors.

## Impact

Violates SRS-014 AC-014-8 ("matching rows auto-expand so the match is reachable"). Filtering deep structured reports appears to return nothing.

## Target fix

When a row matches, walk up its `parent()` chain calling `setExpanded(True)` on each ancestor.

## Verification

The linked test asserts the **fixed** behaviour and currently `xfail(strict=...)`s. When the fix
lands, that test flips to a real pass with no edit; a strict-xfail that starts passing fails the
suite, which is the signal the regression net is now guarding the fix.
