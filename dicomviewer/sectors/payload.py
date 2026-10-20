"""The (3F93,1023) sector payload: a JSON object, stored as LT text or UN bytes.

The one reader and writer of the payload, so that the detection heuristics and
the sector write-back cannot disagree about its format. Pure: no Qt.
"""

import json

from dicomviewer.core.values import NA_VALUE, _is_na


def decode_payload(raw):
    """The payload's JSON, whether the element holds text or bytes.

    Raises whatever ``json.loads`` raises on a payload that is not JSON.
    """
    as_bytes = isinstance(raw, (bytes, bytearray, memoryview))
    text = bytes(raw).decode() if as_bytes else raw
    # A conformant writer pads an odd-length UN/OB value with a NUL, which
    # json.loads rejects as "Extra data".
    return json.loads(text.rstrip("\x00 "))


def encode_payload(data, as_bytes: bool):
    """*data* as the element should hold it: bytes for UN, text for LT."""
    text = json.dumps(data)
    if not as_bytes:
        return text             # pydicom pads a text value to even length itself
    payload = text.encode()
    if len(payload) % 2:
        # It does not pad bytes, and DICOM values have even length. JSON
        # ignores trailing whitespace, so a space keeps the payload readable.
        payload += b" "
    return payload


def stored_sector_value(new_value, previous):
    """*new_value* as the payload should hold it, beside the value it replaces.

    The marker is stored as itself and a number as a JSON number, unless the
    device wrote this value as text, in which case the replacement is text too.
    """
    if _is_na(new_value):
        return NA_VALUE
    if isinstance(previous, str) and not _is_na(previous):
        return str(new_value)
    return new_value
