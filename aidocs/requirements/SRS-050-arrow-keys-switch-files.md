# SRS-050 — Switch files with the Left and Right arrow keys

| Field | Value |
|---|---|
| **ID** | SRS-050 |
| **Category** | Folder navigation |
| **Verification method** | Test |
| **Source** | `dicomviewer/app/folder_nav.py`, `dicomviewer/app/file_io.py`, `dicomviewer/ui/file_strip.py`, `dicomviewer/ui/image_panel.py` |
| **Status** | Implemented |

## Requirement

The system shall open the previous or next file of the folder (SRS-008) when the
Left or Right arrow key is pressed without a modifier, unless the focused widget
uses that key itself; and shall stop at the first and last file.

## Rationale

Step 5 of the UI redesign plan ("Arrow-key navigation"). Flipping through a
folder is the commonest thing done in this application, and Alt+Left and
Alt+Right (SRS-008) take two hands. The plain arrows are the keys the file
strip draws as a row.

**Only where the arrows are free.** A text field moves its cursor with them, a
slider moves its value, and the tag tree expands and collapses rows. Each of
these keeps the arrows while it has focus, so typing a filter or walking the
tree never switches the file under the reader. Everywhere else — the file
strip, the image, the window itself — the arrows switch files.

**Focus follows the file.** After a file is opened, by any route, keyboard focus
goes to its preview in the strip, so the next arrow press works at once. It is
left where it is while the user is typing, so a filter being written keeps its
cursor. The scroll areas around the image and the strip no longer take focus:
the image is always fitted to its viewport (SRS-028), so there was nothing for
them to scroll, and a focused scroll area spends the arrows on scrolling.

**No wrap.** At the first or last file the key does nothing, as ◀ ▶ do: a wrap
from the last scan of a series to the first reads as the series starting again.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-050-1 | With focus outside a text field, slider or the tag tree, Right opens the next file of SRS-008's list and Left the previous one. |
| AC-050-2 | The strip's ring and keyboard focus move to the newly opened file's preview, and the preview is scrolled into view (AC-049-9), so pressing the key again steps again. |
| AC-050-3 | At the first file Left, and at the last file Right, does nothing. |
| AC-050-4 | While a text field (the filter field, an edit dialog's field, a spin box, an editable combo box) has focus, Left and Right move its cursor and never switch the file. |
| AC-050-5 | While the tag tree or a slider has focus, Left and Right keep their meaning there and do not switch the file. |
| AC-050-6 | After a file is opened by any route, focus is on its preview, unless a text field had focus, which keeps it. |
| AC-050-7 | Left and Right with Shift, Ctrl or Meta do not switch files; Alt+Left and Alt+Right remain SRS-008's ◀ ▶. |
| AC-050-8 | A switch by arrow key goes through the same route as every other, so unsaved edits are guarded (SRS-009) and an unreadable file is stepped past (AC-008-13). |

## Traceability

- Verified by `tests/test_arrow_keys.py`, `TC-ARROW-01` … `TC-ARROW-07`.
- Implemented by `FolderNavMixin.keyPressEvent`, which receives the arrows only
  when the focused widget passed them on, and `_focus_open_file`, called by
  `load_file` after a successful open. `FilePreview` and `FileStrip` pass the
  arrows up rather than moving focus or scrolling.
- Extends SRS-038's shortcut set. The plain arrows are not registered shortcuts,
  because a shortcut would fire ahead of the tree and the sliders.
