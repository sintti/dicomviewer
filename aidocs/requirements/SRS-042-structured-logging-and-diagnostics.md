# SRS-042 — Record what happened, and make it sendable

| Field | Value |
|---|---|
| **ID** | SRS-042 |
| **Category** | Application behaviour |
| **Verification method** | Test |
| **Source** | `dicomviewer/diagnostics.py`, `dicomviewer/ui/problems_dialog.py`, `dicomviewer/app/main.py`, `dicomviewer/app/window.py`, `dicomviewer/app/file_io.py`, `dicomviewer/app/folder_nav.py`, `dicomviewer/ui/image_panel.py`, `dicomviewer/ui/tag_tree.py`, `dicomviewer/sectors/panel.py` |
| **Status** | Implemented |

## Requirement

The system shall record what it did and what went wrong to a rotating per-user
log file at a settable verbosity, shall keep the warnings and errors of the
current session in a view the user can read, and shall produce on request a
single report combining the build environment, the open file's technical
identity and those problems — containing no element value and, by default, no
filesystem path.

## Rationale

Every failure this application has is a failure about a *file*. "It would not
open", "the image is wrong", "the save was refused" — and the file is on the
user's machine, frequently cannot be sent, and is sometimes not reproducible
anywhere else. What can be sent is a description of it. Today the application
produces none: each failure says something in place and then disappears the
moment the next file is opened, which leaves the user with nothing but the
sentence they remember and the reader with nothing at all.

The codebase had no logging framework, which is why this is worth doing
properly now rather than retrofitting later around call sites that each invented
their own. It is also the substrate feature idea 16 (validation) reports
through: a validator with nowhere to write its findings is a dialog, not a
feature.

**A log from a clinical tool must be safe to email.** That is the constraint
which shapes the rest. Tag numbers, VRs, SOP classes and transfer syntaxes
describe a file well enough to diagnose it and identify nobody; element values
do not, and never appear. Filesystem paths are element values by another route
— a clinical export is routinely named for the patient, the accession or both —
so a path is replaced by a stable digest before it reaches any handler. The
digest, not a placeholder, because two lines about one file have to be
recognisable as such: "opened, then failed to save" is the shape of most
reports.

The substitution is applied to the formatted record rather than at the call
sites, which is what makes it cover the text this application did not write.
Third-party exception messages are where a path arrives without anyone here
having chosen to log it, and they are also worth keeping: an error message with
the error taken out is not a report. The residual exposure is stated in the
notes rather than papered over.

**Logging must never be what breaks the viewer.** A log directory that cannot
be created costs the session its log file and nothing else.

**Deliberately excluded:** remote submission of any kind. Feature idea 13 is
where "does it phone home" gets answered, and the answer this requirement
preserves is no — the report goes to the clipboard, and the user decides who
sees it.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-042-1 | Verbosity is read from `DICOMVIEWER_LOG_LEVEL`, accepting the standard level names in any case and a numeric level. Unset and empty mean the default level and are not reported as mistakes. |
| AC-042-2 | An unrecognised verbosity leaves the default level in force and is recorded, naming both the value supplied and the level actually in force. |
| AC-042-3 | The log file is created in the per-user log location of the platform — macOS `~/Library/Logs`, Windows `%LOCALAPPDATA%`, otherwise the XDG state directory — and `DICOMVIEWER_LOG_DIR` overrides it. |
| AC-042-4 | The log rotates with a bounded file size and a bounded number of files, and each entry carries a timestamp, a level, the module that wrote it and the message. |
| AC-042-5 | Configuring logging twice does not duplicate handlers or entries; an explicit rebuild replaces the handlers rather than adding to them. |
| AC-042-6 | A log location that cannot be written costs the session its log file only: nothing raises, the in-memory record still fills, and the failure is itself recorded. |
| AC-042-7 | Every POSIX or Windows filesystem path in a record is replaced by a digest of that path. The same path always yields the same digest and different paths different ones. A path is replaced whole, including directory and file names containing spaces or commas. Text that merely contains a separator — `MONOCHROME1/2`, `and/or` — is left alone. |
| AC-042-8 | The substitution applies to text this application did not compose: exception messages and tracebacks carry digests, not paths. |
| AC-042-9 | `DICOMVIEWER_LOG_PATHS` disables the substitution when set to a recognised truthy value; unset and anything unrecognised leave it in force. |
| AC-042-10 | The session's warnings and errors, and nothing below warning, are kept in memory oldest first, each with its time, level, source module and message, bounded to a fixed number of entries. |
| AC-042-11 | Clearing the in-memory record empties it without touching the log file. |
| AC-042-12 | A per-file context names the SOP class and transfer syntax with their registered names, the device manufacturer and model, the image geometry and photometric interpretation, the element count, the file's size and the file's digest. |
| AC-042-13 | The per-file context is built from a fixed list of technical attributes, so no element outside that list — patient, institution, device serial or date — can reach it. |
| AC-042-14 | Building the context from a dataset that raises on an attribute, that has no file meta, or that is absent, yields a context rather than an exception. |
| AC-042-15 | A diagnostics report contains the build environment record of SRS-039 unchanged, the log level and log file location, the open file's context when a file is open, and the recorded problems; a session with no problems says so rather than omitting the section. |
| AC-042-16 | An exception that reaches the interpreter's exception hook is recorded as critical, with its traceback, before the previously installed hook runs; an interrupt is not recorded; installing the hook twice installs it once. |
| AC-042-17 | Every logger the application uses is within one named tree, so one level and one set of handlers govern all of them, and records do not propagate to the root logger. |
| AC-042-18 | A **Recent Problems** command in the Help menu opens a dialog listing the recorded problems oldest first with their time, level and message, naming the source module and full text on hover, stating the log file's location, and stating explicitly when nothing has been recorded. |
| AC-042-19 | The dialog offers a command placing the whole diagnostics report — environment, open file, problems — on the system clipboard. |
| AC-042-20 | Opening a file is recorded with that file's per-file context, which is retained for the diagnostics report. |
| AC-042-21 | No element value reaches the log: an open, an edit and a failed open of a dataset carrying known text record none of that text, and an edit is recorded as its tag and VR. An exception's text is recorded with the values it quotes, and the value of any element it renders, replaced by `<value>`. |
| AC-042-22 | A failure the application reports in place — an unreadable file, an undecodable element, an unexpandable sequence, a frame or document that will not render, a folder that will not list, a sector write-back or a save that fails — is also recorded as a problem. |
| AC-042-23 | Recent Problems shows the first line of each message in its table, so a traceback takes one row; the whole message is in the row's tooltip. A non-ASCII digit in `DICOMVIEWER_LOG_LEVEL` (for example `²`) is reported as unrecognised instead of stopping start-up. (Audit P3 item 24; TC-ROB-01, TC-ROB-08.) |
| AC-042-24 | Path tokens are keyed with a random secret this installation keeps in its settings, never in the log directory, so a token cannot be checked against a guessed path without it; tokens stay stable across sessions on one installation. The log directory is created owner-only (0700) and every log file, rotated ones included, is owner-only (0600). (Audit P3 item 25; TC-LOG-35 .. 37.) |

## Traceability

- Verified by `tests/test_logging.py`, `TC-LOG-01` … `TC-LOG-30`, each citing
  the acceptance criterion it covers. As with SRS-039, SRS-040 and SRS-041
  these IDs are not in [`../TEST_CASES.md`](../TEST_CASES.md), which is closed
  at Round 3 against commit `e10dfd5`; the cases live with the tests.
- Configured by `dicomviewer.diagnostics.configure_logging`, called once from
  `dicomviewer.app.main.main` before the window is built, so a failure while
  building it is already in the log.
- Redacted by `RedactingFormatter`, which every handler carries, so the rule
  holds for the file, the console and the in-memory record alike.
- Recorded by `RecentProblems`, a bounded `logging.Handler`; read through
  `recent_problems` and emptied through `clear_problems`.
- Described by `describe_dataset`, whose `_TECHNICAL_FIELDS` allowlist is the
  single place the question "could this field identify the patient?" is
  answered.
- Reported by `diagnostics_report`, which begins with
  `dicomviewer.version.diagnostics_text` unchanged, so what SRS-039's About
  dialog copies stays a subset of this rather than a second answer to the same
  question.
- Presented by `dicomviewer.ui.problems_dialog.ProblemsDialog`, opened from
  `DicomViewerApp.show_problems_dialog` with the context
  `DicomViewerApp._dataset_context` holds for the open file.
- Amended by [SRS-075](SRS-075-settings-dialog.md): log detail and paths in
  the log are also settings, applied at once and at start;
  `DICOMVIEWER_LOG_LEVEL` and `DICOMVIEWER_LOG_PATHS`, when set, decide over
  them for the session.

## Notes

**Verbosity lives in an environment variable for now.** Feature idea 1 (a typed
settings store) is where it belongs, and this requirement is written so that
moving it there changes one function. The mechanism matches the one feature
idea 2 specifies for the editing gate, including its treatment of an
unrecognised value: fall back, and say so.

**The digest is a correlation handle, keyed per installation.** It was first
unsalted, so the user could confirm which file a line refers to by hashing the
path themselves. But that let anyone holding a log and a list of likely patient
names confirm which of them had been opened (code audit P3 item 25). Tokens
are now an HMAC under a random key kept in the application's settings: stable
across sessions on one installation, which is what correlating the lines of a
report needs, and not checkable against a guess without that key. The key is
deliberately not in the log directory, so sending the log folder does not send
it. What is given up is the user's own hash-the-path check.

**One path is shown in full: the log file's own.** It appears in the report and
in the dialog because the user reading it is being asked to find and attach that
file. It is the application's path, not the patient's.

**A decoder's words are kept; the values it quotes are not.** An exception
message may quote the value it rejected — `Invalid value for VR DS: '1,5'` — and
a save that fails renders the whole element, value included, which for a name
element is the patient's name. The message is the diagnosis and is recorded;
the quoted literals in it, and the value of any element it renders, become
`<value>` (`scrub_values`), so the line reads `Invalid value for VR DS:
<value>`. A quoted path is left for the path substitution instead, so it keeps
its digest. The residual exposure is a value a decoder writes without quotes —
in practice a number. The application's own entries name tags, VRs and SOP
classes only, and log paths through `path_for_log` rather than leaving them to
the substitution's pattern.

**What this does not add.** No remote submission (feature idea 13), no crash
reporter beyond the exception hook, and no per-module verbosity. The last would
be the first thing to add if a log at `debug` ever proves too noisy to read.

This requirement is feature idea 12 from
[`../FEATURE_IDEAS.md`](../FEATURE_IDEAS.md). The environment half of its "copy
diagnostics" bullet was already built as SRS-039; what 12 added is the per-file
context and the recent-problems record around it, which is why the report here
is a superset of About's block rather than a replacement for it.
