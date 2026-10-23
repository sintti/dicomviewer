"""Names for private elements: DCMTK's private dictionary, by creator.

A private element ``(gggg,xxee)`` belongs to the block its Private Creator
``(gggg,00xx)`` reserved, so what it is depends on that creator's string, not
on the tag: two vendors can use the same group and element numbers for
different things, even in one file. It is looked up by *(group, creator,
element offset)*: the offset ``ee`` is the element's low byte, the same in
whichever block ``xx`` the creator was given.

The baseline is DCMTK's ``private.dic`` (``dicomviewer/data/dcmtk/``, with its
licence beside it), about 2,800 entries for 130 creators. pydicom's own
private dictionary, which the tags panel showed before, answers what DCMTK
does not, and an entry DCMTK only calls "Unknown" is left to it too; one
neither knows by name keeps pydicom's "Private tag data".

The dictionary's format, from its header: one entry per line, five fields
separated by tabs (tag, VR, name, VM, version). The tag is
``(gggg,"CREATOR",ee)``, an offset in any block the creator reserved, or
``(gggg,"CREATOR",eeee)`` with ``eeee`` of 1000 or more, one fixed element;
``gggg-o-gggg`` is a range of groups of which only the odd ones match.

Pure Python: no Qt.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dicomviewer.diagnostics import get_logger

log = get_logger(__name__)

#: The bundled dictionary.
DCMTK_PRIVATE_DIC = Path(__file__).resolve().parent.parent / "data" / "dcmtk" / "private.dic"

#: Where an entry came from, for the tooltip.
DCMTK, PYDICOM = "DCMTK private.dic", "pydicom"

#: What DCMTK writes for an element it lists but does not know.
_UNKNOWN = "Unknown"

_TAG = re.compile(
    r'^\((?P<group>[0-9A-Fa-f]{4})(?:-(?P<odd>o)?-?(?P<last>[0-9A-Fa-f]{4}))?,'
    r'"(?P<creator>[^"]*)",(?P<element>[0-9A-Fa-f]{2}|[0-9A-Fa-f]{4})\)$')


@dataclass(frozen=True)
class PrivateEntry:
    """What a dictionary says one private element is."""

    name: str
    vr: str
    vm: str
    source: str


class PrivateDictionary:
    """Private elements by (group, creator, offset), and fixed elements."""

    def __init__(self):
        self._offsets: dict[tuple[int, str, int], PrivateEntry] = {}
        self._fixed: dict[tuple[int, str, int], PrivateEntry] = {}
        #: Entries for a range of groups: (first, last, odd only, creator,
        #: element, fixed, entry). Few, so searched in turn.
        self._ranges: list[tuple[int, int, bool, str, int, bool, PrivateEntry]] = []

    def __len__(self) -> int:
        return len(self._offsets) + len(self._fixed) + len(self._ranges)

    @property
    def creators(self) -> set[str]:
        return ({c for _, c, _ in self._offsets} | {c for _, c, _ in self._fixed}
                | {r[3] for r in self._ranges})

    def add_line(self, line: str) -> bool:
        """Add one line of a ``private.dic``; False if it is not an entry."""
        line = line.rstrip("\r\n")
        if not line.strip() or line.lstrip().startswith("#"):
            return False
        fields = line.split("\t")
        fields = [f for f in fields if f != ""]   # some lines align with extra tabs
        if len(fields) < 4:
            return False
        match = _TAG.match(fields[0].strip())
        if match is None:
            return False
        creator = match["creator"].strip()
        entry = PrivateEntry(name=fields[2].strip(), vr=fields[1].strip(),
                             vm=fields[3].strip(), source=DCMTK)
        element = int(match["element"], 16)
        fixed = len(match["element"]) == 4
        group = int(match["group"], 16)
        if match["last"]:
            self._ranges.append((group, int(match["last"], 16), bool(match["odd"]),
                                 creator, element, fixed, entry))
        elif fixed:
            self._fixed[(group, creator, element)] = entry
        else:
            self._offsets[(group, creator, element)] = entry
        return True

    def lookup(self, group: int, creator: str, element: int) -> PrivateEntry | None:
        """The entry for element *element* of *group* in *creator*'s block."""
        creator = creator.strip()
        offset = element & 0xFF
        found = (self._fixed.get((group, creator, element))
                 or self._offsets.get((group, creator, offset)))
        if found is not None:
            return found
        for first, last, odd, c, e, fixed, entry in self._ranges:
            if (c == creator and first <= group <= last and (not odd or group % 2)
                    and (e == element if fixed else e == offset)):
                return entry
        return None


def parse(text: str) -> PrivateDictionary:
    dictionary = PrivateDictionary()
    for line in text.splitlines():
        dictionary.add_line(line)
    return dictionary


@lru_cache(maxsize=1)
def baseline() -> PrivateDictionary:
    """The bundled dictionary, read once. Empty, and logged, if it cannot be."""
    try:
        dictionary = parse(DCMTK_PRIVATE_DIC.read_text(encoding="utf-8", errors="replace"))
    except OSError as e:
        log.warning("Private dictionary not read: %s: %s", type(e).__name__, e)
        return PrivateDictionary()
    log.debug("Private dictionary: %d entries for %d creators",
              len(dictionary), len(dictionary.creators))
    return dictionary


def _pydicom_entry(tag: int, creator: str) -> PrivateEntry | None:
    try:
        from pydicom.datadict import get_private_entry
        vr, vm, name, _retired = get_private_entry(tag, creator)
    except Exception:                   # noqa: BLE001 - KeyError, or a creator it rejects
        return None
    if not name or name == _UNKNOWN:
        return None
    return PrivateEntry(name=name, vr=vr, vm=vm, source=PYDICOM)


def creator_of(dataset, tag: int) -> str | None:
    """The Private Creator string that reserved *tag*'s block in *dataset*.

    None when *tag* is not a private data element (an odd group, element
    0x1000 or more) or its creator is absent or not text.
    """
    group, element = tag >> 16, tag & 0xFFFF
    if not group % 2 or group <= 0x0008 or element < 0x1000:
        return None
    try:
        creator = dataset.get((group << 16) | (element >> 8))
        value = getattr(creator, "value", None)
    except Exception:                   # noqa: BLE001 - an unreadable creator is none
        return None
    if isinstance(value, bytes):
        value = value.decode("ascii", errors="replace")
    if not isinstance(value, str) or not value.strip():
        return None
    return value.strip()


def private_entry(dataset, tag: int) -> PrivateEntry | None:
    """What *tag* is in *dataset*: DCMTK's entry, else pydicom's, else None."""
    creator = creator_of(dataset, int(tag))
    if creator is None:
        return None
    entry = baseline().lookup(int(tag) >> 16, creator, int(tag) & 0xFFFF)
    if entry is not None and entry.name and entry.name != _UNKNOWN:
        return entry
    return _pydicom_entry(int(tag), creator)
