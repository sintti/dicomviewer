# T1 — DicomTagTree.populate() iterates an SQ value unguarded, so an un-iterable sequence aborts the whole tree

| | |
|---|---|
| **Severity** | Major |
| **Category** | Stability |
| **Requirement** | SRS-013 (AC-013-6) |
| **Source** | Discovered during test automation (PR: test-automation branch) |
| **Locked in by** | TC-TREE-10 — xfail(strict) in tests/test_tag_tree.py |
| **Status** | **Fixed** on branch `test-automation`; the linked test(s) now pass with the xfail marker removed |

## Symptom

Populating the tag tree from a dataset containing an SQ element whose value cannot be iterated (its `__len__` / iteration raises) throws out of `populate()`; the rest of the dataset is never rendered.

## Mechanism

After the per-element `try`, the SQ branch does `for i, seq_item in enumerate(element.value):` with no guard. The earlier `format_value` failure is caught, but this loop is not.

## Impact

Violates SRS-013 AC-013-6 ("a single undecodable element must not abort the tree"). A hostile or corrupt file with one bad sequence blanks the tag view.

## Target fix

Wrap the SQ child-iteration in the same per-element `try`; on failure render the element as a single non-expandable row and continue.

## Verification

The linked test asserts the **fixed** behaviour and currently `xfail(strict=...)`s. When the fix
lands, that test flips to a real pass with no edit; a strict-xfail that starts passing fails the
suite, which is the signal the regression net is now guarding the fix.
