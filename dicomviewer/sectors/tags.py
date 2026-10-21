"""The Topcon private tags the sector panel reads and writes.

Named once here: the sequence holding the analysis items, the two text
elements that say what an item is, and the JSON payload with the sector
values (see :mod:`dicomviewer.sectors.payload`).
"""

#: Sequence of analysis items, one per layer or report.
SECTOR_SEQUENCE = (0x3F93, 0x101F)
#: What an item analyses, e.g. ``TSNIT`` for the RNFL circle scan.
ITEM_KIND = (0x3F93, 0x1020)
#: Which layer it reports, e.g. ``RNFL`` or ``Macula6``.
ITEM_LAYER = (0x3F93, 0x1021)
#: The item's sector values, a JSON object stored as LT text or UN bytes.
SECTOR_PAYLOAD = (0x3F93, 0x1023)
