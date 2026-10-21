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


def _presented(keyword: str, text: str) -> str:
    if keyword == "StudyDate":
        return _as_iso_date(text)
    if keyword == "PatientName":
        # "Doe^John^^^" is padding, not four empty name components.
        return text.rstrip("^") or text
    return text


def _field_text(ds, keywords: tuple[str, ...]) -> str:
    """The text for one field: the first candidate element carrying a value."""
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
            return UNREADABLE
        if text:
            return _presented(keyword, text)
    return EMPTY if present else ABSENT


def header_summary(ds) -> list[SummaryField]:
    """The summary fields for *ds*, in display order.

    ``None`` yields the same fields with every value absent, which is what the
    strip shows before a file has been opened.
    """
    return [
        SummaryField(
            label=label,
            value=ABSENT if ds is None else _field_text(ds, keywords),
            source=_source(keywords),
        )
        for label, keywords in _FIELDS
    ]
