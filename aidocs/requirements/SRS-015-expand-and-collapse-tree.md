# SRS-015 — Expand and collapse the whole tag tree

| Field | Value |
|---|---|
| **ID** | SRS-015 |
| **Category** | Tag browsing |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/window.py` |
| **Status** | Implemented |

## Requirement

The system shall provide commands to expand every row of the tag tree and to
collapse every row of the tag tree.

## Rationale

Deeply nested private sequences require many individual expansions to inspect;
a single command to open or close the whole structure makes them tractable.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-015-1 | The **View** menu contains an **Expand All** item bound to Ctrl+Right. |
| AC-015-2 | The **View** menu contains a **Collapse All** item bound to Ctrl+Left. |
| AC-015-3 | Expand All makes every descendant row of every sequence visible. |
| AC-015-4 | Collapse All leaves only top-level rows visible: since step 7, the group headings (SRS-052). |
| AC-015-5 | Both commands operate on the tree regardless of which row is currently selected. |

## Traceability

- Implemented in `DicomViewerApp._setup_menus`, delegating to `QTreeWidget.expandAll` and `collapseAll`.
