# SRS-049 — Show the folder's files as a strip of square previews

| Field | Value |
|---|---|
| **ID** | SRS-049 |
| **Category** | Folder navigation |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/file_strip.py`, `dicomviewer/render/thumbnail.py`, `dicomviewer/app/folder_nav.py`, `dicomviewer/app/window.py`, `dicomviewer/app/session.py`, `dicomviewer/ui/theme.py` |
| **Status** | Implemented |

## Requirement

The system shall show the files of the open file's folder (SRS-008) as a row of
square previews above the viewer, one for each file, in the folder's order, each
a picture of the file's first frame with the file's name under it; shall mark the
open file with an accent ring; and shall open a file when its preview is
activated, by mouse or keyboard.

## Rationale

Step 4 of the UI redesign plan ("File strip of square previews"). A file is
recognised by its picture faster than by its name, and the strip shows where the
open file sits in its folder at a glance, which `n / N` alone does not.

**Real buttons.** Each preview is a button that takes keyboard focus and names
itself (its file name) to a screen reader, so the strip is as usable without a
mouse as with one. Arrow-key navigation arrives with step 5.

**Pictures off the UI thread.** A folder can hold hundreds of files, each of which
must be read and decoded to be drawn. The pictures are made one at a time on a
worker thread, nearest the open file first, and appear as they are ready, so
opening a file never waits for the strip. Making only the previews in view, and
keeping them between folders, is step 6 ([SRS-051](SRS-051-long-folders-preview-cache.md)).

**Failure shown in place.** A file that cannot be read, or has no image, shows a
warning mark in its square rather than an empty one, because a blank square reads
as "not drawn yet".

**Folders only list.** The strip takes the list of SRS-008 as it is — one
directory read, one check of the file type, `is_browsable` — and adds nothing to
what counts as a DICOM file. Images and PDFs in the folder arrive with step 24.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-049-1 | Below the title bar and above the header strip there is a strip, always present and 104px high (with room under it for its scroll bar). With a file open it holds one preview for each file of SRS-008's list, in its order; with none open it is empty. |
| AC-049-2 | A preview is 68px square with the file's name under it, shortened in the middle if it is too long, and the whole name on hover. Its accessible name is the file's name. A name that looks like markup is shown as written. |
| AC-049-3 | The picture is the file's first frame, windowed as the viewer would open it, fitted to the square with its aspect ratio and centred on black. It is made on a worker thread, so a preview not yet made is a quiet empty square and opening a file does not wait for any. |
| AC-049-4 | The pictures are made nearest the open file first. |
| AC-049-5 | A file that cannot be read or has no image to show gets a warning mark in its square. |
| AC-049-6 | Exactly one preview, that of the open file, wears the accent ring and a bold name. It follows ◀ ▶, a click, and opening a file by any other route. |
| AC-049-7 | Activating a preview, by click or by Space or Enter while it has focus, opens that file by the same route as every other way of opening one, so unsaved edits are guarded (SRS-009). |
| AC-049-8 | Stepping within the same folder moves the ring and the scroll position only: the previews are kept and no file is read again. A different folder replaces them, and pictures still being made for the old one are discarded. |
| AC-049-9 | The open file's preview is scrolled into view. |
| AC-049-10 | Closing the window or quitting stops the worker and waits for it. |

## Traceability

- Verified by `tests/test_file_strip.py`, `TC-STRIP-01` … `TC-STRIP-09`, each
  citing the criterion it covers.
- Built on the list of [SRS-008](SRS-008-browse-sibling-files-in-folder.md):
  `FolderNavMixin._update_nav_state` hands that list to `FileStrip.set_files` on
  every path through `_scan_folder`, the failed listing included.
- The picture is `render.thumbnail.thumbnail_for_path`, which reuses
  `prepare_image` and `array_to_qimage`, so a preview shows what the viewer would.

## Notes

**Thumbnails of the current file.** The strip decodes the open file a second time
for its picture. It is one extra decode of a file already open and, being near
the open file, it is the first one made. Step 6's cache
([SRS-051](SRS-051-long-folders-preview-cache.md)) keeps it, so it is made once
per session rather than once per visit to the folder.

**Edits are not in the picture.** The preview is of the file on disk; it is not
redrawn after an edit or a save. Neither changes the pixel data the picture shows.

Amended by SRS-079 (R12, design D6): the strip can be narrowed to a series,
a study (one preview per series) or the files the Studies view could not
group, with a scope chip at its left end whose × shows the folder again.
