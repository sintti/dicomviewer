# Feature Ideas

Candidate features and research topics for the DICOM Viewer. Nothing here is
committed work — items graduate into `aidocs/requirements/` as SRS documents
once accepted. **ID numbers are stable**; new ideas are appended, never
renumbered, so cross-references keep working.

**Status:** *Idea* (raw) · *Research* (needs investigation first) · *Ready*
(understood well enough to specify).

**Current queues.** [IMPROVEMENTS_TRIAGE.md](IMPROVEMENTS_TRIAGE.md) sorts the
open items, as of the UI redesign (2026-10-23), into ready to implement, needs
design first, and blocked on a decision. The PACS scope below has since changed:
the redesign added DICOMweb search and retrieve (SRS-062 to SRS-066).

## What this product is

A **file-level DICOM inspector** — open a file, understand it, verify it, fix
it. That is a different product from a radiology workstation, and the
difference decides most of this backlog.

Deliberately out of scope: PACS networking (C-FIND/C-MOVE/C-STORE), 3D/MPR and
volume rendering, hanging protocols, ROI measurement and annotation with
Presentation State persistence, reporting workflow. Viewers that do those things
(Weasis, Horos, MicroDicom) compete on the image; this one competes on the
header.

## Themes

| Theme | Items |
|---|---|
| Understanding a file | ~~15 search~~ · 16 validation · ~~19 header strip~~ · ~~21 SOP class in strip~~ · 20 raw inspector · 22 side by side · 9 diff |
| Trusting the display | 17 display fundamentals · 18 ophthalmic specifics |
| Naming the unknown | 3 private dictionaries |
| Working at scale | 14 study/series browsing · 8 batch · 23 multi-file save · 10 export |
| Safety and privacy | 7 anonymisation · 11 undo/redo · ~~2 editing gate~~ |
| Product plumbing | 1 settings · ~~12 logging~~ · 5 updates · 6 monetisation · 13 telemetry |
| Reach | 4 broader DICOM support |

## Priority

Tiers, not a ranked list — items move between tiers as things are learned, and
the order within a tier is not meaningful. The test applied throughout: **does
this help verify a file?** That is what the tool is used for daily, so it beats
breadth every time.

### Now — small, self-contained, immediately useful

| Item | Why now |
|---|---|
| ~~15 search~~ | **Done** — graduated to [SRS-041](requirements/SRS-041-search-across-the-dataset.md). The two blind spots in the existing filter closed, plus a match count and next/previous. See item 15. |
| ~~19 header strip~~ | **Done** — graduated to [SRS-040](requirements/SRS-040-present-header-summary-strip.md). Seven fields above the tree, less the four dropped from the original sketch (see item 19); carries 18's laterality bullet and gives 7 its before/after view. |
| ~~12 logging~~ | **Done** — graduated to [SRS-042](requirements/SRS-042-structured-logging-and-diagnostics.md). A rotating per-user log, a Recent Problems view, and a diagnostics report that adds the per-file context around SRS-039's environment block. See item 12. |
| ~~2 editing gate~~ | **Done** — graduated to [SRS-043](requirements/SRS-043-viewing-and-editing-modes.md). *File → Enable Editing* (remembered, switches at once) or `DICOMVIEWER_EDITING` at launch; with editing off the Save commands do not exist, the double-click and the sector click are not edit gestures, and all three mutation paths refuse on their own. See item 2. |
| ~~*version constant*~~ | **Done** — graduated to [SRS-039](requirements/SRS-039-report-release-identity.md). One declaration in `dicomviewer/version.py`, surfaced in About, on `--version`, and in the macOS bundle; the diagnostics block 12 needs is built and copyable. |
| 21 SOP class in strip | Asked for by a user, and the smallest item on the list: one field entry, one presenter, an amendment to SRS-040. |

**One new item, from user feedback (21); otherwise this tier is clear.** 16 — still the strongest item on the list — has 12
underneath it to report through, and the product now says what it is by default:
an inspector, with editing as the exception.

### Next — the payoff work, once Now is in place

| Item | Why here |
|---|---|
| 16 validation | **Built** — [SRS-046](requirements/SRS-046-validate-the-open-file.md), 22 rules and the Problems panel. The strongest item on the list, and 12 is now underneath it. The required-element rules per SOP class are left for a second revision. |
| 20 raw inspector | Small, and it is where 16's findings get investigated. |
| 10 export | **PDF and PNG done** — [SRS-045](requirements/SRS-045-export-document-and-frames.md). The encapsulated PDF byte for byte, and the frame on screen or every frame as displayed. The tag tree and sector values as CSV/JSON remain. |
| 1 settings | Do it before 3 and 7 each invent their own keys. 5 has already specified its own, under `update/`, for 1 to absorb. |
| 17 display fundamentals | After the known-issue display bugs are fixed, not before. |
| 22 side by side | Asked for by a user. Multi-window support is mostly plumbing around a window that is already self-contained, and it is the first half of 9. |
| 5 updates | Specified as [SRS-044](requirements/SRS-044-check-for-and-install-updates.md), and planned in [UPDATER_PLAN.md](UPDATER_PLAN.md). Releases now come out of CI and a second person uses the tool. The first version with an updater has to be installed by hand everywhere, so the sooner it ships, the fewer machines that means. |

### Later — valuable, but each is blocked or bigger

| Item | Blocked on / why later |
|---|---|
| 3 private dictionaries | Feeds 7. Topcon coverage has to be built by observation. |
| 9 diff | Most useful once there is something to verify — 7 or 8. |
| 14 study/series | Precondition for 8 feeling safe. |
| 11 undo/redo | Real value, but only once editing is used more than occasionally. |
| 18 ophthalmic | Laterality shipped with SRS-040; what is left — the wheel generalisation and thickness maps — is a real build. |
| 7 anonymisation | Needs 3, and needs the PDF question answered before any of it ships. |
| 8 batch | Needs 14 to see the set and 7 to have something worth batching. |
| 23 multi-file save | Asked for as a nice-to-have, and it is still open which of two features it is. Reading A is built together with 11; reading B is 8. |

### Not yet — research, or waiting on a decision that has not been made

| Item | Why |
|---|---|
| 4 broader support | Research first; the answer may be "stay narrow". |
| 6 monetisation | 2 has built its seam; what remains is the regulatory question, unanswered. The dependency licences are settled (permissive) and the application is Apache-2.0; see below. |
| 13 telemetry | Lowest value here, highest trust cost. |

### Dependencies worth remembering

- **7 needs 3** — and needs the encapsulated-PDF question settled before anything ships.
- **8 needs 14 and 7.**
- **6 needs 2** — satisfied: the predicate is
  `dicomviewer.editing.editing_mode`, and 6 adds a licence resolver ahead of
  the environment variable rather than a second gate. `EditingMode.source` is
  where "which resolver granted editing" is already recorded.
- **16 reports through 12** — SRS-042's problem record and log are what its findings go to.
- **12's diagnostics build on SRS-039's `build_environment`** rather than gathering versions again, and SRS-042's report is a superset of what About copies.
- **1 takes over 12's verbosity setting** — `DICOMVIEWER_LOG_LEVEL` is the stopgap, and moving it into a settings store changes one function.
- **7's before/after view is SRS-040's field list** — and its absent/empty distinction is what shows which of the two PS3.15 does to each element.
- **17 follows the known-issue fixes**, or it builds features on a wrong pipeline.
- **3 composes with SRS-041** — search now reaches *into* private blocks, and 3
  is what would let them be named rather than only searched.
- **20 is where a search hit in a binary block gets read** — SRS-041 finds the
  text, and the raw inspector is what shows the bytes around it.
- **22 is the first half of 9** — two windows put two datasets in front of the
  reader; 9 is what marks the differences between them.
- **23 is built with 11 (reading A) or is 8 (reading B).** Reading A also
  amends SRS-009 and SRS-022, whose single-file prompt and indicator it
  replaces.
- **21 does not include 16's mismatch check** — the strip shows the SOP class;
  comparing it with the file meta is a validation finding.
- **5 compares against SRS-039's `VERSION_INFO` and reports through 12** —
  a manifest that fails verification, and an update that did not install, are
  SRS-042 problems.
- **1 takes over 5's `update/*` keys**, as it does 12's verbosity and 2's
  editing choice.

---

## 1. Settings architecture and a settings view

**Status:** Built — the typed store is
[SRS-072](requirements/SRS-072-typed-settings-store.md) (1a) and the dialog
[SRS-075](requirements/SRS-075-settings-dialog.md) (1b, design D2). The scope,
export and lock decisions below are still open

**What.** One typed settings store with defaults, persistence, change
notification and schema migration — plus a dialog grouping settings by category
instead of scattering them through menus.

**Why now.** Persistence already exists ad hoc: `QSettings` holds window
geometry in [session.py](dicomviewer/app/session.py), the recent-files list
in [recent.py](dicomviewer/app/recent.py), and since SRS-043 the editing choice
in [window.py](dicomviewer/app/window.py). SRS-044 adds keys under `update/`.
The architecture is half-built by accident; making it deliberate now keeps
items 3 and 7 from each inventing their own keys too.

**Likely categories,** taking the cue from generic viewers: startup behaviour
and default tab, display defaults (window/level presets, invert, fit mode),
dictionary paths (item 3), anonymisation profiles (item 7), logging verbosity
(item 12, currently `DICOMVIEWER_LOG_LEVEL`), update checks (item 5). The
editing gate (item 2, `DICOMVIEWER_EDITING`) belongs here too, with one caveat
the others do not carry: it has to resolve before the first window is built, so
a settings store that loads lazily would have to be asked for it eagerly.

**Decisions:** per-user vs. per-machine scope; whether a settings file can be
exported and dropped onto other machines for clinic deployment; whether any
setting may be locked by an administrator.

## 2. Viewing vs. editing mode

**Status:** Done — [SRS-043](requirements/SRS-043-viewing-and-editing-modes.md)

Specified as ready, and built as specified: `DICOMVIEWER_EDITING`, read once at
start-up, resolved in one place (`dicomviewer/editing.py`) into an immutable
session property. Off unless truthy, which makes the default what the product
is — an inspector, with editing as the exception.

Every bullet shipped: the truthy spellings case-insensitively, the unrecognised
value logged and treated as off, the gate applied at **construction** so there
is no greyed-out Save to ask about, the save routine checking the predicate
independently, the mode stated unobtrusively in the status bar, and both states
covered by tests in one process rather than by a build flag.

**Three things the sketch did not say, and the requirement now does.**

- **There is no Edit menu to remove.** The mutation gestures are a double-click
  on a tag row, a click on a sector wheel, and Save / Save As. The first two
  are gestures rather than commands, so "never created" means the signal is
  never connected and the widget never emits — and the sector wheel drops its
  pointing-hand cursor, which was advertising an action the session does not
  have.
- **Belt and braces is three places, not one.** Save was the bullet, but the
  edit dispatch and the sector write-back also change the dataset that Save
  writes, so each re-asks the mode for itself and records the refusal through
  SRS-042.
- **The predicate resolves to a small object, not a boolean.** It carries what
  decided the mode, which is the line item 6 needs when it adds a licence check
  ahead of the variable — and the support question "which resolver granted
  editing?" is answered by the diagnostics report rather than by guesswork.

**Not done, as specified:** no obfuscation, no hashing, no compiled check.

This predicate is the seam item 6 reuses; whether the variable survives in
release builds is item 6's decision, not this one's.

**Since extended: File → Enable Editing.** An app started from the Finder has
no practical way to be handed an environment variable, so the mode is now also
a checkable menu command that switches a running window at once and is
remembered for the next launch (SRS-043, AC-043-13 and AC-043-14). The variable
still works and outranks the remembered choice for the launch it is set on. The
gestures' signals are now connected in both modes; the widgets not emitting, and
the three mutation paths re-asking the mode, are what stand in the way.

## 3. Private dictionaries

**Status:** In part — DCMTK's `private.dic` is bundled (BSD-3-Clause, with
its licence) and names private elements in the tags panel and the tag CSV:
[SRS-073](requirements/SRS-073-private-dictionary.md) (3a). User dictionaries,
VR conversion and Topcon entries are still to come

**What.** Load private data dictionaries so vendor blocks resolve to readable
names and VRs instead of unknown elements with raw values.

**How private tags actually work.** An element `gggg,00xx` reserves the range
`gggg,xx00`–`gggg,xxFF` for the private creator string it holds. Lookup is
therefore keyed on *(creator string, group, element offset)* — never on the tag
number alone, because two vendors can own the same group in different files.

**Decisions:**

- **Format.** DCMTK's `private.dic` is the de facto interchange format, and GDCM
  ships a large derived set covering Philips, Siemens and Toshiba — parsing it
  buys existing content for free. A JSON form is nicer to hand-edit. Possibly
  both: import `private.dic`, store normalised.
- **Runtime.** pydicom supports registering private dictionary entries at
  runtime, so the display path changes little once entries are loaded.
- **Storage.** A bundled baseline plus a user dictionary folder (path set under
  item 1); a "reload dictionaries" action beats restarting.
- **Ophthalmic gap.** Public dictionaries are thin on Topcon; expect to build
  that one by observation from real files. Topcon first, since that is where the
  sector work already lives.

**Composes with item 7** — private blocks are exactly what naive anonymisers
miss, and PS3.15's *Retain Safe Private* option needs to know which private tags
are safe.

## 4. Research: broader DICOM support

**Status:** Research

The viewer is shaped around OCT reports and encapsulated PDF. This research asks
what serving a wider user base actually costs, on three separate axes:

- **SOP classes.** Ophthalmic Photography 8/16-bit, Ophthalmic Tomography,
  Ophthalmic Thickness Map (Sup 152), Wide Field Ophthalmic Photography
  (Sup 173), Secondary Capture, Structured Reporting, Encapsulated PDF/CDA. Each
  is a display problem, not only a parsing problem — an SR is a tree, not an
  image.
- **Transfer syntaxes.** Implicit/explicit VR is free; JPEG baseline, JPEG-LS
  and JPEG 2000 each mean a decoder dependency (pylibjpeg, GDCM, Pillow) with
  real cost in frozen-build size, licensing and per-platform wheel availability.
  This is the axis most likely to hurt.
- **Data shapes.** Multi-frame with per-frame functional groups, waveforms,
  segmentation, colour spaces beyond the current path.

**Output:** a written recommendation ranking candidates by user reach against
effort and dependency weight. Not an implementation.

## 5. Remote update support

**Status:** Specified — [SRS-044](requirements/SRS-044-check-for-and-install-updates.md),
planned in [UPDATER_PLAN.md](UPDATER_PLAN.md)

The research question was "check, download, signature verification and
in-place replacement". The answer, as specified:

- **Check.** *Help → Check for Updates…* always, and an automatic check only
  once the user turns it on. One signed `update.json` is read from a fixed
  HTTPS URL that always serves the newest release. Nothing is sent but the
  request itself.
- **Trust.** An Ed25519 signature over the manifest, which pins each
  installer's size and SHA-256 digest. The key stays on the developer's Mac, so
  the person who publishes a release is the person who signs it, and access to
  GitHub alone cannot ship an update. TLS and platform code signing are kept,
  but neither is relied on: Windows signing is optional in this pipeline.
- **Replace.** Windows runs the existing Inno Setup installer silently; it
  already knows how to upgrade in place. macOS stages the new bundle beside the
  old one, checks it, and swaps the two with a short script after the app
  exits, with a rollback. A portable copy, a copy run from the disk image and a
  copy in a folder the user can't write all get *Open Release Page* instead.
- **Never downgrade**, and always run the unsaved-edit guard before quitting to
  install.

**What changed since this was a sketch.** "Distributed by hand" stopped being
true: tags now produce installers and a draft release in CI, and macOS builds
are notarized. That made the sketch's two stages — a check that opens a
download page, then in-place replacement — one requirement delivered in
phases. The check ships first, as the plan's Phase 2.

**Open before Phase 1:** where the channel is hosted. The repository is
private, and whether the binaries, which carry the Topcon private-tag handling,
may be published at all is not a technical question (plan, decision D1).

## 6. Research: monetisation

**Status:** Research

Models to weigh: one-off licence, subscription, free viewer with paid editing,
site licence. Each implies key issue and validation, offline grace, feature
gating and a trial mode.

**Architecture.** Item 2 already answers where the gate lives. Monetisation adds
no second gating mechanism — it changes how the one predicate resolves, from
environment variable to licence check. Resolver order: valid licence →
environment variable → off.

- Decide deliberately whether the variable survives in release builds. Leaving it
  in makes the paid feature free to anyone who reads this file, so it is likely
  honoured only in development and internal builds, behind a build-time constant.
- Keep a developer path that does not require issuing yourself a licence — the
  original verification-testing use must keep working.
- Log which resolver granted editing; that line answers the support question.

If licensing happens: signed tokens (Ed25519, public key in the binary, offline
verification, grace period). A client-side check is breakable; its job is making
forgery infeasible and keeping honest customers honest. No obfuscation.

**Regulatory framing belongs in this research.** Selling a tool that edits
clinical data raises questions this backlog does not attempt to answer.

### Dependency licences: decided, permissive

**Status:** Decided 2026-10-21 — permissive. Done. The application itself is
licensed under Apache-2.0 (decided 2026-10-22), copyright Erkka Karjalainen:
LICENSE and NOTICE at the repository root, bundled by both installers, with
NOTICE also opening THIRD_PARTY_NOTICES.txt. Apache-2.0 over MIT for its
explicit patent grant and trademark clause.

The installers bundle every dependency, so their licences govern what is
shipped. PyMuPDF (AGPL-3.0) and PyQt6 (GPL-3.0) would each have obliged the
whole application to be released under their terms, which also defeats the
paid-editing model above. Both were replaced:

| Dependency | Licence | In place of |
|---|---|---|
| pypdfium2 (PDFium) | BSD-3-Clause / Apache-2.0 | PyMuPDF, AGPL-3.0 |
| PySide6-Essentials, shiboken6 | LGPL-3.0 | PyQt6, GPL-3.0 |
| pydicom, numpy, cryptography | MIT / BSD / Apache-2.0 | — |

The LGPL lets the application keep a licence of its own as long as Qt stays a
separate, replaceable library, as it is in the PyInstaller and py2app bundles,
and the bundle says so and where Qt's source is: every installer now carries
THIRD_PARTY_NOTICES.txt (packaging/third_party_notices.py), and
tests/test_release_inputs.py fails if an AGPL or GPL-only library comes back.

What waited on this decision is done: the PDF half of P1 item 8 (pages drawn
on demand, page-count and page-size limits; #26), and P1 item 10 (`import fitz`
gone with PyMuPDF; release builds from a hashed lock file).

Have the final arrangement checked by someone qualified before selling; the
summary above is orientation, not legal advice.

## 7. Anonymisation / de-identification

**Status:** Idea

**What.** One action that removes or replaces identifying elements per a
configurable profile, with a preview of every change before anything is written.

**Anchor it to the standard.** PS3.15 Annex E defines the Basic Application
Level Confidentiality Profile plus named options — *Retain Safe Private*,
*Retain UIDs*, *Retain Longitudinal Temporal Information*, *Retain Patient
Characteristics*, *Retain Device Identity*, *Retain Institution Identity*,
*Clean Descriptors*, *Clean Pixel Data*. Express a profile as "basic profile +
these options" so the result is describable to whoever asks, and so
`De-identification Method` can be written honestly into the output.

**The PDF trap, and it is the important one.** This viewer's primary content is
encapsulated PDF reports. The patient name is rendered *inside the PDF stream*
and inside burned-in report images. Clearing tags produces a file that looks
anonymised and is not. Any anonymisation feature here must either handle the
encapsulated document and burned-in pixels, or refuse loudly and say why.
Shipping the tag-only half silently would be worse than shipping nothing.

**Also settle:** UID remapping that stays consistent across a set of files
(item 8); whether dates are shifted by a constant offset rather than blanked, to
keep intervals meaningful; what happens to private blocks (item 3).

## 8. Batch operations across a folder

**Status:** Idea

Apply an edit, an anonymisation profile or an export to every file in a folder —
the DicomBrowser model. Sibling-file browsing already implies users work in
folders, not single files.

**What makes it safe:** a dry run listing affected files and elements; writing to
an output folder rather than in place by default (in-place batch writing
multiplies the non-atomic-save problem already tracked in known issues); a
per-file success/failure report that can be saved; a stop that does not leave the
set half-converted.

## 9. Tag diff between two files

**Status:** Done — the bottom panel's Differences tab,
[SRS-078](requirements/SRS-078-tag-differences.md) (design D5)

Two datasets side by side, differing elements highlighted in three states —
only-in-A, only-in-B, changed. An ignore list for UIDs, timestamps and file meta
keeps the diff readable.

**Why it earns its place:** it is how you verify item 7 did what it claimed, how
you check an export pipeline against a reference file, and how you compare two
vendor exports of the same study. It turns the viewer into a verification tool
rather than a reading tool.

## 10. Export and reporting

**Status:** Done — [SRS-045](requirements/SRS-045-export-document-and-frames.md)
covers the PDF and the frames, [SRS-070](requirements/SRS-070-export-tags-and-sector-values.md)
the tags and the sector values

- ~~**Tag tree → CSV/JSON.**~~ Done, in the DICOM JSON Model (PS3.18) for the
  JSON side, respecting the tag filter.
- ~~**Extract the encapsulated PDF to a `.pdf` file.**~~ Done. Byte for byte,
  less the one NUL DICOM pads an odd length with — trimmed by Encapsulated
  Document Length when the file declares it. Offered even when the document
  will not render, because another reader may manage it.
- ~~**Rendered frame → PNG**, with the current window/level applied.~~ Done,
  for the frame on screen and for every frame into a folder. Full resolution,
  8-bit grayscale kept as grayscale, and pixels only: no text chunks.
- ~~**Sector values → CSV** for downstream analysis.~~ Done.

What specifying the two settled: an export is not an edit, so it sits outside
item 2's gate — and its own rule, that the open file is never a target, is
enforced by the command rather than left to the save dialog. Left out on
purpose: the stored 16-bit values, compressed frames in their original
encoding, non-PDF encapsulated documents, and images or PDFs hidden in private
binary elements. The last is the one most likely to be asked for next; it
belongs with item 20's raw inspector, which is where such an element is found.

Respect the active tag filter when exporting the tree — "export what I am
looking at" is the expected behaviour.

## 11. Undo/redo for edits

**Status:** Done — [SRS-080](requirements/SRS-080-undo-redo-changes.md): a history per slot, the Edit menu, and the Changes tab with Revert File

A real edit history (Qt's undo stack) rather than the current
modified/unmodified flag, plus a visible list of pending changes and a "revert to
file on disk" action. Confidence in editing is a prerequisite for editing being
the paid half in item 6, and a reviewable change list pairs naturally with the
anonymisation preview in item 7.

## 12. Structured logging and a diagnostics view

**Status:** Done — [SRS-042](requirements/SRS-042-structured-logging-and-diagnostics.md)

Greenfield, as recorded: the codebase had no logging framework at all, which is
what made it cheap to do properly. All four bullets shipped.

- A rotating log file in the per-user log directory of each platform, verbosity
  from `DICOMVIEWER_LOG_LEVEL` until item 1 has somewhere better to keep it.
- **Help → Recent Problems**, listing this session's warnings and errors, with
  the log file's location and a *Copy Diagnostics* button.
- **Copy diagnostics** is SRS-039's environment block plus what 12 adds around
  it: the open file's SOP class, transfer syntax, device, geometry and element
  count, and the problem record.
- **No element values, by default no paths.** The rule the backlog asked for
  turned out to need one more step than it stated. A filesystem path is an
  element value by another route — a clinical export is routinely named for the
  patient — so every path in a record, including one inside a third-party
  exception message, is replaced by a stable digest of itself. The digest, not
  a placeholder, so that two lines about one file are still recognisable as
  such. `DICOMVIEWER_LOG_PATHS=1` turns it off for someone debugging their own
  machine.

One thing the sketch did not anticipate and the requirement states plainly: an
exception message may quote the value a decoder rejected, and that text is
recorded because it *is* the finding. Everything the application composes
itself names tags, VRs and SOP classes only.

## 13. Crash and usage telemetry

**Status:** Research

Opt-in, disclosed, off by default. Shares the network and privacy story with
item 5, and would tell item 6 which features are actually used. Lowest priority
here and the highest trust cost — for a tool handling patient data, "does it
phone home" is a question that must be answerable in one sentence.

---

## Additions from a look at generic viewers

### 14. Study/series hierarchy and DICOMDIR

**Status:** In part — the smallest useful version is built, the explorer's
Studies view, [SRS-079](requirements/SRS-079-study-series-grouping.md)
(design D6); `DICOMDIR` reading is still to come

Every general viewer (MicroDicom, Weasis, Slicer) presents a folder as
Patient → Study → Series → Image rather than as a flat file list, either by
reading a `DICOMDIR` index or by scanning headers. Sibling browsing here is
currently flat.

**Smallest useful version:** scan headers only (no pixel data) for the open
folder, group by PatientID / StudyInstanceUID / SeriesInstanceUID, show the tree
beside the file list, cache the scan. `DICOMDIR` parsing is a separate later
step and matters mainly for media exports.

Turns "a folder of exports" into something navigable, and is a precondition for
item 8 feeling safe — you can see the set before you act on it.

### 15. Search across the dataset

**Status:** Done — [SRS-041](requirements/SRS-041-search-across-the-dataset.md)

The original sketch read "the current filter narrows the tag tree by name; add
value search". That was wrong about the starting point, and the correction is
worth keeping: SRS-014's filter already matched **all four columns, value
included**, and already expanded the ancestors of a match. Two of the three
bullets were half-built.

What was actually missing, and is now done:

- **The truncation blind spot.** `format_value` caps a displayed value at 200
  characters and the filter matched the displayed text, so nothing past the cap
  could be found.
- **The binary blind spot, and the one that mattered.** A binary or UN element
  displays as `[Binary: N bytes]`, so nothing inside it was findable — and a
  private UN block is where a vendor puts what you are looking for. This is
  what made "where is this patient ID actually stored?" unanswerable. It is
  also why this composes with item 3: the same blocks, named rather than
  searched.
- **Match count with next/previous.** Filtering answered "which rows match" by
  elimination; the third of eleven matches still had to be found by eye.

**Lookup by tag number or keyword** needed no new mechanism: `0010,0010` and
`PatientName` were always queries, because the Tag and Description columns were
always matched. What they lacked was the jump, which the stepping now supplies.

**Not done, deliberately:** regular expressions, field-scoped queries
(`PatientName:Doe`), and search across files. The first two are a query
language — a bigger feature than the gap being closed, and one that should
follow evidence that substring search is insufficient. The third belongs with
item 14, which is what would make a file set navigable at all.

### 16. Validation and conformance checking

**Status:** Built — [SRS-046](requirements/SRS-046-validate-the-open-file.md): the rules (16a) and the Problems panel (16b), in the bottom panel of [SRS-074](requirements/SRS-074-bottom-panel.md). Required elements per SOP class are its next revision

A panel listing what is wrong with the file, in the spirit of `dciodvfy`
(dicom3tools), which checks a file against the IOD requirements of PS3.3, the
encoding rules of PS3.5 and the dictionary of PS3.6.

**A useful subset is achievable in-process,** without shipping a validator:

- VR and value multiplicity against pydicom's dictionary;
- malformed DA/TM/DT/UI/IS/DS values;
- missing Type 1 / Type 2 elements for the file's SOP class;
- file-meta consistency — Media Storage SOP Class UID vs. SOP Class UID,
  declared vs. actual transfer syntax;
- pixel-data sanity — declared rows × columns × frames × bits vs. actual length.

**Why this may be the strongest item on the list.** The tool's real job today is
verifying vendor exports for a work project. A "what is wrong with this file"
panel is that job, automated — and it is the feature the free competing tag
viewers do not have.

**What specifying it settled.** SRS-046 takes every bullet above except the
Type 1/Type 2 one, as a catalogue of 22 rules with stable IDs. The missing-element
bullet is the expensive one — it needs PS3.3 module tables per SOP class and
the 1C/2C condition logic — so it is recorded as the second revision, starting
with the SOP classes this viewer actually sees. Two panel decisions came out of
writing it: an empty result names what was *not* checked rather than implying
conformance, and the Validation tab never raises itself on load. Writing the
criteria also showed that the test factory's own files fail three of the rules
(no preamble, mismatched instance UIDs, no Private Creator), which the
implementation's tests should use as their first check.

### 17. Display fundamentals

**Status:** In part — VOI LUT, functional-group VOI and actual size are
[SRS-071](requirements/SRS-071-voi-lut-and-actual-size.md) (17a); drag to
window, zoom and pan are [SRS-059](requirements/SRS-059-tool-rail.md); the
pixel probe and named presets are
[SRS-077](requirements/SRS-077-pixel-probe-and-window-presets.md) (17b)

The known-issues folder already tracks the correctness bugs here (rescale
slope/intercept, palette colour, MONOCHROME1 inversion, YBR conversion). This
item is the feature layer above them — what a radiology-trained user expects
before trusting an image at all:

- the full modality LUT → VOI LUT → presentation pipeline, honouring
  `VOILUTSequence` and named `WindowCenterWidthExplanation` presets rather than
  only the numeric pair;
- drag-to-window with the mouse, the near-universal gesture;
- zoom and pan, with fit / 1:1 / actual-size;
- **pixel probe** — stored value, rescaled value and display value under the
  cursor, which doubles as the debugging tool for everything above;
- frame navigation by keyboard, with a frame position indicator.

### 18. Ophthalmic specifics

**Status:** In part — laterality in the header strip ([SRS-040](requirements/SRS-040-present-header-summary-strip.md)); the sector wheels generalised ([SRS-081](requirements/SRS-081-sector-layouts.md)). Sector Analysis is for Topcon Maestro's JSON sector data only ([SRS-082](requirements/SRS-082-sector-analysis-topcon-only.md)), so the ETDRS grid from other sources is not shown. Thickness maps remain, with item 4

The niche the viewer already occupies, made explicit:

- **Laterality.** Surface `Image Laterality` / `Laterality` prominently. OD/OS
  confusion is the classic error in ophthalmology, and every ophthalmic viewer
  labels it in the corner of the image.
- **Generalise the sector wheels.** RNFL-12 and Macula-6 are Topcon layouts
  hard-wired today. A config-driven layout definition would let the same widget
  render the **ETDRS 9-subfield grid** — the standard macular layout — and other
  vendors' schemes.
- **Thickness maps** as a display type (Sup 152), tied to item 4.

### 19. Header summary strip

**Status:** Done — [SRS-040](requirements/SRS-040-present-header-summary-strip.md)

A compact, always-visible strip: patient name and ID, study date, modality,
laterality, manufacturer and model. Today file identity lives in the status bar
only and everything else needs hunting through the tree.

Cheap, and it orients the reader before they face three thousand elements. It is
also, by construction, exactly the field list item 7 must clear — which makes it
a ready-made before/after view for anonymisation.

**Cut from the original sketch:** SOP class, transfer syntax, frame count and
file size. The strip answers *whose scan is this, and what made it*; those four
are encoding facts, they push the fields a reader actually scans off to the
right, and each is already reachable — file size in the status bar under
SRS-016, the rest in the tree. Should they earn their way back, they belong in
20's raw inspector or in 16's validation panel, where the encoding is the
subject rather than a caption. *Since then a user has asked for SOP class back,
and item 21 makes the case for it; the other three stay out.*

**What shipping it settled.** Absent, present-but-empty and undecodable are
rendered as three different things, because PS3.15 removes some elements and
blanks others and item 7 will need to show which happened. Laterality reads
`Image Laterality` and falls back to `Laterality`, shown as stored — the OD/OS
mapping stays with item 18.

### 20. Raw element inspector

**Status:** Idea

A hex/byte view for binary, UN and undecodable elements, showing declared length,
actual length and a best-effort text rendering. Binary elements are correctly not
editable, but they are currently not *inspectable* either, which is where
investigations of odd vendor files tend to stall.

---

## Additions from user feedback

From a colleague using the tool, 2026-10-20. What they liked, as it stands:
the file name is visible, and the patient and study basics sit together in one
row (SRS-040). Each item starts with the request, then what it would take.

### 21. SOP class in the header strip

**Status:** Done — [SRS-069](requirements/SRS-069-sop-class-in-header-strip.md), amending [SRS-040](requirements/SRS-040-present-header-summary-strip.md)

**Request.** Add SOP Class UID to the header strip.

**Why reverse the cut.** Item 19 dropped SOP class along with transfer syntax,
frame count and file size as "encoding facts", and left the door open for them
to earn their way back. SOP class should, because it is not really an encoding
fact. It says *what kind of object this is*: an OCT volume, a fundus photograph,
an encapsulated PDF report, a secondary capture. In a Topcon export folder those
sit next to each other under the same patient. Without SOP class, the strip
says whose scan it is but not which of the scans. Modality does not settle it:
`OPT`, `OP` and `DOC` are coarser, and vendors fill Modality in loosely.
Transfer syntax, frame count and file size stay out.

**How.**

- **Show the registered name, not the dotted UID.** `Encapsulated PDF Storage`
  tells the reader something; `1.2.840.10008.5.1.4.1.1.104.1` does not.
  pydicom already knows the names, and `_uid_text` in
  `dicomviewer/diagnostics.py` already does this lookup for the diagnostics
  report. An unregistered or private UID is shown as stored.
- **The tooltip carries the tag `(0008,0016)` and the full UID,** as AC-040-7
  already requires of every field.
- **Place it right after Modality,** so the two "what is it" fields read
  together.
- **Width.** Some names run past the 48-character cap
  (`Multi-frame True Color Secondary Capture Image Storage`). Start by
  accepting the truncation, since the tooltip already shows the full name. A
  short-name table for the dozen classes this tool actually sees is the
  follow-up if truncation proves annoying.
- The absent / empty / unreadable rules apply unchanged.

**Not this item:** checking SOP Class UID against Media Storage SOP Class UID in
the file meta. That is a conformance finding and belongs to 16.

**What changes in SRS-040:** AC-040-1 and AC-040-2 go from seven fields to
eight, SOP class leaves the "Deliberately excluded" list, and one new criterion
covers name-versus-UID display. In code: one entry in `_FIELDS` in
`dicomviewer/core/header.py`, plus a branch in `_presented`.

### 22. Two files side by side

**Status:** Done — the redesign's slot layouts, [SRS-056](requirements/SRS-056-two-slots.md) and [SRS-058](requirements/SRS-058-four-slots-and-one-large.md)

**Request.** Open two files next to each other to compare them.

**Where the app stands.** It is single-window by construction.
`DicomApplication` holds exactly one window (`set_window`), the macOS FileOpen
event and Dock reactivation both go to that window, and geometry and splitter
state are a single set of `QSettings` keys. The window itself is already
self-contained: the dataset, the modified flag, the tree, the image panel and
the sector panel all live on the instance. A second instance mostly works; the
single-window assumption sits in the plumbing around it.

**Smallest useful version: more than one window.** Add *File → New Window*, and
*Open in New Window* from the open dialog, Recent Files and drag with a
modifier. The OS handles the side-by-side placement (macOS tiling, Windows
Snap). This compares images, sector wheels and tags at once, and it is probably
what "two files side by side" means today. What has to change:

- the application keeps a list of windows, and FileOpen goes to the active
  window, or to a new one if none is visible;
- Quit runs every window's unsaved-edit guard, not just one (SRS-009, SRS-037);
- geometry: the last window closed writes the layout, and each new window
  cascades from it instead of opening exactly on top;
- the editing mode is a session property (SRS-043), so *File → Enable Editing*
  has to switch every open window, not only the one whose menu was used;
- the diagnostics report and Recent Problems carry per-file context, so with
  two files open the report has to say which window it came from.

**The payoff version is item 9.** Two windows put two datasets in front of the
reader; 9 is what highlights the differences. A *Compare with…* action that
takes the other window's dataset is the natural bridge. If two windows turn out
not to be enough, an intermediate step is two tag trees aligned by tag that
scroll together.

**Ask the colleague** what they are comparing: two images (left eye against
right, baseline against follow-up) or two headers (two vendor exports, a file
before and after an edit). Two windows fully cover the first; the second needs
9.

### 23. Save edits to several files at once

**Status:** Research — there are two readings of the request, and which one is
meant decides the size.

**Request (nice-to-have).** Save changes to several files in one go. Today,
editing a field and then moving to another file first asks whether to save.

**Why it asks.** The window holds one dataset and one `_modified` flag.
`load_file` replaces the dataset, so `_confirm_discard_if_modified` (SRS-009)
has to settle the edits before the switch: there is nowhere to keep them.

**Reading A: edits survive navigation, then one Save All.** Edit file 1, press
▶, edit file 2, press ▶, edit file 3, then *File → Save All (3)*. The complaint
about the prompt points to this reading.

- **Keep pending state per file, keyed by path.** Store an edit log (tag → new
  value) and replay it on save, instead of keeping whole datasets in memory:
  OCT volumes are large, and an edit log is also what item 11's undo stack and
  pending-changes list are made of.
- Going back to an edited file shows the edited version, not the one on disk.
- The modification indicator (SRS-022) has to cover the whole set, not only
  the open file: a count next to the ◀ ▶ position, and marked entries in
  whatever list item 14 adds.
- Close and Quit list every unsaved file, not only the current one.
- **Save All is atomic per file, not across the set.** The temp-and-replace in
  `_write_dataset` already makes each write atomic, so a failure partway
  through needs a per-file result: the same report item 8 needs.
- If a file changed on disk between the edit and the save, detect it (mtime
  and size) and refuse that file rather than overwrite it.

**Reading B: one edit applied to many files.** For example, set the same
Institution Name or fix the same tag across a folder. That is item 8 (dry run,
output folder, per-file report), and changing the prompt does not help with it.

**A cheaper stopgap for A, at a cost:** a "save automatically when switching
files" option in the Unsaved Changes dialog. It removes the friction with a few
lines of code, but it writes clinical files in place with no review step, which
goes against treating editing as the deliberate exception. Use it only if A is
what is wanted and the full version cannot wait.

**Ask the colleague** which reading they meant. The wording fits both; the
complaint about the prompt fits A.

**Pairs with 11.** One change model serves both: 11's pending-changes list is
the review screen Save All should show before writing anything, so build them
together. This request, from someone editing several files in a row, is also
the first real evidence for 11's condition "once editing is used more than
occasionally".

---

## References

- [PS3.15 Annex E — Attribute Confidentiality Profiles](https://dicom.nema.org/medical/dicom/current/output/chtml/part15/chapter_e.html)
- [dciodvfy — DICOM validator (dicom3tools)](https://www.dclunie.com/dicom3tools/dciodvfy.html)
- [pydicom — private data elements](https://pydicom.github.io/pydicom/stable/guides/user/private_data_elements.html)
- [DCMTK `private.dic`](https://github.com/InsightSoftwareConsortium/DCMTK/blob/master/dcmdata/data/private.dic)
- [Weasis DICOM Explorer — patient/study/series model](https://weasis.org/en/tutorials/dicom-explorer/)
- [MicroDicom — browsing images](https://www.microdicom.com/dicom-viewer-user-manual/browse-images.html)
- [Supplement 110 — Ophthalmic Tomography Image Storage](https://www.dicomstandard.org/News/ftsup/docs/sups/sup110.pdf)
- [Supplement 152 — Ophthalmic Thickness Map Storage](https://www.dicomstandard.org/News-dir/ftsup/docs/sups/sup152.pdf)
