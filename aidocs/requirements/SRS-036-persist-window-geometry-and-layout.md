# SRS-036 — Persist window geometry and layout

| Field | Value |
|---|---|
| **ID** | SRS-036 |
| **Category** | Application behaviour |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/window.py`, `dicomviewer/app/session.py` |
| **Status** | Implemented with known deviation |

## Requirement

The system shall restore the main window's size and position, and the split
between the tag tree and the right-hand panel, from the previous session, and
shall apply defined defaults on first run.

## Rationale

The useful split between tag tree and image depends on the user's screen and the
work they do. Re-establishing it on every launch is avoidable friction.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-036-1 | Window geometry and splitter position are saved when the window closes. |
| AC-036-2 | On launch, a previously saved geometry is restored. |
| AC-036-3 | On launch, a previously saved splitter position is restored. |
| AC-036-4 | With no saved geometry, the window opens at 1400 by 800 pixels. |
| AC-036-5 | With no saved splitter position, the tag tree receives 40 percent and the right-hand panel 60 percent of the window width. |
| AC-036-6 | The window cannot be resized smaller than 1100 by 650 pixels. |
| AC-036-7 | Settings persist across application restarts under the organisation and application name "DicomViewer". |
| AC-036-8 | The splitter can be dragged at run time and the new position is the one saved on close. |

## Known deviation

Persistence is performed only in the window's close handler. The **File -> Quit**
command of SRS-037 terminates the event loop directly rather than closing the
window, so quitting by that command discards the session's geometry and
splitter position, contrary to AC-036-1.

This deviation is derived from the source, not observed: whether Qt closes
top-level windows during application shutdown, and therefore whether the close
handler runs, is runtime behaviour that has varied across Qt 6 releases, and
`requirements.txt` pins only `PySide6-Essentials>=6.5` (PyQt6 until the move to PySide6). Verify it against the Qt version
actually shipped before acting on it. No code review finding covers this; the
review's D1 concerns unsaved edits on quit, not settings persistence.

## Traceability

- Implemented by `DicomViewerApp._restore_geometry` and `DicomViewerApp.closeEvent`, via `QSettings` keys `geometry` and `splitter_state`.
- Note: `closeEvent` performs no unsaved-change check, which is the shutdown path called out in the known deviation of SRS-009.
- Amended by [SRS-072](SRS-072-typed-settings-store.md): the keys are read and written through the settings store, and its migration drops `splitter_state`, which the tags-right layout replaced with `splitter_state_tags_right`.
- Amended by [SRS-075](SRS-075-settings-dialog.md): the geometry, the splitter state and the slot layout are restored only while the setting Restore window and slot layout on start is on; off, the window opens at its default size with one slot.
