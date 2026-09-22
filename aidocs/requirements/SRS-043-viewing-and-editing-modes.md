# SRS-043 — Separate viewing from editing

| Field | Value |
|---|---|
| **ID** | SRS-043 |
| **Category** | Application behaviour |
| **Verification method** | Test |
| **Source** | `dicomviewer/editing.py`, `dicomviewer/app/window.py`, `dicomviewer/app/file_io.py`, `dicomviewer/app/main.py`, `dicomviewer/ui/tag_tree.py`, `dicomviewer/sectors/panel.py`, `dicomviewer/sectors/widgets.py`, `dicomviewer/diagnostics.py` |
| **Status** | Implemented |

## Requirement

The system shall resolve once per session, from a single setting, whether it may
change a file; shall build no command that changes one when it may not; shall
refuse every mutation independently of the commands that reach it; and shall
state which mode is in force.

## Rationale

This is a file-level DICOM inspector. Editing began as a verification aid for
one work project, not as something the general user needs, and every day it is
switched on for a reader who only wants to *look* at a file is a day a
double-click can silently alter one. **The threat is accident, not adversary.**
Anyone who wants to edit a DICOM file can do it in three lines of pydicom, so
nothing here is obfuscated, hashed or compiled to resist tampering; the gate
exists to stop a slip, and a slip is stopped by a command that is not there.

**An environment variable, not a licence or a build split.** A build split would
mean four release artifacts instead of two, each needing its own test run and
its own place in a download page. A licence is item 6's question and not this
one's. The variable also costs the test suite nothing: both states are exercised
in one process, which a build flag could not be.

**Off by default, because the default states what the product is.** The market
already divides this way — read-only inspectors on one side, editors like
DicomBrowser on the other — and a viewer that cannot alter what it is verifying
is the stronger half of that division for the job this tool actually does.

**Absent, not greyed out.** A disabled *Save* invites "why can I not save?" and
answers nothing. A session with no Save command, and a status bar that says
*Read-only*, answers it before it is asked.

**Read once.** Re-reading the variable would let the mode change under a window
built for the other one: menus that no longer match, or an edit that cannot be
saved. The first read decides the session.

**Two layers, deliberately.** Construction decides what exists; each mutation
path re-asks the mode for itself. The second layer is not redundancy for its own
sake — a signal connection or a menu entry is a weak thing to have standing
between a user and a modified clinical file, and the save routine in particular
is the one place in the application that writes DICOM bytes.

**Deliberately excluded:** obfuscating the variable, hashing it, compiling the
check to resist tampering, and any per-file or per-element read-only state. The
mode is a property of the session, not of a file.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-043-1 | Editing is enabled by `DICOMVIEWER_EDITING` holding a recognised truthy value — `1`, `true`, `yes` or `on`, in any case and ignoring surrounding space. Unset, empty, `0`, `false`, `no` and `off` mean off, and none of them is reported as a mistake. |
| AC-043-2 | A value that is neither truthy nor falsy leaves editing off and is recorded, naming both the value supplied and the mode actually in force. |
| AC-043-3 | The mode is resolved once per session and retained: a later change to the environment does not alter it, and the resolved mode cannot be reassigned. |
| AC-043-4 | The main window exposes the session's mode as a property that can be read and not set. |
| AC-043-5 | With editing off, no **Save** or **Save As** command exists — absent rather than disabled — and no key sequence is bound to one. |
| AC-043-6 | With editing off, double-clicking an element row neither requests an edit nor opens the edit dialog. |
| AC-043-7 | With editing off, clicking a sector wheel emits no edit request, and the wheel does not display a cursor that promises one. |
| AC-043-8 | Each mutation path — the edit dispatch, the save routine, the sector write-back — resolves the mode itself rather than trusting the command that reached it; reached directly with editing off, each leaves the dataset and the file on disk unchanged and records the refusal as a problem per SRS-042. |
| AC-043-9 | The window states the active mode in its status bar in both states, and the read-only statement names the variable that changes it. |
| AC-043-10 | With editing on, the commands exist, are enabled once a file is open, and behave as SRS-017 … SRS-022, SRS-032, SRS-034 and SRS-035 specify. |
| AC-043-11 | The mode governs mutation only: with editing off a file still opens, and the tag tree, header summary strip, search, image panel and sector wheels still present it. |
| AC-043-12 | The mode and what decided it appear in the start-up log and in the diagnostics report of SRS-042. |

## Traceability

- Verified by `tests/test_editing_gate.py`, `TC-GATE-01` … `TC-GATE-18`, each
  citing the acceptance criterion it covers. As with SRS-039 … SRS-042 these
  IDs are not in [`../TEST_CASES.md`](../TEST_CASES.md), which is closed at
  Round 3 against commit `e10dfd5`; the cases live with the tests.
- AC-043-10 is carried by the existing suites rather than restated here. The
  `_editing_session` fixture in `tests/conftest.py` puts every other test file
  in an editing session, which is what makes them tests of the editing half;
  `tests/test_editing_gate.py` is the only file that sets the variable itself.
- Resolved by `dicomviewer.editing.resolve_editing`, cached by `editing_mode`,
  read by `editing_enabled`. `EditingMode` is frozen, and carries `source` —
  what decided the mode — alongside the answer.
- Built from by `DicomViewerApp.__init__`, which resolves the mode before any
  widget exists and exposes it as `DicomViewerApp.editing_enabled`; the Save
  commands, the tag tree's `edit_requested` connection and the sector panel's
  `sector_clicked` connections are all made only in an editing session.
- Refused independently by `FileIoMixin._write_dataset`,
  `FileIoMixin._on_edit_requested` and `SectorPanel._edit_sector`.
- Reported by `DicomViewerApp.mode_label` in the status bar, by
  `dicomviewer.app.main.main` in the start-up log, and by
  `dicomviewer.diagnostics.diagnostics_report` in the sendable report.
- Gates SRS-017, SRS-018, SRS-019, SRS-020, SRS-021, SRS-022, SRS-032, SRS-034
  and SRS-035, each of which now describes an editing session. Their acceptance
  criteria are unchanged; what changed is that a session may not be one.

## Notes

**Why the mode object rather than a boolean.** Feature idea 6 (monetisation) is
specified to reuse this seam rather than add a second gate: a licence check
resolves first, the environment variable second, off last. `EditingMode.source`
is where that resolver records which of them granted editing, which is the line
that answers the support question when it arrives. Adding it costs nothing now
and is the difference between extending one function and re-plumbing every call
site later.

**The variable in release builds is item 6's decision, not this one's.**
Leaving it in makes a paid feature free to anyone who reads this file. That
matters only once editing is the paid half; until then the variable is the whole
mechanism, and item 6 records the build-time constant that would fence it.

**One setting, in the same place as the others.** `DICOMVIEWER_EDITING` joins
`DICOMVIEWER_LOG_LEVEL`, `DICOMVIEWER_LOG_PATHS` and `DICOMVIEWER_LOG_DIR`, and
accepts the same spellings for on and off, so a user who has set one has not
learnt a second convention. All four belong in feature idea 1's settings store
once it exists — with the caveat that this one must stay resolvable before the
first window is built.

**What is not gated.** Reading, searching, rendering, the diagnostics report and
the recent-problems record are untouched: they do not change a file. The sector
wheels still show their values in a read-only session, and the tag tree still
shows every element it showed before — the panel's first job is displaying the
numbers, and only its second is correcting them.

This requirement is feature idea 2 from
[`../FEATURE_IDEAS.md`](../FEATURE_IDEAS.md), the last item of its *Now* tier.
