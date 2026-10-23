"""The handful of elements that identify a file at a glance.

Pure domain logic: no Qt, no widgets, no filesystem. This module decides
*what* the header summary says; how it is laid out is the strip widget's
problem, and the two are tested separately.

Three outcomes are kept distinct for every field, because an inspector that
collapses them cannot answer the question it exists to answer: an element
absent from the dataset, an element present but carrying nothing, and an
element whose value will not decode.
"""

from __future__ import annotations

from dataclasses import dataclass

from pydicom.datadict import tag_for_keyword
from pydicom.tag import Tag
from pydicom.uid import UID

from dicomviewer.core.values import tag_str

#: Shown for an element the dataset does not contain at all.
ABSENT = "—"
#: Shown for an element that is present but holds no value.
EMPTY = "(empty)"
#: Shown for an element whose value raises on access (see SRS-013).
UNREADABLE = "<unreadable>"

# Label, and the elements consulted for it in order of preference. Laterality
# is the only field with a fallback: Image Laterality is the per-image value
# and the more specific of the two, but plenty of ophthalmic exports carry
# only the series-level Laterality.
_FIELDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Patient", ("PatientName",)),
    ("ID", ("PatientID",)),
    ("Study date", ("StudyDate",)),
    ("Modality", ("Modality",)),
    ("SOP class", ("SOPClassUID",)),
    ("Laterality", ("ImageLaterality", "Laterality")),
    ("Manufacturer", ("Manufacturer",)),
    ("Model", ("ManufacturerModelName",)),
)


@dataclass(frozen=True)
class SummaryField:
    """One field of the header summary, ready to render."""

    label: str
    value: str
    #: The element(s) the value came from, named for a tooltip.
    source: str
    #: The text as stored, when the value shown replaces it rather than
    #: tidying it: a SOP class UID shown by its registered name. Empty
    #: otherwise, since the value then already is the stored text.
    stored: str = ""


def _tag(keyword: str) -> Tag:
    return Tag(tag_for_keyword(keyword))


def _source(keywords: tuple[str, ...]) -> str:
    """Name the candidate elements, so a reader can go find them in the tree."""
    return " / ".join(f"{kw} {tag_str(_tag(kw))}" for kw in keywords)


def _as_iso_date(text: str) -> str:
    """``YYYYMMDD`` reads as ``YYYY-MM-DD``; anything else is shown as stored.

    A DA that is not eight digits is non-conformant, and SRS-006 keeps such a
    file readable — so it is displayed rather than rejected or reformatted.
    """
    if len(text) == 8 and text.isascii() and text.isdigit():
        return f"{text[:4]}-{text[4:6]}-{text[6:]}"
    return text


# The UID dictionary also names transfer syntaxes, frames of reference and
# the like; only these kinds of entry name what kind of object a file is.
_SOP_CLASS_TYPES = frozenset({"SOP Class", "Meta SOP Class"})


def _sop_class_name(text: str) -> str:
    """The registered name of a SOP class UID; any other UID as stored."""
    try:
        uid = UID(text)
        if uid.type not in _SOP_CLASS_TYPES:
            return text
        name = uid.name
    except Exception:                   # noqa: BLE001 - odd UID text
        return text
    return name or text


def sop_class_name(ds) -> str:
    """The name of *ds*'s SOP class, its UID if unregistered; "" if none."""
    try:
        text = str(ds.get("SOPClassUID", "") or "").strip("\0 ")
    except Exception:                   # noqa: BLE001 - an unreadable UID is none
        return ""
    return _sop_class_name(text) if text else ""


def _presented(keyword: str, text: str) -> str:
    if keyword == "SOPClassUID":
        return _sop_class_name(text)
    if keyword == "StudyDate":
        return _as_iso_date(text)
    if keyword == "PatientName":
        # "Doe^John^^^" is padding, not four empty name components.
        return text.rstrip("^") or text
    return text


def _field_text(ds, keywords: tuple[str, ...]) -> tuple[str, str]:
    """The text for one field, and the stored text it was presented from.

    The first candidate element carrying a value wins. The stored text is
    returned only when presenting it swapped it for something else.
    """
    present = False
    for keyword in keywords:
        tag = _tag(keyword)
        if tag not in ds:
            continue
        present = True
        try:
            raw = ds[tag].value
            text = "" if raw is None else str(raw).strip()
        except Exception:               # noqa: BLE001 - any decode failure
            return UNREADABLE, ""
        if text:
            shown = _presented(keyword, text)
            return shown, (text if keyword == "SOPClassUID" and shown != text else "")
    return (EMPTY if present else ABSENT), ""


def header_summary(ds) -> list[SummaryField]:
    """The summary fields for *ds*, in display order.

    ``None`` yields the same fields with every value absent, which is what the
    strip shows before a file has been opened.
    """
    fields = []
    for label, keywords in _FIELDS:
        value, stored = (ABSENT, "") if ds is None else _field_text(ds, keywords)
        fields.append(SummaryField(label=label, value=value,
                                   source=_source(keywords), stored=stored))
    return fields
