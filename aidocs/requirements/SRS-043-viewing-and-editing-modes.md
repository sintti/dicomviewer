# SRS-043 — Separate viewing from editing

| Field | Value |
|---|---|
| **ID** | SRS-043 |
| **Category** | Application behaviour |
| **Verification method** | Test |
| **Source** | `dicomviewer/editing.py`, `dicomviewer/app/window.py`, `dicomviewer/app/file_io.py`, `dicomviewer/app/main.py`, `dicomviewer/ui/tag_tree.py`, `dicomviewer/sectors/panel.py`, `dicomviewer/sectors/widgets.py`, `dicomviewer/diagnostics.py` |
| **Status** | Implemented |

## Requirement

The system shall resolve at start-up whether it may change a file, and change
that only at the user's explicit request, rebuilding everything the mode decides
in the same step; shall offer no command that changes a file when it may not;
shall refuse every mutation independently of the commands that reach it; and
shall state which mode is in force.

## Rationale

This is a file-level DICOM inspector. Editing began as a verification aid for
one work project, not as something the general user needs, and every day it is
switched on for a reader who only wants to *look* at a file is a day a
double-click can silently alter one. **The threat is accident, not adversary.**
Anyone who wants to edit a DICOM file can do it in three lines of pydicom, so
nothing here is obfuscated, hashed or compiled to resist tampering; the gate
exists to stop a slip, and a slip is stopped by a command that is not there.

**A setting, not a licence or a build split.** A build split would mean four
release artifacts instead of two, each needing its own test run and its own
place in a download page. A licence is item 6's question and not this one's. The
setting is a checkable *File → Enable Editing*, remembered between sessions,
because an application started from the Finder or the Start menu has no
practical way to be handed an environment variable; `DICOMVIEWER_EDITING`
stays, for scripted and command-line use, and outranks the remembered choice for
the launch it is set on. Neither costs the test suite anything: both states are
exercised in one process, which a build flag could not be.

**Off by default, because the default states what the product is.** The market
already divides this way — read-only inspectors on one side, editors like
DicomBrowser on the other — and a viewer that cannot alter what it is verifying
is the stronger half of that division for the job this tool actually does.

**Absent, not greyed out.** A disabled *Save* invites "why can I not save?" and
answers nothing. A session with no Save command, and a status bar that says
*Read-only*, answers it before it is asked.

**Read once, switched in one step.** Re-reading the variable would let the mode
change under a window built for the other one: menus that no longer match, or an
edit that cannot be saved. So the environment is read once, and the only way to
change the mode afterwards is the menu, which goes through the window: the Save
commands, the edit gestures, the cursor over the wheels and the status bar
change together with the mode the mutation paths consult, or not at all.
Switching off with unsaved edits asks first, because the alternatives are a
read-only window holding edits it cannot save, or edits dropped unasked.

**Two layers, deliberately.** The window decides what exists; each mutation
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
| AC-043-1 | At start-up, `DICOMVIEWER_EDITING` holding a recognised truthy value — `1`, `true`, `yes` or `on`, in any case and ignoring surrounding space — enables editing, and `0`, `false`, `no` or `off` disables it, whatever was remembered. Unset or empty, the choice remembered from *File → Enable Editing* decides, and with none remembered editing is off. None of these is reported as a mistake. |
| AC-043-2 | A value that is neither truthy nor falsy leaves editing off and is recorded, naming both the value supplied and the mode actually in force. |
| AC-043-3 | The environment is read once per session: a later change to it does not alter the mode. A resolved mode cannot be reassigned; in a running session the mode changes only through *File → Enable Editing* (AC-043-13). |
| AC-043-4 | The main window exposes the session's mode as a property that can be read and not set; switching goes through the window's own operation, which rebuilds what the mode decides. |
| AC-043-5 | With editing off, no **Save** or **Save As** command exists — absent rather than disabled — and no key sequence is bound to one. |
| AC-043-6 | With editing off, double-clicking an element row neither requests an edit nor opens the edit dialog. |
| AC-043-7 | With editing off, clicking a sector wheel emits no edit request, and the wheel does not display a cursor that promises one. |
| AC-043-8 | Each mutation path — the edit dispatch, the save routine, the sector write-back — resolves the mode itself rather than trusting the command that reached it; reached directly with editing off, each leaves the dataset and the file on disk unchanged and records the refusal as a problem per SRS-042. |
| AC-043-9 | The window states the active mode in its status bar in both states, follows it when it is switched, and the read-only statement names the menu command and the variable that change it. |
| AC-043-10 | With editing on, the commands exist, are enabled once a file is open, and behave as SRS-017 … SRS-022, SRS-032, SRS-034 and SRS-035 specify. |
| AC-043-11 | The mode governs mutation only: with editing off a file still opens, and the tag tree, header summary strip, search, image panel and sector wheels still present it. |
| AC-043-12 | The mode and what decided it — the variable, the remembered choice, the menu, or the default — appear in the start-up log, in the log when the menu switches it, and in the diagnostics report of SRS-042. |
| AC-043-13 | *File → Enable Editing* is a checkable command showing the mode in force, and switches it at once. Switched on, the commands and gestures of AC-043-10 appear, enabled if a file is open; switched off, the window is as AC-043-5 … AC-043-7 describe, and the mutation paths refuse as AC-043-8 does. The choice is remembered and decides the next session as AC-043-1 says. |
| AC-043-14 | Switching editing off with unsaved edits asks first. *Save* writes them and then switches; *Discard* reads the file again, so the read-only window shows what the file holds, or leaves no file open if it can no longer be read, and then switches; *Cancel* leaves editing on and the edits in place. |
| AC-043-15 | The editing variable is read once per session; a window built later in the session resolves from the same reading, so changing the variable mid-session does not change the mode. (Audit P3 item 25; TC-GATE-25.) |

## Traceability

- Verified by `tests/test_editing_gate.py`, `TC-GATE-01` … `TC-GATE-23`, each
  citing the acceptance criterion it covers. As with SRS-039 … SRS-042 these
  IDs are not in [`../TEST_CASES.md`](../TEST_CASES.md), which is closed at
  Round 3 against commit `e10dfd5`; the cases live with the tests.
- AC-043-10 is carried by the existing suites rather than restated here. The
  `_editing_session` fixture in `tests/conftest.py` puts every other test file
  in an editing session, which is what makes them tests of the editing half;
  `tests/test_editing_gate.py` is the only file that sets the variable itself.
- Resolved by `dicomviewer.editing.resolve_editing`, cached by `editing_mode`,
  read by `editing_enabled`, replaced by `set_editing_mode` — which only the
  window calls. `EditingMode` is frozen, and carries `source` — what decided the
  mode: `environment`, `settings`, `menu` or `default` — alongside the answer.
- Built from by `DicomViewerApp.__init__`, which resolves the mode from the
  variable and the remembered choice (the `editing_enabled` setting) before any
  widget exists, and exposes it as `DicomViewerApp.editing_enabled`. Switched by
  `DicomViewerApp.set_editing_enabled`, behind *File → Enable Editing*. The Save
  commands exist only while editing is enabled (`_add_save_actions`,
  `_remove_save_actions`); the tag tree and the sector panel are told the mode
  through `set_editable`, and their edit signals are connected in both modes,
  since a widget that is not editable does not emit.
- Refused independently by `FileIoMixin._write_dataset`,
  `FileIoMixin._on_edit_requested` and `SectorPanel._edit_sector`.
- Reported by `DicomViewerApp.mode_label` in the status bar, by
  `dicomviewer.app.main.main` in the start-up log and
  `DicomViewerApp.set_editing_enabled` when it switches, and by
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

**The menu and the variable in release builds are item 6's decision, not this
one's.** Leaving them in makes a paid feature free to anyone who opens the File
menu. That matters only once editing is the paid half; until then they are the
whole mechanism, and item 6 records the build-time constant that would fence it.

**The variable, in the same place as the others.** `DICOMVIEWER_EDITING` joins
`DICOMVIEWER_LOG_LEVEL`, `DICOMVIEWER_LOG_PATHS` and `DICOMVIEWER_LOG_DIR`, and
accepts the same spellings for on and off, so a user who has set one has not
learnt a second convention. The remembered menu choice is kept with the window's
geometry in its `QSettings`, and moves to feature idea 1's settings store with
the rest once it exists — with the caveat that it must stay resolvable before
the first window is built.

**What is not gated.** Reading, searching, rendering, the diagnostics report and
the recent-problems record are untouched: they do not change a file. The sector
wheels still show their values in a read-only session, and the tag tree still
shows every element it showed before — the panel's first job is displaying the
numbers, and only its second is correcting them.

This requirement is feature idea 2 from
[`../FEATURE_IDEAS.md`](../FEATURE_IDEAS.md), the last item of its *Now* tier.
