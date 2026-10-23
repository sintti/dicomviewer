# SRS-052 — Show the tags in a grouped panel beside the image

| Field | Value |
|---|---|
| **ID** | SRS-052 |
| **Category** | Tag browsing |
| **Verification method** | Test |
| **Source** | `dicomviewer/ui/tags_panel.py`, `dicomviewer/ui/tag_tree.py`, `dicomviewer/core/tag_groups.py`, `dicomviewer/app/window.py`, `dicomviewer/app/session.py`, `dicomviewer/ui/theme.py` |
| **Status** | Implemented |

## Requirement

The system shall show the tag tree (SRS-010) in a panel to the right of the
image, with the top-level elements listed under the headings Patient, Study,
Series, Equipment, Acquisition, Image and Other, and each element drawn as its
name and `(gggg,eeee)` number above its value.

## Rationale

Step 7 of the UI redesign plan ("Tags panel"). The tags describe the picture,
so they sit beside it, and they are read most often by what they are about
(who, which study, which series) rather than in the order a device wrote them.

**The same tree, drawn anew.** The panel is the existing tag tree, not a second
view of the dataset: editing (SRS-017), sequences, the filter and its match
stepping (SRS-014, SRS-041) and Expand / Collapse All (SRS-015) work as before.
Each row still holds its four columns; one is drawn, across the panel's width,
by a delegate that lays out the design's two-line row.

**Groups.** A top-level element is listed under the group of the DICOM
information model it belongs to, decided by its tag (`core/tag_groups.py`):
the patient group (0010), a short list for study, series and equipment, the
rest of group 0018 as acquisition, group 0028, pixel data and a short list as
image, and everything else, private tags included, as other. Within a group
elements keep the order of the dataset. Items of a sequence stay under their
sequence. A group with no element in the file has no heading.

**What each row shows.** The element's name as the standard writes it
("Patient's Name"), its VR and number, and its value in a fixed-width face. The
design shows the number only; the VR is kept beside it because this is also an
editor, and what may be typed depends on it. A value too long for the panel is
cut with an ellipsis, and the whole of it shows on hover, as written.

**Width.** The panel starts at `size-tags-panel` (320px) and keeps that width
as the window grows; the splitter still moves, down to 220px. The split was
saved before with the tree on the left, so it is now kept under a new settings
key and the old one is not applied the wrong way round.

**Later steps.** Folding the panel to a rail is step 8
([SRS-053](SRS-053-fold-tags-panel.md)); the filter moves into
the panel, and also matches the names shown here, with step 9.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-052-1 | The tags panel is to the right of the image, under the header strip, with a 32px heading reading `TAGS`. It opens 320px wide (±12) and keeps its width when the window is widened. |
| AC-052-2 | Each top-level element is listed under exactly one heading, chosen by its tag as described above. |
| AC-052-3 | The headings appear in the order Patient, Study, Series, Equipment, Acquisition, Image, Other, open, each showing how many elements it holds (since step 9, how many a filter leaves it, SRS-054); a group with none is not shown. Within a group the elements keep the dataset's order. |
| AC-052-4 | A heading is not an element: it is never a filter match, cannot be selected or edited, and is hidden while none of its rows is shown. |
| AC-052-5 | An element row is two lines high: the element's name with its VR and `(gggg,eeee)` number on the first, its value on the second. |
| AC-052-6 | A value wider than the panel is cut short with an ellipsis, and hovering the row shows the whole value, literally. |
| AC-052-7 | A split saved while the tree was on the left is not applied to the new layout. |

## Traceability

- Verified by `tests/test_tags_panel.py`, `TC-TAGS-01` … `TC-TAGS-07`.
- Implemented by `TagsPanel`, `TagRowDelegate`, `DicomTagTree.populate` (the
  headings) and `drawRow`, and `group_of`.
- Changes [SRS-010](SRS-010-present-dataset-as-tag-tree.md) AC-010-1, -6, -7,
  -8 and -11, and [SRS-015](SRS-015-expand-and-collapse-tree.md) AC-015-4: the
  tree's top level is now the headings.
- Amended by [SRS-046](SRS-046-validate-the-open-file.md) (R7): a row a validation finding is about carries the error or warning mark before its name, and its findings in its tooltip.
- Amended by [SRS-076](SRS-076-raw-element-inspector.md) (R9): each element row has a menu (right button, menu key, Shift+F10) with Inspect Bytes, Copy Tag, Copy Value and, in an editing session, Edit Value….
