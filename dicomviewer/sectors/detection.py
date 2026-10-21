"""Auto-detection of Topcon sector data inside the private (3F93,101F)
sequence.

Pure inspection of a dataset: no Qt, no widget state, so the heuristics can
be exercised directly against a dataset fixture.
"""

from dataclasses import dataclass

from dicomviewer.core.values import is_na, parse_sector_value
from dicomviewer.sectors.payload import decode_payload
from dicomviewer.sectors.tags import ITEM_KIND, ITEM_LAYER, SECTOR_PAYLOAD, SECTOR_SEQUENCE
from dicomviewer.sectors.widgets import Macula6Widget

#: The RNFL-12 payload keys, clockwise from 12 o'clock.
RNFL_KEYS = [
    "12_S", "12_SN", "12_NS", "12_N", "12_NI", "12_IN",
    "12_I", "12_IT", "12_TI", "12_T", "12_TS", "12_ST",
]


@dataclass(frozen=True)
class SectorData:
    """One wheel's worth of sector values, and where in the dataset they live."""

    #: Sector values in wheel order: a float, or the n/a marker.
    values: list
    #: The payload's Total: a float, the n/a marker, or None when absent.
    total: float | str | None
    #: The caption shown under the wheel, e.g. ``RNFL  ·  Total: 95 µm``.
    description: str
    #: Index of the (3F93,101F) item the values were read from.
    item_index: int
    #: Payload key for each sector, in wheel order, for writing an edit back.
    json_keys: list[str]
    #: Display label for each sector, in wheel order.
    labels: list[str]


def _sector_values(item, keys: list[str]):
    """(values, total) from *item*'s payload, or None when it does not carry *keys*."""
    try:
        data = decode_payload(item[SECTOR_PAYLOAD].value)
    except Exception:
        return None
    if not all(k in data for k in keys):
        return None
    try:
        values = [parse_sector_value(data[k]) for k in keys]
        total_raw = data.get("Total")
        total = parse_sector_value(total_raw) if total_raw is not None else None
    except (ValueError, TypeError):
        return None
    return values, total


def _text(value) -> str:
    """An LO marker as text. A private element read without its dictionary
    comes back as UN bytes: str() of those is "b'TSNIT'", which never matched."""
    if isinstance(value, (bytes, bytearray)):
        value = bytes(value).decode("latin-1").rstrip("\x00")
    return str(value).strip()


def _caption(layer: str, total) -> str:
    if total is None:
        return layer
    if is_na(total):
        return f"{layer}  ·  Total: n/a"
    return f"{layer}  ·  Total: {total:.0f} µm"


def _sequence(ds):
    try:
        return ds[SECTOR_SEQUENCE].value or None
    except (KeyError, TypeError):
        return None


def detect_macula(ds) -> SectorData | None:
    """Find Macula6 sector values in (3F93,101F); item 2 is tried first."""
    seq = _sequence(ds)
    if seq is None:
        return None
    labels = list(Macula6Widget.LABELS)   # ["S","NS","NI","I","TI","TS"]
    for idx in [2] + [i for i in range(len(seq)) if i != 2]:
        if idx >= len(seq):
            continue
        item = seq[idx]
        found = _sector_values(item, labels)
        if found is None:
            continue
        values, total = found
        try:
            layer = _text(item[ITEM_LAYER].value)
        except (KeyError, TypeError):
            layer = "Macula6"
        return SectorData(values, total, _caption(layer, total), idx, labels, labels)
    return None


def detect_rnfl(ds) -> SectorData | None:
    """Find RNFL-12 sector values in the TSNIT/RNFL item of (3F93,101F)."""
    seq = _sequence(ds)
    if seq is None:
        return None
    labels = [k.replace("12_", "") for k in RNFL_KEYS]
    for idx in range(len(seq)):
        item = seq[idx]
        try:
            kind = _text(item[ITEM_KIND].value)
            layer = _text(item[ITEM_LAYER].value)
        except (KeyError, TypeError):
            continue
        if kind != "TSNIT" or layer != "RNFL":
            continue
        found = _sector_values(item, RNFL_KEYS)
        if found is None:
            continue
        values, total = found
        return SectorData(values, total, _caption("RNFL", total), idx,
                          list(RNFL_KEYS), labels)
    return None
