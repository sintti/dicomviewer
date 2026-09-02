# SRS-037 — Provide macOS window lifecycle behaviour

| Field | Value |
|---|---|
| **ID** | SRS-037 |
| **Category** | Application behaviour |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/application.py`, `dicomviewer/app/main.py`, `dicomviewer/app/window.py` |
| **Status** | Implemented |

## Requirement

The system shall, on macOS, continue running when its last window is closed and
shall restore and raise the window when the application is reactivated. On other
platforms it shall terminate when the last window closes.

## Rationale

Closing a window and quitting an application are distinct actions on macOS and
the same action on Windows. Matching each platform's convention is what makes
the application feel native on both.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-037-1 | On macOS, closing the main window leaves the application running and present in the Dock. |
| AC-037-2 | On macOS, activating the application while its window is hidden makes the window visible again. |
| AC-037-3 | On macOS, activating the application raises the window and gives it keyboard focus. |
| AC-037-4 | On platforms other than macOS, closing the last window terminates the application. |
| AC-037-5 | **File -> Quit** terminates the application on every platform, by ending the event loop rather than by closing the window. See the known deviation in SRS-036 and the shortcut caveat in SRS-038, AC-038-5. |
| AC-037-6 | **File -> Close Window**, bound to the platform close shortcut, closes the window without necessarily terminating the application on macOS. |
| AC-037-7 | Reactivation handling does not consume the activation event; normal application activation still proceeds. |
| AC-037-8 | Only the continue-running behaviour of AC-037-1 is conditional on the platform. The show, raise and activate handling is unconditional, and is merely unobservable on platforms where the window is never left hidden. |

## Traceability

- Implemented by `DicomApplication.event`, and by the `setQuitOnLastWindowClosed(False)` call guarded on `sys.platform == "darwin"` in `main()`.
- Related: SRS-004 (file-open events arrive through the same handler).
