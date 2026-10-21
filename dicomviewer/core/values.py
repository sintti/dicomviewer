"""DICOM element value formatting and parsing.

Pure domain logic: no Qt, no widgets, no filesystem. Everything the tag tree
displays and the edit dialog writes back passes through here.
"""

import math
import re

from pydicom.multival import MultiValue
from pydicom.tag import Tag
from pydicom.valuerep import IS, DSfloat

MAX_VALUE_LENGTH = 200
BINARY_VRS = {"OB", "OW", "OD", "OF", "OL", "OV", "UN"}
NUMERIC_VRS = {"DS", "FL", "FD", "IS", "SL", "SS", "UL", "US", "SV", "UV"}
#: The numeric VRs written as text. Only these can carry the "n/a" marker: the
#: others are written as fixed-size binary numbers, which have no way to say it.
TEXT_NUMERIC_VRS = {"DS", "IS"}
NA_VALUE = "n/a"
#: Text VRs that hold a single value, in which a backslash is an ordinary
#: character (PS3.5 §6.2): a Windows path in an LT is one value, not three.
SINGLE_TEXT_VRS = {"LT", "ST", "UT", "UR"}

#: The longest DS and IS strings PS3.5 §6.2 allows.
_DS_MAX_LENGTH = 16
_IS_MAX_LENGTH = 12
_DS_PATTERN = re.compile(r"[+-]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][+-]?[0-9]+)?")
_IS_PATTERN = re.compile(r"[+-]?[0-9]+")
#: An AT value as the tree and the dialog show it, (gggg,eeee), or bare gggg,eeee.
_TAG_PATTERN = re.compile(r"\(?\s*([0-9A-Fa-f]{4})\s*,\s*([0-9A-Fa-f]{4})\s*\)?")

#: What each integer VR can store (PS3.5 §6.2). An entry outside it would be
#: accepted as an edit and then fail every save, so it is refused here.
_INT_RANGES = {
    "US": (0, 2**16 - 1), "SS": (-2**15, 2**15 - 1),
    "UL": (0, 2**32 - 1), "SL": (-2**31, 2**31 - 1),
    "UV": (0, 2**64 - 1), "SV": (-2**63, 2**63 - 1),
    "IS": (-2**31, 2**31 - 1),
}
#: Largest finite magnitude an FL (IEEE single precision) can store.
_FL_MAX = 3.4028234663852886e38


def _is_na(v) -> bool:
    """Check whether a value represents a DICOM 'not available' marker."""
    return isinstance(v, str) and v.strip().lower() == "n/a"


def _parse_sector_value(v):
    """Parse a sector value: returns float for numbers, NA_VALUE for n/a markers."""
    if _is_na(v):
        return NA_VALUE
    return _lenient_float(v)


def format_value(element) -> str:
    """Format a DICOM element value for display."""
    tag = element.tag

    if tag == (0x7FE0, 0x0010):
        try:
            size = len(element.value) if element.value else 0
        except Exception:
            size = 0
        return f"[Pixel Data: {size:,} bytes]"

    if element.VR in BINARY_VRS:
        try:
            size = len(element.value) if element.value else 0
        except Exception:
            size = 0
        return f"[Binary: {size:,} bytes]"

    if element.VR == "SQ":
        count = len(element.value) if element.value else 0
        return f"[Sequence: {count} item{'s' if count != 1 else ''}]"

    try:
        val = str(element.value)
    except Exception:
        val = "<unreadable>"

    if len(val) > MAX_VALUE_LENGTH:
        val = val[:MAX_VALUE_LENGTH] + "…"
    return val


def tag_str(tag) -> str:
    return f"({tag.group:04X},{tag.element:04X})"


def value_to_edit_str(value) -> str:
    """Format a DICOM element value for the edit field (backslash-separated for multi-value)."""
    if isinstance(value, MultiValue):
        return "\\".join(str(v) for v in value)
    return str(value) if value is not None else ""


def _lenient_float(v) -> float:
    """float() that also accepts ',' as a decimal separator (locale typo)."""
    if isinstance(v, str):
        return float(v.replace(",", "."))
    return float(v)


def _has_na(value) -> bool:
    """True if *value* is or contains an n/a marker."""
    if _is_na(value):
        return True
    if isinstance(value, (list, MultiValue)):
        return any(_is_na(v) for v in value)
    return False


def _set_element_value(element, value):
    """Assign *value* to a DICOM element, bypassing pydicom's strict
    numeric validation when the value is an n/a marker (devices use this
    for missing measurements in private tags)."""
    if element.VR in TEXT_NUMERIC_VRS and _has_na(value):
        element._value = value
    else:
        element.value = value


def _parse_number(part: str, vr: str):
    """One part of a numeric entry, refused unless *vr* can store it.

    Raises ValueError with a message the edit dialog shows as it stands.
    """
    if _is_na(part):
        if vr not in TEXT_NUMERIC_VRS:
            raise ValueError(
                f"{vr} is stored as a binary number, which cannot hold "
                f"'{NA_VALUE}'. Only DS and IS elements can.")
        return NA_VALUE
    if vr == "DS":
        return _parse_ds(part)
    if vr == "IS":
        if not _IS_PATTERN.fullmatch(part):
            raise ValueError(f"IS must be a whole number, not {part}.")
        if len(part) > _IS_MAX_LENGTH:
            raise ValueError(
                f"{part} is {len(part)} characters long; IS holds at most "
                f"{_IS_MAX_LENGTH}.")
    if vr in _INT_RANGES:
        number = int(part)
        low, high = _INT_RANGES[vr]
        if not low <= number <= high:
            raise ValueError(
                f"{number} is outside the range {vr} can store "
                f"({low} to {high}).")
        # IS is text: keep it as typed, so OK on an untouched "007" writes "007".
        return IS(part) if vr == "IS" else number
    # DICOM only permits '.' as the decimal separator; accept ',' as a typo.
    number = _lenient_float(part)
    if vr == "FL" and math.isfinite(number) and abs(number) > _FL_MAX:
        raise ValueError(f"{part} is too large for FL (at most ±{_FL_MAX:.7g}).")
    return number


def _parse_ds(part: str) -> DSfloat:
    """A DS part, kept as the text typed so that OK on an untouched value
    writes it back unchanged: through a float, ``1.10`` would become ``1.1``
    and a 16-character value could grow past the 16 DS allows."""
    # DICOM only permits '.' as the decimal separator; accept ',' as a typo.
    text = part.replace(",", ".")
    if not _DS_PATTERN.fullmatch(text) or not math.isfinite(float(text)):
        raise ValueError(f"DS must be a finite decimal number, not {part}.")
    if len(text) > _DS_MAX_LENGTH:
        raise ValueError(
            f"{part} is {len(text)} characters long; DS holds at most "
            f"{_DS_MAX_LENGTH}. Round it, or write it with an exponent.")
    return DSfloat(text)


def _parse_tag(part: str) -> Tag:
    """An AT part, in the (gggg,eeee) form the tree shows, or as 8 hex digits."""
    if match := _TAG_PATTERN.fullmatch(part):
        return Tag(int(match[1], 16), int(match[2], 16))
    if re.fullmatch(r"[0-9A-Fa-f]{8}", part):
        return Tag(int(part, 16))
    raise ValueError(
        f"{part} is not a tag. Write it as (gggg,eeee), for example (0010,0010).")


def parse_edit_str(text: str, vr: str):
    """Parse edited text back into an appropriate Python value for the given VR.

    A value the VR cannot store is refused here, while the dialog is still
    open, rather than accepted as an edit that then fails every save.
    """
    if vr in SINGLE_TEXT_VRS:
        # One value, backslashes included. Leading spaces are significant in
        # LT, ST and UT; UR permits neither leading nor trailing ones.
        return text.strip() if vr == "UR" else text.rstrip()
    parts = [p.strip() for p in text.split("\\")]
    if vr in NUMERIC_VRS:
        # Devices write "n/a" for a missing measurement into DS and IS tags;
        # _parse_number refuses it for the binary VRs, which cannot hold it.
        converted = [_parse_number(p, vr) for p in parts if p]
    elif vr == "AT":
        converted = [_parse_tag(p) for p in parts if p]
    else:
        converted = [p for p in parts]

    if not converted:
        return ""
    if len(converted) == 1:
        return converted[0]
    mv_type = str if any(_is_na(v) for v in converted) else type(converted[0])
    return MultiValue(mv_type, converted)
