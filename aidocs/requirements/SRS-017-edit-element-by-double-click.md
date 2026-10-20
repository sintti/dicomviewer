# SRS-017 — Edit an element value by double-click

| Field | Value |
|---|---|
| **ID** | SRS-017 |
| **Category** | Tag editing |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/tag_tree.py`, `dicomviewer/ui/tag_edit_dialog.py`, `dicomviewer/app/file_io.py` |
| **Status** | Implemented |

## Requirement

The system shall open an editing dialog when the user double-clicks an editable
element row, shall write the confirmed value back into the in-memory dataset,
and shall update the affected tree rows to reflect the new value.

## Rationale

Correcting a value a device wrote incorrectly is the reason this viewer permits
editing at all. The change must be visible in the tree immediately so the user
can confirm what was applied before saving.

## Precondition

These criteria describe an **editing session**. Under
[SRS-043](SRS-043-viewing-and-editing-modes.md) the application is read-only
unless editing is enabled (*File → Enable Editing*, or
`DICOMVIEWER_EDITING`), and in a read-only session a
double-click is not an edit gesture and the dialog is never opened.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-017-1 | Double-clicking an element row whose VR is neither binary nor SQ opens a dialog titled `Edit (GGGG,EEEE) — <description>`, using an em dash as the separator. |
| AC-017-2 | The dialog displays the element's tag, VR and description as read-only fields. |
| AC-017-3 | The dialog pre-fills the edit field with the element's current value; a multi-valued element is shown with its values joined by backslashes. |
| AC-017-4 | Confirming with OK assigns the parsed value to the element per SRS-019. |
| AC-017-5 | Cancelling leaves the element, the tree and the modification state unchanged. |
| AC-017-6 | After a confirmed edit, the Value column of the edited row shows the newly formatted value per SRS-011. |
| AC-017-7 | After a confirmed edit, the dataset is marked modified per SRS-022. |
| AC-017-8 | Double-clicking a sequence `Item i` row does nothing, because such rows carry no element. |
| AC-017-9 | A confirmed edit of an SQ element rebuilds that row's children from the new sequence and leaves the row expanded. |

## Traceability

- Implemented by `DicomTagTree._on_double_click`, the `edit_requested` signal, `TagEditDialog`, `DicomViewerApp._on_edit_requested`.
- Related: SRS-018 (non-editable elements), SRS-019 (parsing), SRS-021 (sequence editing).
- An active tag filter is re-applied after an edit, and the row's search text is
  refreshed with its displayed value, so an edited element is re-tested against
  the filter rather than going on matching what it used to hold. See SRS-014 and
  [SRS-041](SRS-041-search-across-the-dataset.md). This was a documented
  limitation (L-SRS-014/017) until that finding was fixed.
