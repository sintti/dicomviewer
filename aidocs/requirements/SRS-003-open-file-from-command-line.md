# SRS-003 — Open a file supplied on the command line

| Field | Value |
|---|---|
| **ID** | SRS-003 |
| **Category** | File access |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/main.py` |
| **Status** | Implemented with known deviation |

## Requirement

The system shall load a DICOM file whose path is supplied as the first
command-line argument, after the main window has been created and shown.

## Rationale

Allows the viewer to be launched from a shell, a script, or an operating-system
file association that passes the file path as an argument.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-003-1 | Launching `python main.py <path>` with a readable DICOM file displays the main window with that file loaded. |
| AC-003-2 | Launching with no arguments displays the main window with the placeholder text "Open a DICOM file to view its tags". |
| AC-003-3 | The window is shown before the file is loaded. Whether anything is painted before the load completes is not determined by this requirement: the event loop is not entered until after the load returns. |
| AC-003-4 | Launching with a path that does not exist displays a "File Not Found" message and leaves the viewer in its empty state. |
| AC-003-5 | Arguments beyond the first are ignored. |

## Known deviation

The first argument is passed to `load_file` without any check that it is a path
at all. Any non-path argument reaching `sys.argv[1]` therefore produces the
AC-003-4 "File Not Found" dialog at startup rather than being ignored. AC-003-4
describes the correct response to a path that is absent; the deviation is that
the same response is given to arguments that were never intended as paths.
See code review finding Q7.

A frequently cited instance of this is the macOS `-psn_0_...` process-serial
argument. That specific scenario is unconfirmed here: modern macOS releases no
longer pass `-psn` to bundled applications, and `setup.py` sets
`argv_emulation` to False. The general defect stands regardless of it.

## Traceability

- Implemented by `main()`.
- Related: SRS-004 (file association on macOS), SRS-007 (read failure reporting).
