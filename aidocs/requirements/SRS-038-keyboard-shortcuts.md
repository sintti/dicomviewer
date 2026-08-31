# SRS-038 — Provide keyboard shortcuts for primary commands

| Field | Value |
|---|---|
| **ID** | SRS-038 |
| **Category** | Application behaviour |
| **Verification method** | Test |
| **Source** | `main.py:1433-1488`, `main.py:1503-1522` |
| **Status** | Implemented with known deviation |

## Requirement

The system shall bind its primary commands to keyboard shortcuts, using the
platform's standard key sequences where one is defined.

## Rationale

Reviewing a folder of studies is a repetitive keyboard-driven task. Using the
platform's standard sequences means users do not have to learn application
specific bindings for the common operations.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-038-1 | Open is bound to the platform standard open sequence, Ctrl+O on Windows and Command+O on macOS. |
| AC-038-2 | Save is bound to the platform standard save sequence. |
| AC-038-3 | Save As is bound to the platform standard save-as sequence. |
| AC-038-4 | Close Window is bound to the platform standard close sequence. |
| AC-038-5 | Quit is bound to the platform standard quit sequence. Qt defines no standard quit sequence on Windows, so on the Windows build the menu item carries no accelerator and is invocable from the menu only. |
| AC-038-6 | Expand All is bound to the portable sequence Ctrl+Right and Collapse All to Ctrl+Left. Qt maps the Ctrl modifier to the Command key on macOS, so the physical key differs by platform while the binding does not. |
| AC-038-7 | Previous file in folder is bound to the portable sequence Alt+Left and next file to Alt+Right, the Alt modifier mapping to the Option key on macOS. |
| AC-038-8 | Shortcuts bound to disabled commands have no effect. |

## Known deviation

The tooltips for the folder-navigation and open controls are written with macOS
key glyphs, `Command+O` and `Option+Left` rendered as symbols, and are shown
unchanged on Windows where those keys do not exist. The bindings themselves are
correct on both platforms; only the displayed hint is wrong. See code review
finding Q3.

## Traceability

- Implemented in `DicomViewerApp._setup_menus` and `DicomViewerApp._setup_toolbar`, using `QKeySequence.StandardKey` for the file commands and literal sequences for the view and navigation commands.
