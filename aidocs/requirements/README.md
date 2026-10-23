# Software Requirements Specification — DICOM Viewer

Requirements reverse-engineered from the implementation at commit `e10dfd5`.
Each requirement lives in its own file, is phrased "The system shall...", and
carries numbered acceptance criteria written to be executable as verification
tests.

## How to read these

- **Requirement** — what the system does, in a single normative statement.
- **Rationale** — why the behaviour exists, so a future change can tell an
  intentional constraint from an accident of implementation.
- **Acceptance criteria** — independently verifiable statements, identified as
  `AC-<req>-<n>` so a test can cite exactly what it covers.
- **Source** — the modules implementing the requirement. These name modules
  rather than line ranges, so that ordinary edits do not silently invalidate
  them. The application was a single `main.py` when these requirements were
  written; it is now the `dicomviewer` package, and the sources were remapped
  when it was split.
- **Known deviation** — where the current code does not satisfy the requirement
  as stated. The requirement records the intended behaviour and the deviation
  records the gap, with a cross-reference to the finding in
  [`../code-review.md`](../code-review.md). Fourteen requirements carry one.

A requirement marked *Specified* has been written ahead of its code and
accepted, but is not implemented yet; its acceptance criteria describe the
target, and nothing in the suite verifies them until the implementation lands.

A requirement marked *Implemented with known deviation* is expected to fail the
acceptance criteria named in its deviation section until the referenced finding
is fixed. That is deliberate: it makes the requirement set usable as a
regression baseline rather than a description of current bugs.

A requirement marked *Specified* has been written and accepted but not yet
built. Its source field names the modules it is planned to live in, and its
acceptance criteria are the definition of done.

## Index

### File access

| ID | Title | Status |
|---|---|---|
| [SRS-001](SRS-001-open-file-via-dialog.md) | Open a DICOM file from a file dialog | Implemented |
| [SRS-002](SRS-002-open-file-by-drag-and-drop.md) | Open a file by drag and drop | Implemented |
| [SRS-003](SRS-003-open-file-from-command-line.md) | Open a file supplied on the command line | Deviation |
| [SRS-004](SRS-004-open-file-from-os-request.md) | Open a file from an operating system open request | Implemented |
| [SRS-005](SRS-005-recent-files-list.md) | Maintain a list of recently opened files | Implemented |
| [SRS-006](SRS-006-lenient-dicom-reading.md) | Read non-conformant DICOM files leniently | Implemented |
| [SRS-007](SRS-007-report-unreadable-files.md) | Report unreadable files without terminating | Implemented |

### Folder navigation

| ID | Title | Status |
|---|---|---|
| [SRS-008](SRS-008-browse-sibling-files-in-folder.md) | Browse sibling DICOM files in the containing folder | Implemented |
| [SRS-009](SRS-009-protect-unsaved-edits-on-switch.md) | Protect unsaved edits when switching files | Deviation |
| [SRS-049](SRS-049-file-strip.md) | Show the folder's files as a strip of square previews | Implemented |
| [SRS-050](SRS-050-arrow-keys-switch-files.md) | Switch files with the Left and Right arrow keys | Implemented |
| [SRS-051](SRS-051-long-folders-preview-cache.md) | Make previews only in view, keep them, and count n / N on the strip | Implemented |
| [SRS-057](SRS-057-slot-letters-on-previews.md) | Show on the file strip which file is in which slot | Implemented |
| [SRS-061](SRS-061-explorer-panel.md) | Browse folders in an explorer panel | Implemented |
| [SRS-079](SRS-079-study-series-grouping.md) | Group a folder's files by patient, study and series | Implemented |
| [SRS-068](SRS-068-images-and-pdfs.md) | Open ordinary images and PDFs beside the scans | Implemented |

### Tag browsing

| ID | Title | Status |
|---|---|---|
| [SRS-010](SRS-010-present-dataset-as-tag-tree.md) | Present the dataset as a four-column tag tree | Deviation |
| [SRS-011](SRS-011-format-element-values-for-display.md) | Format element values for display | Implemented |
| [SRS-012](SRS-012-represent-sequences-as-nested-items.md) | Represent sequences as nested tree items | Implemented |
| [SRS-013](SRS-013-tolerate-undecodable-elements.md) | Continue rendering when an element cannot be decoded | Implemented |
| [SRS-014](SRS-014-filter-tag-tree.md) | Filter the tag tree by substring | Implemented |
| [SRS-015](SRS-015-expand-and-collapse-tree.md) | Expand and collapse the whole tag tree | Implemented |
| [SRS-016](SRS-016-report-file-identity-in-status-bar.md) | Report file identity and size in the status bar | Implemented |
| [SRS-040](SRS-040-present-header-summary-strip.md) | Present a header summary strip | Implemented |
| [SRS-041](SRS-041-search-across-the-dataset.md) | Search across the dataset | Implemented |
| [SRS-069](SRS-069-sop-class-in-header-strip.md) | Show the SOP class in the header strip | Implemented |
| [SRS-073](SRS-073-private-dictionary.md) | Name private elements from a bundled private dictionary | Implemented |
| [SRS-052](SRS-052-tags-panel.md) | Show the tags in a grouped panel beside the image | Implemented |
| [SRS-053](SRS-053-fold-tags-panel.md) | Fold the tags panel to a rail, or hide it | Implemented |
| [SRS-054](SRS-054-filter-tags-in-panel.md) | Filter the tags from the panel, and keep the filter across files | Implemented |
| [SRS-078](SRS-078-tag-differences.md) | Show how two slots' files differ, tag by tag | Implemented |

### Tag editing

These requirements describe an **editing session**. Since
[SRS-043](SRS-043-viewing-and-editing-modes.md) the application is read-only
unless editing is enabled (*File → Enable Editing*, or
`DICOMVIEWER_EDITING`), and in a read-only session the
gestures below do not exist. Their criteria are unchanged; what changed is that
a session may not be one.

| ID | Title | Status |
|---|---|---|
| [SRS-017](SRS-017-edit-element-by-double-click.md) | Edit an element value by double-click | Implemented |
| [SRS-018](SRS-018-prevent-editing-binary-elements.md) | Prevent editing of binary and pixel data elements | Implemented |
| [SRS-019](SRS-019-parse-edited-values-by-vr.md) | Parse edited values according to value representation | Deviation |
| [SRS-020](SRS-020-accept-na-marker-in-numeric-tags.md) | Accept the "n/a" marker in numeric elements | Implemented |
| [SRS-021](SRS-021-edit-sequences-as-dicom-json.md) | Edit sequence elements as DICOM JSON | Deviation |
| [SRS-022](SRS-022-indicate-unsaved-modifications.md) | Indicate unsaved modifications | Implemented |
| [SRS-080](SRS-080-undo-redo-changes.md) | Undo, redo and review a file's changes | Implemented |

### Image viewing

| ID | Title | Status |
|---|---|---|
| [SRS-023](SRS-023-render-pixel-data.md) | Render pixel data as a viewable image | Deviation |
| [SRS-024](SRS-024-apply-photometric-interpretation.md) | Apply photometric interpretation | Deviation |
| [SRS-025](SRS-025-navigate-multi-frame-images.md) | Navigate multi-frame images | Deviation |
| [SRS-026](SRS-026-window-centre-and-width-controls.md) | Provide window centre and width controls | Implemented |
| [SRS-027](SRS-027-derive-default-window-settings.md) | Derive default window settings | Deviation |
| [SRS-028](SRS-028-fit-image-to-viewport.md) | Fit the displayed image to the viewport | Implemented |
| [SRS-071](SRS-071-voi-lut-and-actual-size.md) | Show a grayscale image through its VOI LUT, and at actual size | Implemented |
| [SRS-077](SRS-077-pixel-probe-and-window-presets.md) | Probe the pixel under the pointer, and window by named presets | Implemented |
| [SRS-059](SRS-059-tool-rail.md) | Reach the image tools from a tool rail | Implemented |
| [SRS-060](SRS-060-dock-tools-left-or-right.md) | Dock the tool rail left or right, or hide it | Implemented |
| [SRS-029](SRS-029-render-encapsulated-pdf.md) | Render encapsulated PDF documents | Deviation |

### Sector analysis

| ID | Title | Status |
|---|---|---|
| [SRS-030](SRS-030-detect-and-display-rnfl-12-sectors.md) | Detect and display RNFL-12 sector data | Implemented |
| [SRS-031](SRS-031-detect-and-display-macula-6-sectors.md) | Detect and display Macula-6 sector data | Implemented |
| [SRS-032](SRS-032-edit-sector-value-by-clicking-wheel.md) | Edit a sector value by clicking the wheel | Deviation |
| [SRS-033](SRS-033-select-initial-tab-by-content.md) | Select the initial right-hand tab by content | Implemented |
| [SRS-081](SRS-081-sector-layouts.md) | Draw sector values from layout definitions | Implemented |
| [SRS-082](SRS-082-sector-analysis-topcon-only.md) | Show Sector Analysis only for Topcon Maestro sector data | Implemented |

### Saving

Gated by [SRS-043](SRS-043-viewing-and-editing-modes.md) as the tag-editing
requirements above are: a read-only session builds neither command.

| ID | Title | Status |
|---|---|---|
| [SRS-034](SRS-034-save-dataset-to-original-file.md) | Save the dataset to its original file | Deviation |
| [SRS-035](SRS-035-save-dataset-to-new-location.md) | Save the dataset to a new location | Implemented |

### Verification

| ID | Title | Status |
|---|---|---|
| [SRS-046](SRS-046-validate-the-open-file.md) | Validate the open file | Implemented |

### Export

| ID | Title | Status |
|---|---|---|
| [SRS-045](SRS-045-export-document-and-frames.md) | Export the encapsulated document and the displayed frames | Implemented |
| [SRS-070](SRS-070-export-tags-and-sector-values.md) | Export the tags as CSV or DICOM JSON, and the sector values as CSV | Implemented |

### PACS

| ID | Title | Status |
|---|---|---|
| [SRS-062](SRS-062-pacs-server-settings.md) | Add a PACS server and test the connection | Implemented |
| [SRS-063](SRS-063-pacs-study-search.md) | Search a PACS server's studies | Implemented |
| [SRS-064](SRS-064-pacs-groups-and-open.md) | Group PACS results by scan type and open them into the slots | Implemented |
| [SRS-065](SRS-065-pacs-series-and-slots.md) | List a PACS study's series by scan type and open them into the slots | Implemented |
| [SRS-066](SRS-066-pacs-safety.md) | Say where each image came from, never show one cut short, and end the PACS session when idle | Implemented |

### Application behaviour

| ID | Title | Status |
|---|---|---|
| [SRS-036](SRS-036-persist-window-geometry-and-layout.md) | Persist window geometry and layout | Deviation |
| [SRS-037](SRS-037-macos-window-lifecycle.md) | Provide macOS window lifecycle behaviour | Implemented |
| [SRS-038](SRS-038-keyboard-shortcuts.md) | Provide keyboard shortcuts for primary commands | Implemented |
| [SRS-039](SRS-039-report-release-identity.md) | Report the release identity | Implemented |
| [SRS-042](SRS-042-structured-logging-and-diagnostics.md) | Record what happened, and make it sendable | Implemented |
| [SRS-043](SRS-043-viewing-and-editing-modes.md) | Separate viewing from editing | Implemented |
| [SRS-044](SRS-044-check-for-and-install-updates.md) | Check for and install updates | Specified |
| [SRS-047](SRS-047-colour-themes.md) | Draw the application in a dark or a light theme | Implemented |
| [SRS-048](SRS-048-app-shell.md) | Keep the title bar, activity rail and status bar in place | Implemented |
| [SRS-055](SRS-055-slot-model.md) | Hold a file and its views in one slot | Implemented |
| [SRS-056](SRS-056-two-slots.md) | Show two files side by side | Implemented |
| [SRS-058](SRS-058-four-slots-and-one-large.md) | Show four files, or one large beside two small | Implemented |
| [SRS-067](SRS-067-layout-presets.md) | Save a slot layout as a preset and apply it to a study | Implemented |
| [SRS-072](SRS-072-typed-settings-store.md) | Keep the settings in one typed store | Implemented |
| [SRS-074](SRS-074-bottom-panel.md) | Show a bottom panel under the slots | Implemented |
| [SRS-075](SRS-075-settings-dialog.md) | Show the settings in one window | Implemented |

## Unreachable code

None. `SectorConfigDialog` (`dicomviewer/sectors/config_dialog.py`), a dialog
for populating a sector wheel by hand that was never instantiated, was removed
in the code audit's clean-up (P3 item 22); its history is in git.

## Scope

These requirements describe observable behaviour of the application. They do not
cover the build and packaging scripts (`setup.py`, `dicomviewer.spec`,
`build_mac.sh`, `build_windows.bat`, `build_icons.py`), which are addressed in
the B-series findings of the code review. The one exception is AC-039-8: the
version a bundle declares is observable to the user who reads it in About or in
the operating system's own file information, so a packaging script restating it
is a defect in behaviour rather than in the build.

SRS-001 to SRS-038 were reverse-engineered from the implementation. SRS-039 to
SRS-043 were written alongside the features they specify, from the *Now* tier of
[`../FEATURE_IDEAS.md`](../FEATURE_IDEAS.md), and are the requirements here
written before their code rather than after it. SRS-040 is
filed under *Tag browsing* beside SRS-016 because the two divide one question —
SRS-016 reports the file, SRS-040 reports what is in it. SRS-041 sits beside
SRS-014 for the same reason: SRS-014 narrows the tree, SRS-041 widens what
narrowing it looks at and adds the step through what is left. SRS-042 is filed
under *Application behaviour* beside SRS-039, which it extends: SRS-039 says
which build is running, SRS-042 says what that build did and to what kind of
file. SRS-043 is filed there too, and is the one requirement in the set that
governs others rather than adding behaviour of its own: it decides whether the
nine editing and saving requirements apply to a given session at all, which is
why each of them now carries a precondition pointing at it. SRS-044 sits there
too, beside SRS-039, whose version it compares against, and it was written
before any of its code. Its plan is [`../UPDATER_PLAN.md`](../UPDATER_PLAN.md).

SRS-046 is the first requirement written from the *Next* tier rather than
*Now*, and the first filed under its own category: every requirement before it
presents or changes the file, and SRS-046 is the first to judge it. It is
recorded as *Specified* — accepted and not yet built — so that the catalogue of
rules, which is the part worth arguing about, can be settled before any code
depends on it. It amends SRS-033's tab count when it lands; SRS-033 carries a
note saying so.
Its rules were built after the UI redesign as the improvements backlog's R2
(feature idea 16a), and its panel follows as R7 (16b), so it is recorded as
implemented in part until R7 built the panel, in the bottom panel of SRS-074
rather than a third tab. The rules have no number of their own: one
catalogue split across two requirements would be two places to argue it.

SRS-045 is the second requirement from the *Next* tier and the first built
from it: the PDF and PNG half of feature idea 10. It is filed under its own
category because it is the first requirement whose output leaves the
application, and it is deliberately outside SRS-043's gate — an export writes
another file and never the open one, which is the rule it holds to instead.

SRS-047 is the first requirement from the UI redesign plan (step 1, theme
tokens and switch; the design sources are listed in
[`../design/README.md`](../design/README.md)). It is filed under *Application
behaviour* because a theme is a property of the whole application, not of any
one panel.

SRS-048 is step 2 of the same plan, the frame the later steps build inside.
Step 3 (read the folder) needed no new requirement: SRS-008 already lists the
folder, and gained AC-008-14 for scale. SRS-049 is step 4, the file strip, filed
under *Folder navigation* because it is a second view of SRS-008's list.
SRS-050 is step 5, the arrow keys over the same list. SRS-051 is step 6, which
makes the strip's pictures only in view, keeps them, and moves `n / N` onto it.
SRS-052 is step 7, the tags panel; it is filed under *Tag browsing* because it
is the tag tree, moved and redrawn, and it rewrites some of SRS-010's criteria.
SRS-053 is step 8, which folds that panel to a rail or hides it, and SRS-054
is step 9, which moves the filter into it and keeps the filter across files.
SRS-055 is step 10, the slot that holds a file and its views; it is filed
under *Application behaviour* with SRS-047 and SRS-048, being about the
window's structure rather than any one panel.
SRS-056 is step 11, the second slot beside the first, with the layout
switcher and the slot headers; it is filed beside SRS-055.
SRS-057 is step 12, the slot letters on the strip's previews; it is filed
under *Folder navigation* with the strip it marks.
SRS-058 is step 13, the four-slot and one-large-two-small layouts, filed
beside SRS-056.
SRS-059 is step 14, the tool rail; it is filed under *Image viewing*, since
its tools change how the image is shown.
SRS-060 is step 15, the rail docked left or right and hidden from the
title bar; it is filed beside SRS-059.
SRS-061 is step 16, the explorer panel; it is filed under *Folder
navigation* with the strip it fills.
SRS-062 is step 18, the PACS servers and their connection test, the first
under a new *PACS* category; step 17 is a decision record,
`aidocs/design/PACS_ACCESS.md`, with no requirement of its own.
SRS-063 is step 19, searching the server's studies, filed beside SRS-062.
SRS-064 is step 20, the results grouped by scan type and opened into the
slots, filed beside SRS-063.
SRS-065 is step 21, a study's series listed by scan type and opened into
the slots, filed beside SRS-064.
SRS-066 is step 22, safety and errors: each file's source, images cut short,
and the PACS session's end, filed beside SRS-065.
SRS-067 is step 23, layout presets, filed beside the slot layouts
(SRS-055, SRS-056, SRS-058) under *Application behaviour*.
SRS-068 is step 24, images and PDFs beside the scans, filed under *Folder
navigation* with the strip and explorer that list them.
SRS-069 is the first item of the improvements backlog
([`../IMPROVEMENTS_TRIAGE.md`](../IMPROVEMENTS_TRIAGE.md), R1, feature idea
21): the SOP class in the header strip, filed beside SRS-040, which it
amends.
SRS-070 is R3, feature idea 10's tags and sector values, filed under
*Export* beside SRS-045, the idea's first half.
SRS-071 is R4, feature idea 17's VOI LUT and actual size, filed under
*Image viewing* beside SRS-028, which it amends with SRS-027 and SRS-059.
SRS-072 is R5, feature idea 1's settings store, filed under *Application
behaviour* beside SRS-036, whose old splitter key it drops.
SRS-073 is R6, feature idea 3's private dictionary baseline, filed under
*Tag browsing*; it amends SRS-010 and SRS-070.
SRS-074 is R7's shell half, the bottom panel of design D1, filed under
*Application behaviour* beside the shell (SRS-048) and slots it sits among;
R7's other half is SRS-046's panel, AC-046-10 to 14.
SRS-075 is R8, feature idea 1b's settings window (design D2), filed under
*Application behaviour* beside SRS-072, the store it shows; it amends
SRS-005, SRS-027, SRS-028, SRS-036 and SRS-042.
SRS-076 is held for R9, feature idea 20's raw element inspector (design D3),
which is on hold.
SRS-077 is R10, feature idea 17b's pixel probe and window presets (design
D4), filed under *Image viewing* beside SRS-071, the pipeline it reads; it
amends SRS-026, SRS-027, SRS-048, SRS-059, SRS-071 and SRS-075.
SRS-078 is R11, feature idea 9's tag differences (design D5), filed under
*Tag browsing* beside the tags panel whose rows it selects; it amends
SRS-070, SRS-074 and SRS-075.
SRS-079 is R12, feature idea 14's study and series grouping (design D6),
filed under *Folder navigation* beside the explorer whose second view it is;
it amends SRS-049, SRS-061 and SRS-067.
SRS-080 is R13, feature idea 11's undo, redo and Changes tab (design D7),
filed under *Tag editing* beside SRS-022, the modified state it now derives;
it amends SRS-009, SRS-022, SRS-032, SRS-043, SRS-048 and SRS-074.
SRS-081 is R14, feature idea 18's sector layouts (design D8), filed under
*Sector analysis* beside the wheels it generalises; it amends SRS-030,
SRS-031 and SRS-032.
SRS-082 is Erkka's 2026-10-23 decision that Sector Analysis is for Topcon
Maestro's JSON sector data only; it amends SRS-033 and withdraws SRS-081's
ETDRS grid.

SRS-038 carried a deviation until code review finding Q3 was fixed; its history
section records what it was.
