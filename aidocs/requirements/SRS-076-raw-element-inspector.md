# SRS-076 — Show an element's value as bytes

| Field | Value |
|---|---|
| **ID** | SRS-076 |
| **Category** | Tag browsing |
| **Verification method** | Test |
| **Source** | `dicomviewer/core/raw_bytes.py`, `dicomviewer/ui/bytes_view.py`, `dicomviewer/app/bytes.py`, `dicomviewer/ui/tag_tree.py`, `dicomviewer/app/document.py`, `dicomviewer/app/settings_store.py` |
| **Status** | Implemented |

## Requirement

The system shall show the bytes of the element selected in the active slot's
tags panel in a Bytes tab of the bottom panel. It shall show how long the value
was declared to be, how many bytes are present and where the value starts in the
file. It shall read the bytes as hex, as text in a chosen character set, or as
numbers in the file's byte order. It shall show encapsulated Pixel Data fragment
by fragment, and shall copy or save what it shows. It shall offer every
tags-panel row a menu that opens the tab.

## Rationale

Improvements backlog R9 is feature idea 20, design D3
([`../design/improvements/D3-raw-element-inspector.md`](../design/improvements/D3-raw-element-inspector.md)).
The tags panel shows each value decoded. For a binary or undecodable value
(SRS-013, SRS-018) it shows only a size, which is exactly where a file's fault
lies. The Bytes tab is the second tab of the bottom panel (SRS-074).

**Opening it.** Every tags-panel row has a menu, opened by the right button,
the menu key or Shift+F10. The menu holds Inspect Bytes, Copy Tag (the
`(gggg,eeee)` number), Copy Value (the value as displayed) and, in an editing
session, Edit Value…. Edit Value… is disabled where SRS-018 refuses an edit.
View › Inspect Bytes (Ctrl+I, Cmd+I on macOS) opens the tab on the current row.
A double-click opens it on Pixel Data, on a binary or UN element, or on an
element that could not be decoded, in either session mode. A double-click on
any other element is still the edit gesture. Opening the tab shows the panel,
makes Bytes current and puts focus in the bytes.

**Following.** While Bytes is the current tab it shows the element current in
the active slot's tags panel, so walking the tags walks the bytes. A sequence,
or one of its items, says "A sequence has no bytes of its own. Choose an
element inside it." When no element is selected, the tab says "Select an
element in the tags panel, or choose Inspect bytes from its menu."

**Which bytes.** The tab shows the bytes stored in the file wherever it can.
- **Read from the file:** this is used while the file on disk is the one that
  was opened (same size, same modification time) and nothing has been edited
  since. The bytes are read at the element's offset, and the header just before
  that offset gives the stored VR and the declared length.
- **Taken from the value:** this is used when the value already is its bytes:
  a binary VR, Pixel Data, or an element that could not be decoded, which keeps
  the bytes it was read with.
- **Encoded from the current value:** this is used after an edit or a save, or
  once the file on disk has changed. The bytes are the value as it would now be
  written. The facts say so and the file offset is left out.

Pixel Data is never decoded for this.

**The facts.**
- **Element:** the number, and the name where there is one, including a
  private element's name from the dictionary (SRS-073).
- **Stored VR:** the VR as stored. When it is not one the dictionary allows,
  the dictionary's VR is added ("UN (dictionary: LO)"). An implicit VR file
  stores none.
- **Declared length:** the length the header gives, or "Undefined
  (encapsulated)".
- **Present:** the bytes there are, with any difference in words and a warning
  mark ("2 bytes, 6 short").
- **File offset:** in hex and decimal.

**Readings.** There are three readings:
- **Hex:** an 8-digit offset, sixteen bytes in two groups of eight, then the
  printable ASCII with `·` for anything else.
- **Text:** the bytes in the declared Specific Character Set, or in ASCII,
  Latin-1 or UTF-8. Control characters show as `·`, and bytes the set cannot
  read show as U+FFFD.
- **Numbers:** US, SS, UL, SL, FL or FD, in the file's byte order (named in
  the choice), four index and value pairs to a row.

A selection, made by dragging or with Shift and the arrow keys, is kept when
the reading changes. Go to offset takes hex (`0x40`, `40h`) or decimal. After
the last row the tab says "End of the bytes present.", and adds how many
declared bytes are missing.

**Copy and Save.** Copy gives the selection, or the whole value, in the form it
is shown:
- space-separated hex;
- the text;
- one number per line.

Save bytes… writes the value, or the fragment shown, to a chosen file. The
suggested name is the tag's number, such as `7FE00010.bin`. Neither changes the
dataset or its modified state.

**Size.** Only the rows on screen are drawn, so a value of several megabytes
opens at once.

**Deliberately excluded:** the design's exclusions. Bytes cannot be edited,
searched for patterns, or parsed as private payloads.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-076-1 | Every element row of the tags panel has a menu, opened by the right button, the menu key or Shift+F10, with Inspect Bytes, Copy Tag and Copy Value, and Edit Value… in an editing session (disabled where SRS-018 refuses). Inspect Bytes and View › Inspect Bytes (Ctrl+I) open the Bytes tab on that element. |
| AC-076-2 | A double-click on Pixel Data, a binary or UN element, or an element that could not be decoded opens the Bytes tab, in either session mode, and never an edit dialog; a double-click on any other element in an editing session still opens its editor. |
| AC-076-3 | While Bytes is the current tab it follows the active slot's tags-panel selection and the active slot; a sequence, a sequence item and no selection show their messages. The tab is remembered as the panel's tab is (SRS-074). |
| AC-076-4 | The facts row gives the element, its stored VR (with the dictionary's when they differ), the declared length, the bytes present with any difference in words and a mark, and the file offset when the bytes are the file's; after an edit the bytes are the value as it would be written, and the facts say so. |
| AC-076-5 | Hex, Text (in the declared or a chosen character set) and Numbers (US, SS, UL, SL, FL, FD in the file's byte order) read the same bytes; a selection survives switching; the arrow keys move and, with Shift, extend it; Go to offset takes hex or decimal. |
| AC-076-6 | Encapsulated Pixel Data can be shown fragment by fragment, the Basic Offset Table first. |
| AC-076-7 | A 3 MB value opens and scrolls without a visible delay. |
| AC-076-8 | Copy and Save bytes… give what is shown, the file named after the tag; the dataset is not modified. |

## Traceability

- Verified by `tests/test_bytes_panel.py`, `TC-BYTES-01` … `TC-BYTES-12`
  (with 01b, 03b, 04b, 05b, 05c and 11b), each citing the criterion it
  covers. As with the other post-Round-3 requirements, these IDs are not in
  [`../TEST_CASES.md`](../TEST_CASES.md), which is closed.
- Reading the bytes is done by `dicomviewer.core.raw_bytes`:
  - `element_bytes` and `ElementBytes`;
  - `StoredFile`, which `Document.stored` holds until an edit or a save;
  - `fragments` and the readings.
- The tab is `dicomviewer.ui.bytes_view.BytesPage`, and its virtual view is
  `ByteView`.
- `dicomviewer.app.bytes.BytesMixin` covers what the tab follows, how it is
  opened, and the row menu.
- `DicomTagTree.inspect_requested` and `path_of` support it, and Shift+F10
  works through `DicomTagTree.keyPressEvent`.
- `BYTES_TAB` joins `PANEL_TABS` in `dicomviewer.app.settings_store`.

## Notes

This requirement amends:
- SRS-018: the double-click it refuses as an edit now opens the bytes.
- SRS-052: the tags panel has a row menu.
- SRS-038: Ctrl+I is a new shortcut.
- SRS-074: Bytes is the panel's second tab.

**Readings of the design.**
- The design's facts row has no place to say where the bytes came from. An
  edited value is not what the file holds, so a sixth fact, "Read from", is
  shown only then.
- Text that the chosen set cannot read shows U+FFFD, not `·`, so it is not
  mistaken for a control character.
- The fragment choice also offers "All", the whole encapsulated value as
  stored.
