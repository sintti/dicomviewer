# SRS-069 — Show the SOP class in the header strip

| Field | Value |
|---|---|
| **ID** | SRS-069 |
| **Category** | Tag browsing |
| **Verification method** | Test |
| **Source** | `dicomviewer/core/header.py`, `dicomviewer/ui/header_strip.py` |
| **Status** | Implemented |

## Requirement

The system shall show in the header strip (SRS-040), right after Modality,
the SOP class of the open dataset by its registered name, and shall give the
SOP Class UID as stored in the field's tooltip.

## Rationale

Feature idea 21, from user feedback: "Add SOP Class UID to the header strip."
SRS-040 left SOP class out as an encoding fact. It is not really one: it says
what kind of object the file is, an OCT volume, a fundus photograph, an
encapsulated PDF report or a secondary capture, and in a Topcon export folder
those sit side by side under one patient. Modality (`OPT`, `OP`, `DOC`) is
coarser and loosely filled in by vendors, so it does not settle the question.

**Name, not UID.** `Encapsulated PDF Storage` tells the reader something;
`1.2.840.10008.5.1.4.1.1.104.1` does not. The name comes from pydicom's UID
dictionary, the lookup the diagnostics report already makes. A UID pydicom
does not know, private or simply unregistered, is shown as stored.

**Placement.** After Modality, so the two "what is it" fields read together.

**Width.** An eighth field does not fit the row at the window's minimum
width (1100 px) if every label keeps its full text. Qt would then squeeze
every label and clip them without an ellipsis, cutting the patient name and
the study date, which must never be silently cut. So the SOP class, and only
it, gives up width: it is elided to the space it has, down to a small
minimum, and the other fields keep their full text. A caption also sits
closer to its value (6 px) than one pair to the next (16 px), which is what
keeps the other seven whole at 1100 px. At wide widths the 48-character cap of
AC-040-7 still applies, for names such as
`Multi-frame True Color Secondary Capture Image Storage`. The tooltip always
has the full name and the UID. A table of short names is the follow-up if
the cutting proves annoying.

**Only SOP classes are named.** pydicom's UID dictionary also names transfer
syntaxes and other UIDs. A SOP Class UID holding one of those, such as
`1.2.840.10008.1.2.1`, is a broken file, and naming it *Explicit VR Little
Endian* would make it look like a SOP class. A name is used only for an entry
of type *SOP Class* or *Meta SOP Class*.

**Not here:** checking SOP Class UID against Media Storage SOP Class UID in
the file meta. That is a conformance finding and belongs to SRS-046.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-069-1 | The strip shows a field *SOP class* immediately after *Modality*, read from SOP Class UID `(0008,0016)`. |
| AC-069-2 | A UID registered in the DICOM standard as a SOP class or meta SOP class is shown by its registered name. |
| AC-069-3 | A SOP Class UID that is not registered, including a private one, or that is registered as something other than a SOP class, such as a transfer syntax, is shown as stored. |
| AC-069-4 | The field's tooltip names `SOPClassUID (0008,0016)`, the value shown, and, when the value is a registered name, the UID as stored. |
| AC-069-5 | A name longer than the strip's field limit is truncated with an ellipsis as AC-040-7 says. When the row is too short for every field, the SOP class alone is shortened, ending in an ellipsis, so that at the window's minimum width every other field and every caption shows its full text. The tooltip carries the full name. |
| AC-069-6 | The absent, empty and unreadable outcomes of AC-040-3 apply to the field unchanged. |

## Traceability

- Verified by `tests/test_header_sop_class.py`, `TC-SOP-01` … `TC-SOP-08`,
  each citing the criterion it covers. `tests/test_header_strip.py` is
  updated for the eighth field (TC-HDR-01, -02, -03, -13). As with the other
  post-Round-3 requirements these IDs are not in
  [`../TEST_CASES.md`](../TEST_CASES.md), which is closed.
- Extracted by `dicomviewer.core.header.header_summary`: one entry in
  `_FIELDS`, the name lookup in `_presented`, and the stored UID in
  `SummaryField.stored`.
- Rendered by `HeaderSummaryStrip`, which adds `stored` to the tooltip when
  it is set and shows the SOP class in an eliding label (`ELIDED_FIELD`).

## Notes

This requirement amends SRS-040: its field count goes from seven to eight and
SOP class leaves its *Deliberately excluded* list. Transfer syntax, frame
count and file size stay out.
