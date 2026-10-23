# SRS-073 — Name private elements from a bundled private dictionary

| Field | Value |
|---|---|
| **ID** | SRS-073 |
| **Category** | Tag browsing |
| **Verification method** | Test |
| **Source** | `dicomviewer/core/private_dict.py`, `dicomviewer/data/dcmtk/`, `dicomviewer/ui/tag_tree.py`, `dicomviewer/core/tag_export.py` |
| **Status** | Implemented |

## Requirement

The system shall bundle DCMTK's private tag dictionary with its licence;
shall name each private data element by looking it up under its Private
Creator, group and element offset, falling back to pydicom's private
dictionary; and shall show that name in the tags panel and the tag CSV
export, saying in the panel which creator and dictionary it came from.

## Rationale

Feature idea 3's baseline (improvements backlog R6, *3a*). Vendor blocks
are where a device keeps what the standard has no element for, and a reader
comparing a file with a conformance statement needs to know what they are.
pydicom's private dictionary named some of them; DCMTK's `private.dic` is
the de facto interchange format, about 2,800 entries for 130 creators,
including vendors pydicom's lacks (DLX, CMR42, Swissvision, OCULUS
Pentacam), and is the format later user dictionaries will be read in.

**Licence.** `private.dic` is distributed under DCMTK's licence, OFFIS e.V.'s
three-clause BSD licence ("See COPYRIGHT file for details", the file's
header). It is permissive and compatible with the application's Apache-2.0
licence (FEATURE_IDEAS, *Dependency licences*). It is bundled unmodified, from
DCMTK commit `108acdae424d6999b2e398243938d8c563315ecf`, with the applicable
part of DCMTK's COPYRIGHT file beside it in `dicomviewer/data/dcmtk/COPYRIGHT`,
which records the commit and the file's SHA-256. The licence asks that a
binary distribution reproduce the notice in its documentation: both
installers' THIRD_PARTY_NOTICES.txt carries it.

**Lookup.** A private element `(gggg,xxee)` belongs to the block its creator
`(gggg,00xx)` reserved, so it is looked up by the creator's string (spaces
trimmed, bytes decoded), the group and the offset `ee`: the same entry in
whichever block `xx` the file gave the creator, and different entries for
two creators that share a group in one file. The dictionary's other two
forms are honoured: a four-digit element (1000 or more) matches only that
element, and a `gggg-o-gggg` group range matches its odd groups. Inside a
sequence item, the item's own creator decides.

**Which name.** DCMTK's entry is used first, pydicom's when DCMTK has none,
and an entry either only calls "Unknown" is not a name: such an element keeps
pydicom's "Private tag data". DCMTK's names are keyword-like
(`CSAImageHeaderType`), which is how the Description column already shows
public elements (`PatientID`); pydicom's are its own, as before.

**In the tags panel.** The Description column shows the name, so the filter
finds an element by it. Hovering the name says what the name is, the
Private Creator, and the dictionary it came from; and when the dictionary
gives a VR other than the file's (an implicit-VR file has every private
element as UN) it says so. The element's VR and value are not changed:
reading a value with the dictionary's VR, and so editing it, is later work.

**Deliberately excluded:** converting UN values by the dictionary's VR; a
user dictionary folder and a reload command (item 3's later revisions, with
the settings dialog); Topcon entries, which wait for sample files; and the
anonymiser's use of the dictionary (item 7).

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-073-1 | `dicomviewer/data/dcmtk/private.dic` is DCMTK's file, unmodified, and `COPYRIGHT` beside it reproduces DCMTK's licence and names the commit and SHA-256 of the file. Every entry line of the file is read. |
| AC-073-2 | A private data element is found by its creator, group and offset in any block; two creators sharing a group and offset give their own entries; a creator with trailing spaces, or stored as bytes, is matched. |
| AC-073-3 | An entry with a four-digit element matches only that element; an entry with a `-o-` group range matches the odd groups in the range and no others. |
| AC-073-4 | With no DCMTK entry, or one named "Unknown", pydicom's private dictionary is used; with neither, the element has no entry. |
| AC-073-5 | A public element, a Private Creator element, and an element whose block has no creator have no entry. |
| AC-073-6 | The tags panel's Description column shows the entry's name, and the filter finds it; hovering it shows the name, the Private Creator, the dictionary, and the dictionary's VR when it differs from the file's. Public elements are shown as before. |
| AC-073-7 | The tag CSV export's Name column carries the same name. |
| AC-073-8 | The PyInstaller build bundles `dicomviewer/data/dcmtk`, py2app bundles the whole `dicomviewer` package, and THIRD_PARTY_NOTICES.txt reproduces the licence. |

## Traceability

- Verified by `tests/test_private_dict.py`, `TC-PRIV-01` … `TC-PRIV-10`, each
  citing the criterion it covers. As with the other post-Round-3 requirements
  these IDs are not in [`../TEST_CASES.md`](../TEST_CASES.md), which is closed.
- The dictionary: `dicomviewer.core.private_dict` (`parse`, `baseline`,
  `PrivateDictionary.lookup`, `creator_of`, `private_entry`), free of Qt.
- The panel: `DicomTagTree.populate` and the row delegate's tooltip; the
  export: `dicomviewer.core.tag_export`.
- The bundle: `dicomviewer.spec`'s datas, and
  `packaging/third_party_notices.py`'s `BUNDLED_DATA`.

## Notes

Amends SRS-010 (the Description column of a private element) and SRS-070
(the Name column of the tag CSV).
