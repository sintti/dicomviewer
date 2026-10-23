"""The tags as CSV or as DICOM JSON, and the sector values as CSV.

Pure domain logic: no Qt, no widgets, no filesystem. Each function returns
the bytes of the file, for :func:`dicomviewer.core.export.write_bytes_atomically`
to write; the commands that offer them are in :mod:`dicomviewer.app.export`.

The tag exports take an optional *keep* test, so that what is written is what
the tags panel shows under its filter. An element is written when *keep*
accepts it; a sequence is written when it is kept itself or holds an element
that is, and then with only the items that hold one.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Callable
from dataclasses import dataclass

from pydicom.multival import MultiValue
from pydicom.tag import Tag

from dicomviewer.core.private_dict import private_entry
from dicomviewer.core.values import BINARY_VRS, NA_VALUE, format_value, tag_str

#: The CSV columns of the tag export.
TAG_COLUMNS = ("Location", "Tag", "Name", "VR", "Value")
#: The CSV columns of the sector export.
SECTOR_COLUMNS = ("Layout", "Sector", "Key", "Value")

#: What a spreadsheet takes a cell starting with one of these for: a formula.
#: A value from the file must arrive as text, so such a cell gets a leading
#: apostrophe, the spreadsheet's own mark for "this is text". A minus sign
#: before a number is a negative number, which is left alone.
_FORMULA_STARTS = ("=", "+", "@", "\t", "\r", "-")


@dataclass(frozen=True)
class TagExport:
    """An export's bytes, and how many elements went into it."""

    data: bytes
    #: Elements written.
    elements: int
    #: Elements that could not be encoded and were left out (JSON only).
    skipped: int = 0


Keep = Callable[[object], bool] | None


# ── which elements ────────────────────────────────────────────────────────────

def _kept(ds, keep: Keep, prefix=()):
    """(path, element, kept items, name) for each element to write, in
    document order.

    For a sequence the third item is a list of (index, item dataset, its
    entries); for any other element it is None. The name is the dictionary's,
    a private element's by its creator (SRS-073).
    """
    entries = []
    for tag in sorted(ds.keys()):
        try:
            element = ds[tag]
        except Exception:               # noqa: BLE001 - written as unreadable
            element = _Unreadable(tag)
        path = prefix + (int(tag),)
        if getattr(element, "VR", None) == "SQ" and not isinstance(element, _Unreadable):
            items = []
            for index, item in enumerate(_items(element)):
                inner = _kept(item, keep, path[:-1] + ((int(tag), index),))
                if inner or keep is None:
                    items.append((index, item, inner))
            if keep is None or keep(element) or items:
                entries.append((path, element, items, _name(ds, element)))
        elif keep is None or keep(element):
            entries.append((path, element, None, _name(ds, element)))
    return entries


def _name(ds, element) -> str:
    if not isinstance(element, _Unreadable) and not getattr(element, "keyword", ""):
        private = private_entry(ds, element.tag)
        if private is not None:
            return private.name
    return getattr(element, "name", "") or getattr(element, "keyword", "")


def _items(element):
    try:
        return list(element.value or ())
    except Exception:                   # noqa: BLE001 - a sequence that will not list
        return []


class _Unreadable:
    """Stands in for an element that raises on access (SRS-013)."""

    VR = "??"
    keyword = ""
    name = "<decode error>"

    def __init__(self, tag):
        self.tag = Tag(tag)


def _location(path) -> str:
    parts = [f"{tag_str(Tag(seq))}[{index}]" for seq, index in path[:-1]]
    return " > ".join(parts + [tag_str(Tag(path[-1]))])


def _count(entries) -> int:
    return sum(1 + sum(_count(inner) for _, _, inner in (items or []))
               for _, _, items, _ in entries)


# ── CSV ───────────────────────────────────────────────────────────────────────

def _cell(text: str) -> str:
    if text.startswith(_FORMULA_STARTS) and not _is_negative_number(text):
        return "'" + text
    return text


def _is_negative_number(text: str) -> bool:
    """Whether *text* is a number, or numbers joined by ``\\``, led by a minus:
    ``-1.5`` or an Image Position Patient of ``-1.5\\2\\3``."""
    if not text.startswith("-"):
        return False
    try:
        for part in text.split("\\"):
            float(part)
    except ValueError:
        return False
    return True


def value_text(element) -> str:
    """The value in full: format_value's text, without its length cap."""
    if isinstance(element, _Unreadable):
        return "<unreadable>"
    if element.tag == (0x7FE0, 0x0010) or element.VR in BINARY_VRS or element.VR == "SQ":
        return format_value(element)
    try:
        value = element.value
        if value is None:
            return ""
        # Only a MultiValue holds several values: a PersonName is iterable
        # too, character by character, and is one value.
        if isinstance(value, (MultiValue, list, tuple)):
            return "\\".join(str(v) for v in value)
        return str(value)
    except Exception:                   # noqa: BLE001 - SRS-013
        return "<unreadable>"


def csv_bytes(header, rows, preamble=()) -> bytes:
    """*rows* under *header* as CSV, each cell safe from a spreadsheet's
    formulas; *preamble* rows, if any, come before the header."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    for row in preamble:
        writer.writerow([_cell(str(cell)) for cell in row])
    writer.writerow(header)
    for row in rows:
        writer.writerow([_cell(str(cell)) for cell in row])
    # UTF-8 with a byte-order mark, so a spreadsheet opened on any platform
    # reads Ä and µ as they are rather than guessing a code page.
    return buffer.getvalue().encode("utf-8-sig")


def tags_csv(ds, keep: Keep = None) -> TagExport:
    """One row per element, sequences and their items' elements included."""
    entries = _kept(ds, keep)
    rows = []

    def add(entries):
        for path, element, items, name in entries:
            rows.append((_location(path), tag_str(element.tag), name,
                         element.VR, value_text(element)))
            for _, _, inner in items or ():
                add(inner)
    add(entries)
    return TagExport(csv_bytes(TAG_COLUMNS, rows), len(rows))


# ── DICOM JSON ────────────────────────────────────────────────────────────────

def tags_json(ds, keep: Keep = None) -> TagExport:
    """The dataset in the DICOM JSON Model of PS3.18 F.2.

    Binary values are written inline, base64, as ``InlineBinary``. An element
    pydicom cannot encode is left out and counted, rather than costing the
    rest of the export.
    """
    skipped = 0

    def encode(entries) -> dict:
        nonlocal skipped
        out = {}
        for _path, element, items, _label in entries:
            key = f"{element.tag.group:04X}{element.tag.element:04X}"
            if isinstance(element, _Unreadable):
                skipped += 1
                continue
            if element.VR == "SQ":
                out[key] = {"vr": "SQ", "Value": [encode(inner) for _, _, inner in items]}
                continue
            try:
                out[key] = element.to_json_dict(None, 0)
            except Exception:           # noqa: BLE001 - one element, not the export
                skipped += 1
        return out

    entries = _kept(ds, keep)
    body = encode(entries)
    data = json.dumps(body, indent=2, ensure_ascii=False).encode("utf-8")
    return TagExport(data, _count(entries) - skipped, skipped)


# ── sector values ─────────────────────────────────────────────────────────────

def _number(value) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return NA_VALUE if value == NA_VALUE else value
    return f"{value:.15g}"


def sectors_csv(wheels) -> bytes:
    """One row per sector and one per Total, for each (layout, SectorData)."""
    rows = []
    for layout, data in wheels:
        for label, key, value in zip(data.labels, data.json_keys, data.values):
            rows.append((layout, label, key, _number(value)))
        if data.total is not None:
            rows.append((layout, "Total", "Total", _number(data.total)))
    return csv_bytes(SECTOR_COLUMNS, rows)
