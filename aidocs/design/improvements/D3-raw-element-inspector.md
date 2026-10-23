# D3 — Raw element inspector

Feature 20. Canvas board: **D3 · Raw element inspector (20)**. Builds on the
bottom panel defined in [D1](D1-validation-panel.md); it adds the **Bytes**
tab.

## Opening it

- **A context menu on every tags-panel row** (new; the tags panel has none
  today): *Inspect bytes* (Ctrl+I / Cmd+I), *Copy tag* (the `(gggg,eeee)`
  number), *Copy value* (the displayed value), a separator, and *Edit value…*
  (present in editing sessions, disabled where SRS-018 forbids editing). The
  menu also opens from the keyboard's menu key and Shift+F10.
- **Double-click** on a binary-VR element (OB, OW, OD, OF, OL, OV), a `UN`
  element, Pixel Data, or an element that could not be decoded (SRS-013)
  opens Bytes, in viewing and editing sessions alike. Today that double-click
  does nothing (SRS-018); SRS-018's refusal to edit is unchanged.
- Opening means: show the bottom panel if hidden, make Bytes the current tab,
  and show the element. Focus moves to the byte view.

## Following the selection

While Bytes is the current tab, it shows whatever element is current in the
**active slot's** tags panel. Walking the tags with the arrow keys walks the
bytes. Any element can be shown, text ones included: their bytes are the
encoded value. A sequence shows "A sequence has no bytes of its own. Choose an
element inside it." With nothing selected: "Select an element in the tags
panel, or choose Inspect bytes from its menu."

## Layout

1. **Facts row.** Small label over value, left to right: Element (tag; the
   name if it has one), Stored VR (and "dictionary: SQ" when the stored VR
   differs, as with VR-02), Declared length, Present, File offset (when the
   reader knows it; otherwise left out). A mismatch between declared and
   present length is said in words after the warning icon: "1 018 bytes, 6
   short", or "… 4 more than declared". Undefined length reads "Undefined
   (encapsulated)".
2. **Toolbar.** A segmented control *Hex | Text | Numbers*; for Text, a
   character set combo (the declared Specific Character Set, labelled
   "(declared)", then ASCII, Latin-1, UTF-8); for Numbers, a VR combo (US, SS,
   UL, SL, FL, FD), read in the transfer syntax's byte order, which is named in
   the combo ("little endian"). *Go to offset* field (hex or decimal). On the
   right: the selection ("Selected 0x40–0x4F · 16 bytes"), **Copy**, **Save
   bytes…**. For encapsulated Pixel Data a *Fragment* combo ("Fragment 1 of 3 ·
   12 034 bytes") comes first, with the Basic Offset Table as fragment 0.
3. **Byte view**, `tag-value` mono 12px, 20px rows. Hex: offset (8 hex
   digits, `fg-muted`), sixteen bytes in two groups of eight, then a text
   column with printable ASCII and `·` (in `fg-muted`) for anything else.
   Text: the decoded string with control characters shown as `·`. Numbers: an
   index / value grid, four pairs per row.
4. **End marker.** After the last row, in plain text: "End of the bytes
   present." plus, when short, "6 declared bytes are missing."

A selection made in Hex (drag, or Shift+arrows) is kept when switching
reading, and is highlighted in both the hex and text columns with
`selection`.

## Copy and save

- **Copy**: the selection, or the whole value if nothing is selected, as
  space-separated hex in Hex, as text in Text, as one number per line in
  Numbers.
- **Save bytes…**: the raw value (or the current fragment) to a file chosen in
  a save dialog, suggested name `<tag without punctuation>.bin`, e.g.
  `3F931022.bin`.

Neither changes the dataset or its modified state.

## Size

The view is virtual: rows are made as they scroll, so a several-megabyte Pixel
Data value opens at once. Pixel Data is never decoded for this; the bytes are
shown as stored.

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-1 | Every tags-panel row has a context menu with Inspect bytes, Copy tag and Copy value (and Edit value… in an editing session); Inspect bytes and Ctrl+I open the Bytes tab on that element. |
| AC-2 | Double-clicking a binary, UN, Pixel Data or undecodable element opens the Bytes tab, in either session mode, and never an edit dialog. |
| AC-3 | While Bytes is current it follows the active slot's tags-panel selection; sequences and no selection show their messages. |
| AC-4 | The facts row shows declared and present length; a difference is stated in words with the number of bytes. |
| AC-5 | Hex, Text (in the declared or a chosen character set) and Numbers (US, SS, UL, SL, FL, FD in the dataset's byte order) render the same bytes; a selection survives switching. |
| AC-6 | Encapsulated Pixel Data can be shown fragment by fragment. |
| AC-7 | A 3 MB value opens and scrolls without a visible delay. |
| AC-8 | Copy and Save bytes… export what is shown; the dataset is not modified. |

## Not in this design

Editing bytes; searching for byte patterns; parsing private payloads (the
sector payload parser stays where it is). Private element names from R6 appear
in the Element fact once R6 is in.
