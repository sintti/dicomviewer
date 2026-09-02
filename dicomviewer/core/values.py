"""DICOM element value formatting and parsing.

Pure domain logic: no Qt, no widgets, no filesystem. Everything the tag tree
displays and the edit dialog writes back passes through here.
"""

from pydicom.multival import MultiValue

MAX_VALUE_LENGTH = 200
BINARY_VRS = {"OB", "OW", "OD", "OF", "OL", "OV", "UN"}
NUMERIC_VRS = {"DS", "FL", "FD", "IS", "SL", "SS", "UL", "US", "SV", "UV"}
NA_VALUE = "n/a"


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
    if element.VR in NUMERIC_VRS and _has_na(value):
        element._value = value
    else:
        element.value = value


def parse_edit_str(text: str, vr: str):
    """Parse edited text back into an appropriate Python value for the given VR."""
    parts = [p.strip() for p in text.split("\\")]
    if vr in {"DS", "FL", "FD"}:
        # DICOM only permits '.' as the decimal separator; accept ',' as a typo.
        # Devices may use "n/a" for missing values in private tags.
        converted = [NA_VALUE if _is_na(p) else _lenient_float(p) for p in parts if p]
    elif vr in {"IS", "SL", "SS", "UL", "US", "SV", "UV"}:
        # Same "n/a" allowance as the float VRs above: devices write it into
        # private integer tags too, and rejecting it there was inconsistent.
        converted = [NA_VALUE if _is_na(p) else int(p) for p in parts if p]
    else:
        converted = [p for p in parts]

    if not converted:
        return ""
    if len(converted) == 1:
        return converted[0]
    mv_type = str if any(_is_na(v) for v in converted) else type(converted[0])
    return MultiValue(mv_type, converted)
