# SRS-046 — Validate the open file

| Field | Value |
|---|---|
| **ID** | SRS-046 |
| **Category** | Verification |
| **Verification method** | Test |
| **Source** | `dicomviewer/core/validate.py` (rules, Qt-free), `dicomviewer/app/file_io.py`, `dicomviewer/app/document.py`, `dicomviewer/diagnostics.py`, `dicomviewer/ui/problems_dialog.py`, `dicomviewer/app/window.py`; the panel: `dicomviewer/ui/problems_view.py`, `dicomviewer/app/problems.py`, `dicomviewer/ui/tag_tree.py`, `dicomviewer/ui/tags_panel.py`, `dicomviewer/app/slot.py`. |
| **Status** | Implemented |

> Written as SRS-044 (2026-09-23) and renumbered SRS-046 when merged:
> SRS-044 had meanwhile been given to the updater, and SRS-045 to export.
>
> Built in two halves after the UI redesign (aidocs/IMPROVEMENTS_TRIAGE.md):
> the rules first, as R2 (feature idea 16a), and the panel later, as R7
> (16b), to the design in `aidocs/design/improvements/D1-validation-panel.md`.
> That design puts the findings in a bottom panel ([SRS-074](SRS-074-bottom-panel.md))
> rather than a third tab beside the image; R7 replaced AC-046-10 to 14 with
> the design's wording.

## Requirement

The system shall check every opened dataset against a fixed, published
catalogue of encoding and consistency rules; shall list each violation with its
severity, rule and location in a Problems panel, stating what was checked
when nothing was found; shall make the element a finding concerns the current
row of the tag tree on request; and shall do so without modifying the dataset
and without any element value reaching the log or the diagnostics report.

## Rationale

The tool's daily use is verifying vendor exports, and today that verification
is done by eye: open the file, read three thousand elements, and notice what is
wrong. Most of what goes wrong is mechanical — a date in the wrong format, a
UID with a leading zero, a file meta group that names a different SOP class
from the dataset, pixel data a few bytes short of what the header promises —
and mechanical faults are exactly what a reader misses and a rule does not.
This is the feature the free tag viewers do not have, and the one that turns
"I looked and it seemed fine" into "these twenty-two rules found nothing".

The catalogue is deliberately the part of `dciodvfy` that needs no
per-SOP-class tables: rules that follow from the file's own declarations
(its transfer syntax, its pixel description, its VRs) and from pydicom's data
dictionary. That makes it small enough to build and test in one piece, and
every rule in it is correct for every SOP class, including the Topcon and
encapsulated-PDF files this viewer actually sees.

Two decisions shape the panel. First, **an empty result is not a clean bill of
health**: a panel that says "no problems" after checking twenty-two rules invites
the reading that the file is conformant, which nothing here establishes. So the
empty state names what was checked and what was not. Second, **the panel never
takes focus on its own**: vendor files routinely carry findings, and raising
the panel on every open would bury the image under noise. The counts in the
status bar, the slot header and the tab label are the signal; the reader
chooses when to look.

**Deliberately excluded:**

- **Required elements for the SOP class** (Type 1, Type 1C, Type 2 of the
  IOD's modules in PS3.3). This is the most valuable rule set `dciodvfy` has
  and the most expensive: it needs module tables per SOP class and condition
  logic for the 1C/2C types. It is the natural second revision of this
  requirement, starting with the classes this viewer sees — Ophthalmic
  Tomography, Encapsulated PDF, Secondary Capture, Ophthalmic Photography.
- **Correcting anything.** This is an inspector; a finding is reported, never
  fixed. Editing (SRS-017) remains the only mutation path.
- **Unknown public tags.** A public tag missing from the dictionary is more
  often a newer standard than the installed pydicom's than a fault in the file.
- **Character-set correctness** (`SpecificCharacterSet` against the bytes
  actually stored). Real, but it needs decoding the raw bytes under each
  declared set, and is its own piece of work.
- **Validation across files.** That belongs with feature idea 14.

## Rule catalogue

Rule IDs are stable: a rule is never renumbered or reused, so a finding copied
into a bug report still means the same thing after the catalogue grows.

**Error** means the file violates PS3.5 or PS3.10 in a way a conforming reader
may reject or misread. **Warning** means it is non-conformant but commonly
tolerated, or the rule's conclusion depends on context the file does not carry.

| Rule | Checks | Severity |
|---|---|---|
| META-01 | The file has a 128-byte preamble followed by `DICM`. (It was opened anyway, under SRS-006's lenient reading.) | Warning |
| META-02 | The File Meta Information group is present and carries (0002,0001), (0002,0002), (0002,0003), (0002,0010) and (0002,0012). | Error |
| META-03 | Media Storage SOP Class UID (0002,0002) equals SOP Class UID (0008,0016). | Error |
| META-04 | Media Storage SOP Instance UID (0002,0003) equals SOP Instance UID (0008,0018). | Error |
| META-05 | Transfer Syntax UID (0002,0010) is a registered transfer syntax. | Warning |
| META-06 | The dataset's actual encoding — implicit or explicit VR, byte order — agrees with the declared transfer syntax. | Error |
| DEC-01 | Every element can be decoded. (SRS-013 already renders such an element as `<unreadable>`; this rule names it as a finding.) | Error |
| VAL-DA | DA values are `YYYYMMDD` and a real calendar date. | Error |
| VAL-TM | TM values are `HH[MM[SS[.F{1,6}]]]` with hours 00–23, minutes 00–59, seconds 00–60. | Error |
| VAL-DT | DT values are `YYYY[MM[DD[HH[MM[SS[.F{1,6}]]]]]][&ZZXX]`, each present component in range. | Error |
| VAL-UI | UI values consist of digit components separated by `.`, with no empty component and no leading zero in a multi-digit component. | Error |
| VAL-IS | IS values are optionally signed integers in the range −2³¹ … 2³¹−1, leading and trailing spaces allowed. | Error |
| VAL-DS | DS values are fixed-point or exponential decimals, leading and trailing spaces allowed. | Error |
| VAL-LEN | Each value is within the maximum length PS3.5 Table 6.2-1 gives for its VR (e.g. AE 16, CS 16, DS 16, IS 12, LO 64, SH 16, TM 14, UI 64, and 64 characters per PN component group). | Error |
| VR-01 | In an explicit-VR dataset, a public element's VR is one of those the dictionary allows for its tag (`OB or OW` allows either). | Warning |
| VR-02 | A public element whose tag has a dictionary VR was not stored as `UN`. | Warning |
| VM-01 | A non-empty public element's value multiplicity is within the dictionary's VM for its tag. | Warning |
| PRIV-01 | Every private element (gggg,xxyy) with xx ≥ 10 has its Private Creator (gggg,00xx) present. | Warning |
| PIX-01 | When Pixel Data (7FE0,0010) is present, Rows, Columns, Bits Allocated, Bits Stored, High Bit, Pixel Representation, Samples per Pixel and Photometric Interpretation are all present. | Error |
| PIX-02 | The pixel description is self-consistent: Bits Stored ≤ Bits Allocated; High Bit = Bits Stored − 1; Pixel Representation is 0 or 1; Samples per Pixel is 1 for MONOCHROME1/2 and PALETTE COLOR and 3 for RGB and the YBR family; Planar Configuration is present when Samples per Pixel > 1. | Error |
| PIX-03 | Pixel Data is encapsulated (undefined length) exactly when the transfer syntax is an encapsulated one. | Error |
| PIX-04 | Under a native transfer syntax, Pixel Data's length is Rows × Columns × Number of Frames (1 if absent) × Samples per Pixel × Bits Allocated ÷ 8 — rounded up to whole bytes for Bits Allocated 1, and up to an even length. For YBR_FULL_422, which stores two values per pixel, 2 takes the place of Samples per Pixel. Shorter is an error; longer is a warning. Pixel Data whose bytes in the file fall short of its own declared length (a file that ends early) is an error too. | Error / Warning |

Value rules (VAL-*) and length rules apply to each value of a multi-valued
element independently, and an empty value passes them: emptiness is a
question for the Type 1/2 rules this revision excludes.

A rule whose inputs another rule has already found missing or malformed does
not report on them again: PIX-02 and PIX-04 do not run when PIX-01 fired, and
PIX-04 does not run when PIX-02 or PIX-03 did. One fault, one finding.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-046-1 | Validation runs on every successful load, in read-only and editing sessions alike, and describes the dataset being displayed. A failed load leaves the previous file's findings in place alongside the previous file's display. |
| AC-046-2 | Each rule in the catalogue produces a finding for a dataset constructed to violate it, and only that rule does; each finding carries its rule ID, its severity as the catalogue gives it, a location, and a message. |
| AC-046-3 | A conforming reference dataset of each kind — greyscale image, colour image, multi-frame image, encapsulated PDF, Topcon RNFL and Macula reports — written as a Part 10 file and reopened, yields no findings at all. |
| AC-046-4 | Rules apply inside sequence items at every depth, and the location of a finding inside a sequence names the path to it: each enclosing sequence tag with its item index, then the element's tag. A file-level finding (META-01, and META-02 when the group is absent) has the location `File`. |
| AC-046-5 | Dictionary rules (VR-01, VR-02, VM-01) never apply to private elements. Value and length rules apply to private elements by their stored VR, and not at all to a private element stored as `UN`. |
| AC-046-6 | VR-02 reports a public element stored as `UN` even when the reader has since converted its VR to the dictionary one for display. |
| AC-046-7 | Pixel Data is never decoded for validation. PIX-04 reads only its stored length, and a pixel element whose value is not present in memory is checked from its declared length. |
| AC-046-8 | An element that raises on access yields a DEC-01 finding and every other element is still checked. A rule that raises on an element is recorded as a warning in the log — naming the rule and the tag, never the value — and the remaining rules still run on that element and on the rest of the dataset; the panel states how many checks could not be completed. |
| AC-046-9 | Validation does not modify the dataset: it does not mark the session modified, and a dataset saved after validation is byte-for-byte what it would have been without it. |
| AC-046-10 | The status bar shows the open file's error and warning counts with their icons, 0 included; the slot header shows them when there is at least one finding; the Problems tab label carries the total. Tooltips give errors and warnings separately. |
| AC-046-11 | Loading a file never opens the bottom panel, never changes its current tab, and never moves focus. SRS-033's automatic tab choice is unchanged. |
| AC-046-12 | Problems lists errors first, then warnings, each group in document order, with columns for severity (icon and word), rule, location and message. A message may quote the offending value, truncated as the tags panel truncates values. |
| AC-046-13 | With no findings, Problems says so, naming the number of rules run and that the SOP class's required elements were not checked. It never states or implies conformance. A footer with the same facts is shown under a non-empty list. |
| AC-046-14 | Activating a finding with an element location selects that element in the active slot's tags panel, scrolling it into view, expanding its ancestors, and opening the panel if it is a rail or hidden. If the filter hides the row, the filter is cleared and a notice with Restore says so. A finding with no element location offers no jump. |
| AC-046-15 | In an editing session, validation re-runs after every edit, from the tag tree or a sector wheel, so the findings describe the dataset as edited. An edit that introduces a violation — `n/a` into a DS element under SRS-020, say — produces its finding. |
| AC-046-16 | Each validation writes one entry to the log at info level stating the counts of errors and warnings and the number of findings per rule ID. No element value, and no message that could contain one, is written to the log. |
| AC-046-17 | The diagnostics report of SRS-042 gains a Validation section for the open file, listing each finding's severity, rule ID and location and never its message or any value, bounded to a fixed number of lines that states how many were omitted. A file with no findings says so rather than omitting the section. |

## Traceability

- Verified by `tests/test_validation.py`, `TC-VAL-01` to `TC-VAL-15` with
  lettered variants, and AC-046-10 to 14 by `tests/test_problems_panel.py`,
  `TC-PROB-01` to `TC-PROB-11`, each citing the acceptance criterion it
  covers. As with SRS-039 onwards these IDs will
  not be added to [`../TEST_CASES.md`](../TEST_CASES.md), which is closed at
  Round 3; the cases live with the tests.
- AC-046-2 and AC-046-3 together are the catalogue's contract: one test per
  rule proving it fires, and one per reference dataset proving no rule fires
  where it should not. A rule without both is not done.
- SRS-033 is not amended after all: the findings are in the bottom panel
  (SRS-074), not a third tab beside the image, and AC-033-1 stands.

## Notes

**As built (R2).** `validate(ds, previous)` in `dicomviewer/core/validate.py`
returns a `ValidationResult`: the findings in document order (the panel sorts
them, AC-046-12), the number of checks that could not be completed, and two
records only a first run can make. Which elements were stored as `UN`, and
which encoding the data actually uses, are gone once the tag tree has
converted the elements, so a re-run after an edit takes both from the
previous result. The load runs the rules on the worker thread that reads the
file, before the image is prepared, so nothing has been converted yet.
Elements still raw are converted into a copy, never written back, which is
what keeps AC-046-9; the pixel rules read the pixel description the same way.
Values the reader deferred are not read in for validation. The open file's
result is `Document.validation`; an image or PDF file has none. The diagnostics
section is `ValidationResult.report_lines()`, passed to `diagnostics_report`
by the Recent Problems dialog.

**As built (R7).** The panel is the bottom panel's Problems tab (SRS-074),
drawn to design D1. `ProblemsView` lists the active slot's findings, sorted
by severity with document order kept inside each; the location shows `›`
between steps. The Errors and Warnings toggles hide a severity and are kept
in the settings. The status bar's counts (`ProblemCounts`) toggle the panel
on Problems; a slot header's counts activate the slot and open it. Each
element row a finding is about carries the error or warning mark before its
name, the worse one when there are several, and its tooltip lists them
(`DicomTagTree.set_findings`). The marks, counts and list are refreshed on
each load and after each edit, the list keeping its current row. Two readings
of the design:

- **Status bar colours.** The `error-fg` and `warning-fg` tokens pass on
  `chrome-bg` and `editor-bg` in both themes (TC-PROB-11) but not on the
  light theme's status bar as first drawn, in purple (1.3:1 and 1.1:1). The status bar's icons
  are therefore drawn in `status-fg`; the icons' shapes and the tooltip's
  words tell errors from warnings there.
- **No jump.** A finding at `File`, one about a missing element, and one
  about an element the tags panel does not list (the File Meta Information,
  which the panel leaves out) offer no jump; the row's tooltip says which.

Three readings the catalogue left open:

- **DEC-01 and the reading mode.** The application reads with pydicom's
  default lenient value validation, under which a malformed DA or DS still
  converts, as text. So VAL-DA or VAL-DS reports it, not DEC-01. DEC-01 fires
  when conversion itself raises, as it does for a malformed value under strict
  reading, which the test suite pins.
- **META-06's evidence.** pydicom 3's `original_encoding` repeats the declared
  transfer syntax; the encoding actually used is the one each raw element
  records. The run reads that.
- **PIX-03 and PIX-04 at depth.** They compare Pixel Data with the file's
  transfer syntax, so they apply to the top-level Pixel Data only. PIX-01 and
  PIX-02 apply wherever Pixel Data sits, an icon image sequence included.

**The test builders, as found.** The note below expected exactly three
findings from the existing builders. There is a fourth: they write no File
Meta Information Version (0002,0001), so META-02 fires. TC-VAL-03b checks
for these four and nothing else.

**Order and the `UN` trap.** pydicom's `config.replace_un_with_known_vr`
(default on) replaces a stored `UN` with the dictionary VR when an element is
first converted, and the tag tree converts every element when it populates.
After that, the evidence VR-02 needs is gone. The rules therefore have to see
each element's VR as stored — from the raw element, before the tree's first
access, or from a second, raw read — which is why AC-046-6 is a criterion and
not an implementation detail.

**The encoding actually used.** META-06 compares the declared transfer syntax
with the encoding pydicom read the dataset in. pydicom detects an
implicit/explicit mismatch, warns, and reads with the encoding that works; it
records the result as `original_encoding` on pydicom 3 and as
`is_implicit_VR` / `is_little_endian` on pydicom 2.4. Both supported lines need
a test with a mis-declared file.

**Candidate library support.** `pydicom.valuerep.validate_value` covers much of
VAL-* and VAL-LEN on both supported pydicom lines. If it is used, its messages
quote values, so they may reach the panel but must not reach the log
(AC-046-16).

**Cost.** Rules run synchronously after load, on string values and element
lengths only — Pixel Data is never decoded, and binary elements are checked for
nothing but their VR and, for Pixel Data, their length. The target is to add no
visible delay to opening a 3000-element file; if a measurement shows otherwise,
the answer is running the rules after the window has painted, not dropping
rules.

**The test factory is not conforming, and that is the first test.**
`tests/factory.py` builds files that three of these rules would flag:
`ds_min` writes no preamble (META-01), every builder generates Media Storage
SOP Instance UID and SOP Instance UID independently so they never agree
(META-04), and the Topcon items carry private elements in (3F93,10xx) with no
Private Creator at (3F93,0010) (PRIV-01). AC-046-3 therefore needs a
conforming builder alongside the existing ones — the existing ones model the
files the viewer must tolerate and should stay as they are — and running the
rules over the existing builders should report exactly those three findings
and nothing else, which is a cheap check that the rules see what they claim to.

**Topcon files.** Topcon exports are known to carry `n/a` in numeric elements,
which SRS-020 accepts on edit because the files arrive that way. VAL-DS and
VAL-IS will report those values, and should: they are non-conformant, and the
point of the panel is to say so. Whether any rule needs a per-vendor
suppression is a question for evidence from real files, not for this revision.

This requirement is feature idea 16 from
[`../FEATURE_IDEAS.md`](../FEATURE_IDEAS.md), less its required-element bullet,
which is recorded above as the next revision.
