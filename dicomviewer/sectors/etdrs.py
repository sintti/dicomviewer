"""The ETDRS grid in a Macular Grid Thickness and Volume Report (D8, SRS-081).

The report is a structured report (PS3.16 TID 2100): one measurement
container (TID 2101) per eye, each holding the nine subfield thicknesses, the
centre point thickness and the total volume as NUM items with LOINC codes,
and the eye as a Laterality modifier. Read-only: nothing here writes back.

Pure pydicom: no Qt.
"""

from __future__ import annotations

from dataclasses import dataclass

from dicomviewer.core.values import NA_VALUE
from dicomviewer.sectors.layouts import LEFT, RIGHT

#: The nine subfields in ETDRS-9 order: centre, inner S N I T, outer S N I T.
SUBFIELD_CODES = (
    "57109-1",  # Center Subfield Thickness
    "57110-9", "57111-7", "57112-5", "57113-3",  # Inner superior, nasal, inferior, temporal
    "57114-1", "57115-8", "57116-6", "57117-4",  # Outer superior, nasal, inferior, temporal
)
CENTRE_POINT_CODE = "57108-3"
TOTAL_VOLUME_CODE = "57118-2"

#: Laterality as a concept name (SCT, and the retired SRT form) and its values.
_LATERALITY_NAMES = {"272741003", "G-C171"}
_EYES = {"24028007": RIGHT, "G-A100": RIGHT, "7771000": LEFT, "G-A101": LEFT}


@dataclass(frozen=True)
class EtdrsGrid:
    """One eye's grid from a report."""

    #: The nine subfield thicknesses in µm (or the n/a marker), ETDRS-9 order.
    values: list
    centre_point: float | str | None
    total_volume: float | str | None
    #: ``R``, ``L`` or "" when the report does not say.
    eye: str


def _code(item, keyword: str = "ConceptNameCodeSequence") -> str:
    try:
        return str(getattr(item, keyword)[0].CodeValue).strip()
    except (AttributeError, IndexError, TypeError, KeyError):
        return ""


def _number(item):
    """A NUM item's value: a float, or the n/a marker when it has none."""
    try:
        measured = item.MeasuredValueSequence
        return float(measured[0].NumericValue)
    except (AttributeError, IndexError, TypeError, ValueError, KeyError):
        return NA_VALUE


def _children(item) -> list:
    try:
        return list(item.ContentSequence or ())
    except (AttributeError, TypeError):
        return []


def _eye(container) -> str:
    """The eye a measurement container is about, from its Laterality modifier,
    which may sit on it or one level down under the Finding Site."""
    stack = [container]
    while stack:
        for child in _children(stack.pop()):
            if _code(child) in _LATERALITY_NAMES:
                return _EYES.get(_code(child, "ConceptCodeSequence"), "")
            if getattr(child, "ValueType", "") == "CODE":
                stack.append(child)
    return ""


def _grid(container) -> EtdrsGrid | None:
    numbers = {_code(child): _number(child) for child in _children(container)
               if getattr(child, "ValueType", "") == "NUM"}
    if not any(code in numbers for code in SUBFIELD_CODES):
        return None
    return EtdrsGrid([numbers.get(code, NA_VALUE) for code in SUBFIELD_CODES],
                     numbers.get(CENTRE_POINT_CODE), numbers.get(TOTAL_VOLUME_CODE),
                     _eye(container))


def detect_etdrs(ds) -> list[EtdrsGrid]:
    """Each eye's grid in *ds*, right eye first; empty when there is none.

    Any container whose NUM items carry a subfield code counts, wherever it
    sits in the content tree, so a report that nests them differently than
    TID 2100 does is still read.
    """
    grids = []
    stack = [ds]
    seen = 0
    while stack and seen < 10000:       # a malformed tree cannot hang the load
        node = stack.pop()
        seen += 1
        grid = _grid(node) if node is not ds else None
        if grid is not None:
            grids.append(grid)
            continue
        stack.extend(reversed(_children(node)))
    order = {RIGHT: 0, LEFT: 1}
    return sorted(grids, key=lambda g: order.get(g.eye, 2))
