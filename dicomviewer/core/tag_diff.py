"""Tag differences between two files (D5, SRS-078).

Compares two datasets element by element: top-level elements by tag, a
private one by tag too (its creator is an element of its own, compared like
any other), sequence items by index. Values are compared as pydicom holds
them, value by value for a multi-valued element, not as displayed text.
Pixel Data is compared by its length and then a hash of its bytes, and never
decoded. The File Meta Information is compared too, ahead of the dataset.

Each element gives one :class:`DiffRow`, Same rows included, in the first
file's document order with the second's own elements placed where they fall
in tag order. An :class:`IgnoreList` then says which rows to leave out.

Pure pydicom: no Qt.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field

from pydicom.multival import MultiValue
from pydicom.tag import Tag

from dicomviewer.core.private_dict import private_entry
from dicomviewer.core.tag_export import csv_bytes, value_text
from dicomviewer.core.values import tag_str

CHANGED, A_ONLY, B_ONLY, SAME = "changed", "a_only", "b_only", "same"
KINDS = (CHANGED, A_ONLY, B_ONLY, SAME)
#: Each kind as the table and the CSV say it: a symbol and a word, so that
#: nothing rests on colour.
KIND_TEXT = {CHANGED: "≠ Changed", A_ONLY: "− A only", B_ONLY: "+ B only", SAME: "= Same"}
#: The words alone, for the CSV, where a leading + or − would read as a formula.
KIND_WORDS = {CHANGED: "Changed", A_ONLY: "A only", B_ONLY: "B only", SAME: "Same"}

PIXEL_DATA = 0x7FE00010
_DATE_TIME_VRS = ("DA", "TM", "DT")

#: The ignore list's categories, in the order the list shows them.
UIDS, DATES, META, PRIVATE, PIXELS = "uids", "dates", "meta", "private", "pixels"
CATEGORIES = (UIDS, DATES, META, PRIVATE, PIXELS)
CATEGORY_NAMES = {UIDS: "UIDs", DATES: "Dates and times", META: "File meta information",
                  PRIVATE: "Private elements", PIXELS: "Pixel Data"}
DEFAULT_CATEGORIES = frozenset({UIDS, DATES, META})


@dataclass(frozen=True)
class DiffRow:
    """One element of either file, and how the two differ in it.

    *path* is ``((sequence tag, item index), ..., tag)``, as the tags panel
    finds a row by (SRS-046). *a* and *b* are the value as text, None where
    that file lacks the element.
    """

    kind: str
    path: tuple
    name: str
    vr: str
    a: str | None
    b: str | None

    @property
    def tag(self) -> int:
        return self.path[-1]

    @property
    def location(self) -> str:
        """The path as the table shows it: ``(0040,0555)[1] › (0040,A043)``."""
        parts = [f"{tag_str(Tag(seq))}[{index}]" for seq, index in self.path[:-1]]
        return " › ".join(parts + [tag_str(Tag(self.tag))])

    def categories(self) -> frozenset[str]:
        """The ignore list's categories this element falls in."""
        tag = Tag(self.tag)
        found = set()
        if self.vr == "UI":
            found.add(UIDS)
        if self.vr in _DATE_TIME_VRS:
            found.add(DATES)
        if tag.group == 0x0002 and len(self.path) == 1:
            found.add(META)
        if tag.is_private:
            found.add(PRIVATE)
        if self.tag == PIXEL_DATA and len(self.path) == 1:
            found.add(PIXELS)
        return frozenset(found)


@dataclass(frozen=True)
class IgnoreList:
    """What a comparison leaves out: whole categories, and single elements
    by tag, wherever they are."""

    categories: frozenset = DEFAULT_CATEGORIES
    tags: tuple[int, ...] = field(default=())

    def ignores(self, row: DiffRow) -> bool:
        return bool(row.categories() & self.categories) or row.tag in self.tags

    def to_json(self) -> str:
        return json.dumps({"categories": sorted(self.categories),
                           "tags": [tag_str(Tag(t)) for t in self.tags]})

    @classmethod
    def from_json(cls, text: str) -> "IgnoreList":
        """The list *text* holds; the default for anything unreadable."""
        try:
            stored = json.loads(text) if text else None
            categories = frozenset(c for c in stored["categories"] if c in CATEGORIES)
            tags = []
            for text_tag in stored.get("tags", []):
                tag = parse_tag(str(text_tag))
                if tag is not None and tag not in tags:
                    tags.append(tag)
            return cls(categories, tuple(tags))
        except (TypeError, ValueError, KeyError, AttributeError):
            return cls()


def parse_tag(text: str) -> int | None:
    """``(gggg,eeee)``, ``gggg,eeee``, ``ggggeeee`` or a keyword, as a tag;
    None if it is none of them."""
    text = text.strip()
    bare = text.strip("()").replace(",", "").replace(" ", "")
    if len(bare) == 8:
        try:
            return int(bare, 16)
        except ValueError:
            pass
    from pydicom.datadict import tag_for_keyword
    tag = tag_for_keyword(text)
    return int(tag) if tag is not None else None


# ── comparing ────────────────────────────────────────────────────────────────

def _element(ds, tag):
    try:
        return ds[tag]
    except Exception:                   # noqa: BLE001 - SRS-013: unreadable
        return None


def _name(ds, element, tag) -> str:
    if element is not None and getattr(element, "keyword", ""):
        return element.name
    entry = private_entry(ds, Tag(tag)) if ds is not None else None
    if entry is not None:
        return entry.name
    return getattr(element, "name", "") or ""


def _items(element) -> list:
    try:
        return list(element.value or ())
    except Exception:                   # noqa: BLE001 - a sequence that will not list
        return []


def _comparable(element):
    """What two elements' values are compared by."""
    try:
        value = element.value
    except Exception:                   # noqa: BLE001 - SRS-013
        return ("<unreadable>",)
    if isinstance(value, (MultiValue, list, tuple)):
        return tuple(_one(v) for v in value)
    return _one(value)


class _NaN:
    """Stands for a NaN, so that NaN in both files compares the same."""

    def __repr__(self):
        return "nan"


_NAN = _NaN()


def _one(value):
    if isinstance(value, (bytes, bytearray)):
        return bytes(value)
    if isinstance(value, float) and math.isnan(value):
        return _NAN
    if isinstance(value, (int, float, str)):
        return value
    return str(value)                   # a PersonName, a Tag, …


def pixel_digest(element) -> tuple[int, str]:
    """Pixel Data's length and the SHA-256 of its bytes, never decoded."""
    try:
        data = bytes(element.value or b"")
    except Exception:                   # noqa: BLE001 - SRS-013
        return -1, "<unreadable>"
    return len(data), hashlib.sha256(data).hexdigest()


def _pixel_length(element) -> int:
    try:
        return len(element.value or b"")
    except Exception:                   # noqa: BLE001 - SRS-013
        return -1


def _text(element) -> str:
    if element is None:
        return "<unreadable>"
    return value_text(element)


def _pair(path, name, vr, a, b, digests=None) -> list[DiffRow]:
    """The rows of one element held by both files."""
    if vr == "SQ" and a is not None and b is not None and \
            getattr(b, "VR", None) == "SQ":
        a_items, b_items = _items(a), _items(b)
        rows = []
        for index, (a_item, b_item) in enumerate(zip(a_items, b_items)):
            inner = path[:-1] + ((path[-1], index),)
            rows += _compare(a_item, b_item, inner)
        n_a, n_b = len(a_items), len(b_items)
        # A different number of items is the sequence's own difference; the
        # items both hold are compared below it, element by element.
        kind = CHANGED if n_a != n_b else SAME
        return [DiffRow(kind, path, name, vr, _count(n_a), _count(n_b))] + rows
    if path[-1] == PIXEL_DATA and len(path) == 1 and a is not None and b is not None:
        (len_a, hash_a), (len_b, hash_b) = digests or (pixel_digest(a), pixel_digest(b))
        if (len_a, hash_a) == (len_b, hash_b):
            return [DiffRow(SAME, path, name, vr, f"{len_a:,} bytes", f"{len_b:,} bytes")]
        other = "other content" if len_a == len_b else "other length"
        return [DiffRow(CHANGED, path, name, vr, f"{len_a:,} bytes",
                        f"{len_b:,} bytes, {other}")]
    if a is None or b is None:
        same = a is None and b is None
    else:
        same = getattr(a, "VR", None) == getattr(b, "VR", None) and \
            _comparable(a) == _comparable(b)
    return [DiffRow(SAME if same else CHANGED, path, name, vr, _text(a), _text(b))]


def _count(n: int) -> str:
    return f"{n} item{'' if n == 1 else 's'}"


def _one_side(path, ds, element, kind) -> list[DiffRow]:
    """An element only one file has, and everything inside it."""
    tag = path[-1]
    vr = getattr(element, "VR", "") if element is not None else ""
    name = _name(ds, element, tag)
    text = _count(len(_items(element))) if vr == "SQ" else _text(element)
    if tag == PIXEL_DATA and len(path) == 1 and element is not None:
        text = f"{_pixel_length(element):,} bytes"
    row = DiffRow(kind, path, name, vr, text if kind == A_ONLY else None,
                  text if kind == B_ONLY else None)
    rows = [row]
    if vr == "SQ":
        for index, item in enumerate(_items(element)):
            inner = path[:-1] + ((tag, index),)
            for t in sorted(item.keys()):
                rows += _one_side(inner + (int(t),), item, _element(item, t), kind)
    return rows


def _compare(a_ds, b_ds, prefix=(), digest=None) -> list[DiffRow]:
    rows = []
    for tag in sorted(set(a_ds.keys()) | set(b_ds.keys())):
        path = prefix + (int(tag),)
        in_a, in_b = tag in a_ds, tag in b_ds
        if in_a and in_b:
            a, b = _element(a_ds, tag), _element(b_ds, tag)
            vr = getattr(a, "VR", None) or getattr(b, "VR", "") or ""
            digests = None
            if digest is not None and not prefix and int(tag) == PIXEL_DATA \
                    and a is not None and b is not None:
                digests = digest(a_ds, a), digest(b_ds, b)
            rows += _pair(path, _name(a_ds, a, tag) or _name(b_ds, b, tag), vr, a, b,
                          digests)
        elif in_a:
            rows += _one_side(path, a_ds, _element(a_ds, tag), A_ONLY)
        else:
            rows += _one_side(path, b_ds, _element(b_ds, tag), B_ONLY)
    return rows


def compare(a_ds, b_ds, digest=None) -> list[DiffRow]:
    """Every element of either file, File Meta Information first, as rows.

    *digest*, given, is asked for each file's Pixel Data digest as
    ``digest(dataset, element)``, so that a caller can keep the digest of a
    file it compares again; by default it is :func:`pixel_digest`.
    """
    a_meta = getattr(a_ds, "file_meta", None)
    b_meta = getattr(b_ds, "file_meta", None)
    rows = []
    if a_meta is not None or b_meta is not None:
        from pydicom.dataset import Dataset
        rows += _compare(a_meta if a_meta is not None else Dataset(),
                         b_meta if b_meta is not None else Dataset())
    return rows + _compare(a_ds, b_ds, digest=digest)


# ── what is shown ────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Summary:
    """The rows left after the ignore list, and how many it took out."""

    rows: tuple[DiffRow, ...]
    counts: dict
    ignored: int
    by_category: dict


def summarise(rows, ignore: IgnoreList) -> Summary:
    kept, ignored = [], 0
    by_category = {c: 0 for c in CATEGORIES}
    by_category["tags"] = 0
    for row in rows:
        for category in row.categories():
            by_category[category] += 1
        if row.tag in ignore.tags:
            by_category["tags"] += 1
        if ignore.ignores(row):
            ignored += 1
        else:
            kept.append(row)
    counts = {kind: sum(1 for r in kept if r.kind == kind) for kind in KINDS}
    return Summary(tuple(kept), counts, ignored, by_category)


#: The CSV's columns.
CSV_COLUMNS = ("Difference", "Tag path", "Name", "A value", "B value")


def diff_csv(rows, a_name: str, b_name: str) -> bytes:
    """*rows* as CSV, after a line naming the two files (R3's conventions)."""
    return csv_bytes(CSV_COLUMNS, [
        (KIND_WORDS[r.kind], r.location.replace(" › ", " > "), r.name,
         "" if r.a is None else r.a, "" if r.b is None else r.b) for r in rows],
        preamble=[("Compared", f"A: {a_name}", f"B: {b_name}")])
