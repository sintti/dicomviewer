# SRS-061 — Browse folders in an explorer panel

| Field | Value |
|---|---|
| **ID** | SRS-061 |
| **Category** | Folder navigation |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/explorer.py`, `dicomviewer/app/window.py`, `dicomviewer/app/folder_nav.py`, `dicomviewer/ui/theme.py`, `dicomviewer/ui/icons.py` |
| **Status** | Implemented |

## Requirement

The system shall offer a folder tree beside the activity rail, opened from the
rail and from the title bar, that shows only the folders the user has given
the viewer, unfolds the open file's folder with the file highlighted, and
opens a file chosen in it.

## Rationale

Step 16 of the UI redesign plan ("Explorer panel"): a user with many studies
on disk moves to another folder without leaving the viewer.

**The panel.** The design's Explorer: `size-side-panel` (248 px) wide,
`chrome-bg` with a 1 px `border` on its right, between the activity rail and
the file strip. A 35 px heading says EXPLORER in `fg-muted` 11 px capitals,
with *Open folder* and *Refresh folder* buttons. Rows are 24 px: a folder
has a chevron, down when unfolded, and a file a file icon; the top folder's
name is in bold capitals. The highlighted file has the `selection`
background and `fg-strong` text. The panel is closed at first.

**Opening it.** The activity rail's first button, the design's `files` icon
22 px in `rail-fg`, or `rail-fg-on` with a 2 px `accent` bar on its left
edge while the panel is open; pressing it again closes the panel. The title
bar's panel toggles gain one for the explorer, first of the three; *View →
Explorer* (Ctrl+Shift+E) does the same. Open or closed is remembered.

**What it shows.** The folder chosen with *Open folder*, remembered between
sessions, and the folder of the active slot's file when that lies outside
it; never a folder above either, nor one the user has not opened. Without
either there is nothing to show. Dot-files and files the strip would not
offer (SRS-008) are left out. Folders are read when first unfolded, and
*Refresh folder* reads them again, keeping what was unfolded.

**Following the file.** The open file's folder is unfolded and the file
highlighted, for the active slot: opening a file and making another slot
active both move it. Closed, the panel is not kept up to date; it catches up
when opened.

**Choosing a file.** A click on a file, or Return on it, opens it in the
active slot as any other way of opening does; one in another folder fills
the file strip with that folder (SRS-049). A click on a folder unfolds or
folds it.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-061-1 | The panel opens and closes from the activity rail and from the title bar, is 248 px wide beside the rail, and is closed at first; open or closed is remembered. |
| AC-061-2 | The active slot's file's folder is unfolded and the file highlighted, following the file and the active slot. |
| AC-061-3 | Only the chosen folder and the open file's folder are shown, nothing above them; the chosen folder is remembered. |
| AC-061-4 | Choosing a file opens it; one in another folder refreshes the file strip. A folder unfolds and folds on a click. |
| AC-061-5 | Refresh reads the folders again and keeps unfolded what was. |
| AC-061-6 | The rail button and the highlighted row are drawn in the theme's tokens. |

## Traceability

- Verified by `tests/test_explorer.py`, `TC-EXPL-01` … `TC-EXPL-06`.
- Implemented by `ExplorerPanel` in `ui/explorer.py`; `set_explorer_shown`,
  `choose_explorer_folder`, `_show_in_explorer`, `_paint_activity_icons` and
  `_restore_explorer` in `app/window.py`, called from `_update_nav_state` in
  `app/folder_nav.py`; the `rail-fg` and `rail-fg-on` tokens and explorer
  rules in `ui/theme.py`; and the `files`, `folder`, `file`, `refresh`,
  chevron and `panel-explorer` icons in `ui/icons.py`.

Amended by SRS-079 (R12, design D6): the heading gains Folders and Studies
toggles before Refresh, and Refresh reads the headers again while Studies is
shown.
