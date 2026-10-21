# SRS-032 — Edit a sector value by clicking the wheel

| Field | Value |
|---|---|
| **ID** | SRS-032 |
| **Category** | Sector analysis, Tag editing |
| **Verification method** | Test |
| **Source** | `dicomviewer/sectors/panel.py`, `dicomviewer/sectors/widgets.py` |
| **Status** | Implemented with known deviations |

## Requirement

The system shall allow the user to select a sector by clicking it on either
wheel, shall prompt for a replacement value, and shall write the accepted value
back into the JSON payload of the private tag the sector was read from, marking
the dataset modified.

## Rationale

Correcting a measurement is the reason the wheels are interactive rather than
merely illustrative. Writing the value back into the originating tag, rather than
into a separate overlay, keeps the file self-consistent.

## Precondition

These criteria describe an **editing session**. Under
[SRS-043](SRS-043-viewing-and-editing-modes.md) the application is read-only
unless editing is enabled (*File → Enable Editing*, or
`DICOMVIEWER_EDITING`), and in a read-only session a
sector click offers no edit and the wheel shows no cursor promising one; the
wheels still display their values.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-032-1 | A left-click within the wheel radius selects the sector containing the clicked point; clicks outside the radius are ignored. |
| AC-032-2 | On the Macula-6 wheel, a click inside the central fovea circle is ignored. |
| AC-032-3 | Clicks from buttons other than the left are ignored. |
| AC-032-4 | Selecting a sector opens a text prompt titled `Edit <label>` showing the sector's current value to two decimal places, the text `n/a` where the marker is recorded, or an empty field where the sector has no value. |
| AC-032-5 | Cancelling the prompt, or accepting it with empty text, leaves the wheel and the dataset unchanged. |
| AC-032-6 | A numeric entry replaces the sector's displayed value. |
| AC-032-7 | An entry of `n/a` is accepted and recorded as the marker per SRS-020. |
| AC-032-8 | An entry that is neither numeric nor the marker displays a warning reading "Please enter a number or n/a." and leaves the dataset unchanged. |
| AC-032-9 | An accepted value is written into the JSON payload of `(3F93,1023)` in the item the sector data was read from, under that sector's own key, and the payload is re-serialised. |
| AC-032-10 | A successful write-back marks the dataset modified per SRS-022. |
| AC-032-11 | A write-back that fails displays a warning titled "Save Failed" naming the error. |
| AC-032-12 | The re-serialised payload keeps the form the device wrote: a number replaces a number and text replaces text, and a payload stored as bytes stays bytes, padded to even length with a space. |
| AC-032-13 | After a sector edit, the tag tree row of the payload element shows the new payload and the filter matches it, without reopening the file. Conversely, after an edit in the tag tree the wheels are detected again from the dataset, so they show the edited values and a later wheel edit writes to the item the values now come from, even if the edit moved it within the sequence. |
| AC-032-14 | A typed value follows the rules of the other numeric fields: a decimal comma is accepted as a point (`212,5` is 212.5), and a value that is not a finite number (`nan`, `inf`) is refused with the warning of AC-032-6. (Audit P3 item 24; TC-ROB-04.) |

## Known deviations

1. **Silent no-op.** When the wheel has no originating tag recorded, the method
   updates the display and returns without writing, without emitting the
   modification signal and without any message, so AC-032-9 through AC-032-11 do
   not hold and the user believes an edit was saved that was not. See code review
   finding D3.
2. **Display and dataset can diverge.** The wheel is updated before the
   write-back is attempted, so a failure satisfying AC-032-11 leaves the wheel
   showing a value the dataset does not contain. See code review finding D3.
3. **Payload type is not round-tripped.** The payload is read as either text or
   bytes but always written back as text, which may fail on save for a private
   element read with VR UN. See code review finding S3.

## Traceability

- Implemented by `SectorPanel._edit_sector`, `_on_rnfl_sector_clicked`, `_on_macula_sector_clicked`, and the `mousePressEvent` handlers of both wheel widgets.
- AC-032-13 (audit P3 item 20): every edit goes through `Document.mark_edited` (`app/document.py`), and `DicomViewerApp._on_document_edited` refreshes the other views (`DicomTagTree.refresh_element`, `SectorPanel.reload`). Verified by TC-DOC-01 .. 03.
- The total shown for a wheel is not recomputed when a sector is edited.
