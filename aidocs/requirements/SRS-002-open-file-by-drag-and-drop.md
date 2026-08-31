# SRS-002 — Open a file by drag and drop

| Field | Value |
|---|---|
| **ID** | SRS-002 |
| **Category** | File access |
| **Verification method** | Test |
| **Source** | `main.py:1786-1795`, `main.py:1381` |
| **Status** | Implemented |

## Requirement

The system shall accept a file dragged from the operating system's file manager
onto the main window and shall load the first dropped file.

## Rationale

Dragging a file onto the window is a faster path than the dialog for users
working from an already-open folder of exported studies.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-002-1 | Dragging one or more local files over the main window causes the window to indicate that the drop will be accepted. |
| AC-002-2 | Dragging content that carries no URLs, or whose first URL is not a local file, is not accepted as a drop. |
| AC-002-3 | Dropping a local DICOM file loads that file. |
| AC-002-4 | When several files are dropped together, only the first is loaded; the remainder are ignored without error. |

## Traceability

- Implemented by `DicomViewerApp.dragEnterEvent`, `DicomViewerApp.dropEvent`.
- Drop acceptance is enabled by `setAcceptDrops(True)` in `DicomViewerApp.__init__`.
