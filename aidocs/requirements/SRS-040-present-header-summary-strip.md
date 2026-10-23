# SRS-040 — Present a header summary strip

| Field | Value |
|---|---|
| **ID** | SRS-040 |
| **Category** | Tag browsing |
| **Verification method** | Test |
| **Source** | `dicomviewer/core/header.py`, `dicomviewer/ui/header_strip.py`, `dicomviewer/app/window.py`, `dicomviewer/app/file_io.py` |
| **Status** | Implemented |

## Requirement

The system shall display, above the tag tree and the image panel and at all
times, a strip naming the patient, the patient identifier, the study date, the
modality, the laterality, the manufacturer and the model of the open dataset,
and shall distinguish an element that is absent from one that is present and
carries no value.

## Rationale

File identity lives in the status bar only (SRS-016), and every other question a
reader asks first — whose scan is this, when was it taken, which eye, what made
it — costs a hunt through three thousand elements or a filter typed from memory.
The strip answers those before the tree is touched.

The absent / empty distinction is not pedantry. PS3.15 de-identification removes
some elements and replaces others with zero length, and those are different
outcomes; a strip that rendered both as a dash would be unable to show what an
anonymiser had actually done. The same field list is, by construction, most of
what feature idea 7 must clear, which makes this strip a ready-made before and
after view for that work.

Laterality is here rather than waiting for feature idea 18 because it is one
element read and OD/OS confusion is the classic error in ophthalmology. It is
surfaced as stored: mapping `R` and `L` to OD and OS is a presentation decision
that belongs with the rest of idea 18, not smuggled in here.

**Deliberately excluded:** transfer syntax, frame count and file size. The
strip answers *whose scan is this, and what made it*; those three are
encoding facts, they push the fields a reader actually scans off to the right,
and each is already reachable — file size in the status bar under SRS-016, the
rest in the tree. SOP class was on this list until SRS-069 brought it back:
it says what kind of object the file is, not how it is encoded.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-040-1 | The strip presents exactly eight fields, in the order Patient, ID, Study date, Modality, SOP class, Laterality, Manufacturer, Model, and presents every one of them for every dataset whether or not the element is present. When the row is too narrow for every field at full width, fields are hidden in the order SRS-069 gives, and Patient, ID, Study date and Modality are never hidden or cut. |
| AC-040-2 | The fields take their values from Patient's Name `(0010,0010)`, Patient ID `(0010,0020)`, Study Date `(0008,0020)`, Modality `(0008,0060)`, SOP Class UID `(0008,0016)` (shown as SRS-069 says), Image Laterality `(0020,0062)` or Laterality `(0020,0060)`, Manufacturer `(0008,0070)` and Manufacturer's Model Name `(0008,1090)` respectively. |
| AC-040-3 | An element the dataset does not contain renders as `—`; an element present whose value is empty or whitespace renders as `(empty)`; an element whose value raises on access renders as `<unreadable>` without costing the remaining fields their values. |
| AC-040-4 | Laterality takes Image Laterality when it carries a value and falls back to Laterality when Image Laterality is absent or empty; `(empty)` is shown only when every candidate element is present and none carries a value. |
| AC-040-5 | A study date of exactly eight digits is displayed as `YYYY-MM-DD`; DA text of any other shape is displayed as stored. |
| AC-040-6 | Trailing empty person-name components are not displayed, so a Patient's Name of `Doe^John^^^` reads `Doe^John`. |
| AC-040-7 | A value longer than the field limit is displayed truncated with an ellipsis, and every field carries a tooltip naming its source element, that element's tag number, and the value untruncated. |
| AC-040-8 | Before any file is opened every field reads `—`. |
| AC-040-9 | The strip is refreshed when a file is loaded and when the dataset is marked modified, so an edit to one of the named elements is reflected without reopening the file. |
| AC-040-10 | Every value, and every tooltip, is displayed as the literal text stored: a value that looks like HTML, such as a Patient's Name of `<b>Doe</b>^John`, is shown with its angle brackets and is never rendered as markup. |

## Traceability

- Verified by `tests/test_header_strip.py`, `TC-HDR-01` … `TC-HDR-15`, each
  citing the acceptance criterion it covers. As with SRS-039 these IDs are not
  in [`../TEST_CASES.md`](../TEST_CASES.md), which is closed at Round 3 against
  commit `e10dfd5`; the cases live with the tests.
- Extracted by `dicomviewer.core.header.header_summary`, which is pure and
  holds the field list, the fallback order and the three absent/empty/unreadable
  outcomes.
- Rendered by `HeaderSummaryStrip`, which owns only the layout and the length
  cap. `MAX_FIELD_LENGTH` lives with the widget because the cap protects the
  row, not the meaning.
- Refreshed by `DicomViewerApp.load_file` and `DicomViewerApp._mark_modified`.

## Notes

`<unreadable>` reuses the marker `format_value` already shows in the tag tree
for the same condition, so one file does not describe the same broken element
two ways. The guard is the SRS-013 contract applied to the strip: one
undecodable element must not cost the reader the other seven fields.

This requirement is feature idea 19 from [`../FEATURE_IDEAS.md`](../FEATURE_IDEAS.md),
less the fields named under *Deliberately excluded* above. Feature idea 21
added SOP class back, in SRS-069. It carries the
laterality bullet of idea 18, and supplies the before/after view idea 7 needs.
