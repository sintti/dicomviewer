# SRS-051 — Long folders and the preview cache

| Field | Value |
|---|---|
| **ID** | SRS-051 |
| **Category** | Folder navigation |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/file_strip.py`, `dicomviewer/app/window.py`, `dicomviewer/app/folder_nav.py`, `dicomviewer/ui/theme.py` |
| **Status** | Implemented |

## Requirement

The system shall make the file strip's pictures (SRS-049) only for the previews
in view and a few either side, shall keep each picture once made for the rest
of the session, and shall show the open file's place in its folder as `n / N`
at the strip's right end.

## Rationale

Step 6 of the UI redesign plan ("Long folders and preview cache"). A CT series
can hold two thousand slices. Step 4 read every one of them for its picture,
which kept a disk or a network share busy for minutes for pictures nobody
scrolled to, and held them all in memory.

**Only what is in view.** The squares in the viewport, and six either side so a
short scroll finds them ready, are given pictures, nearest the open file first.
Scrolling asks for the new squares once the strip has settled for 40 ms, so
dragging the scroll bar across a long folder does not start a read at every
position. Squares that leave the range let go of their pictures.

**Made once.** A picture, or the finding that a file has none, is kept in a
cache of 400 pictures (about 30 MB) by path, least recently used first out.
Scrolling back, or returning to a folder, shows the kept pictures at once and
reads none of those files again.

**Built at once.** The row of previews is built before it is shown and swapped
in whole: built in place, one preview at a time, a folder of two thousand took
seconds to lay out.

**The counter moves to the strip.** The `n / N` of SRS-008 (AC-008-7) leaves the
title bar for the strip's right end, beside the previews it counts. ◀ ▶ stay in
the title bar until later steps rework it.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-051-1 | Pictures are made only for the previews in view and up to six either side of them; no other file of the folder is read for a picture. |
| AC-051-2 | Scrolling the strip gives the previews that come into range their pictures, and those that leave it let theirs go. |
| AC-051-3 | A picture is made once: scrolling back to it, or opening a file of the folder again after another folder, shows it without reading the file. |
| AC-051-4 | The cache holds at most 400 pictures (under 40 MB), dropping the least recently used first; a file found to have no picture is remembered as such. |
| AC-051-5 | The strip's right end shows the open file's 1-based position and the list length as `n / N`, beside the previews and not over them; with no file open it is hidden. The title bar no longer shows it. |
| AC-051-6 | A file that cannot be read shows its warning mark (AC-049-5) whenever its square is in range, and is not read again. |
| AC-051-7 | A list of two thousand files is built into the strip in under two seconds, and only the files in range are read. |

## Traceability

- Verified by `tests/test_strip_cache.py`, `TC-LONG-01` … `TC-LONG-07`.
- Implemented by `FileStrip.visible_range`, `_refresh_pictures` and
  `ThumbnailCache` in `dicomviewer/ui/file_strip.py`. `ThumbnailWorker` takes
  the indices to make. The counter is `FileStrip.counter`, which the window
  keeps as `nav_label` and `FolderNavMixin._update_nav_state` writes.
- Refines [SRS-049](SRS-049-file-strip.md) (AC-049-3, AC-049-4: pictures now
  only in range) and moves [SRS-008](SRS-008-browse-sibling-files-in-folder.md)'s
  position indicator (AC-008-7).

## Notes

**Keyed by path.** A picture is kept by the file's path, so a file replaced on
disk with different pixels under the same name keeps its old picture until the
application restarts or the cache drops it. SRS-049's note holds: an edit or a
save does not change the pixel data a picture shows.
