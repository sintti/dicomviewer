# SRS-010 — Present the dataset as a four-column tag tree

| Field | Value |
|---|---|
| **ID** | SRS-010 |
| **Category** | Tag browsing |
| **Verification method** | Test |
| **Source** | `main.py:273-347`, `main.py:1398-1400`, `main.py:1427-1431` |
| **Status** | Implemented with known deviation |

## Requirement

The system shall display every element of the loaded dataset as a row in a tree
view with the columns **Tag**, **VR**, **Description** and **Value**.

## Rationale

The tag tree is the primary artefact of the application: it is how a user
inspects what a device actually wrote into a file.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-010-1 | The tree header shows exactly the four columns Tag, VR, Description, Value in that order. |
| AC-010-2 | The Tag column shows the group and element as eight uppercase hexadecimal digits in the form `(GGGG,EEEE)`. |
| AC-010-3 | The VR column shows the element's two-letter value representation. |
| AC-010-4 | The Description column shows the element's DICOM keyword, or its name when no keyword exists. |
| AC-010-5 | The Value column shows the formatted value as defined in SRS-011. |
| AC-010-6 | Every element of the main dataset produces exactly one top-level row, in the order the elements appear in the dataset rather than in sorted tag order. |
| AC-010-7 | The Tag and VR columns size to their contents, the Description column is user-resizable with an initial width of 240 pixels, and the Value column absorbs the remaining width. |
| AC-010-8 | Rows are drawn with alternating background colours and a single row can be selected at a time. |
| AC-010-9 | Before any file is loaded, the tree shows one placeholder row reading "Open a DICOM file to view its tags". |
| AC-010-10 | Loading a new file replaces the tree contents entirely; no rows from the previous file remain. |
| AC-010-11 | Tree rows are drawn in a fixed-width font, so that the hexadecimal tags in column 0 align vertically. |

## Known deviation

AC-010-11 is implemented by requesting the font family "Menlo", which exists
only on macOS. On the Windows build the request falls back silently to the
default proportional interface font and the tag column loses its alignment.
See code review finding Q3.

## Scope limitation

File meta information is out of scope. The tree is populated from the main
dataset's keys, which excludes the group `(0002,xxxx)` elements held separately
in `file_meta`, so the transfer syntax UID and media storage SOP class are not
displayed and are not counted by SRS-016.

## Traceability

- Implemented by `DicomTagTree.populate`, `DicomTagTree.__init__`, `DicomViewerApp._show_placeholder`.
- Each row stores its `DataElement` under `Qt.ItemDataRole.UserRole` on column 0, which is what enables SRS-017.
