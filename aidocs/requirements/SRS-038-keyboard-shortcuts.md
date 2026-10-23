# SRS-038 — Provide keyboard shortcuts for primary commands

| Field | Value |
|---|---|
| **ID** | SRS-038 |
| **Category** | Application behaviour |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/window.py`, `dicomviewer/platform.py` |
| **Status** | Implemented |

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
| AC-038-9 | Find is bound to the platform standard find sequence and moves focus to the filter field; find-next and find-previous are bound to the platform standard sequences for those and step the match set. See [SRS-041](SRS-041-search-across-the-dataset.md). |
| AC-038-10 | A shortcut hint shown in a tooltip is rendered in the running platform's own key notation. |

## Traceability

- Implemented in `DicomViewerApp._setup_menus` and `DicomViewerApp._setup_toolbar`, using `QKeySequence.StandardKey` for the file, find and search-stepping commands and literal sequences for the view and folder-navigation commands.
- Tooltip hints are rendered by `dicomviewer.platform.key_hint`, which asks Qt
  for `NativeText` rather than stating key names itself.
- Amended by [SRS-076](SRS-076-raw-element-inspector.md): View › Inspect Bytes is Ctrl+I (Cmd+I on macOS).

## History

This requirement carried a known deviation: the tooltips for the
folder-navigation and open controls were written with macOS key glyphs and
shown unchanged on Windows, where those keys do not exist. The bindings
themselves were always correct; only the displayed hint was wrong. Fixed with
code review finding Q3, and now stated positively as AC-038-10.
