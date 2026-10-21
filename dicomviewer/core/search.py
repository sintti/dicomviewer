"""Search text extraction: what a tag row is matched against.

Pure domain logic: no Qt, no widgets, no filesystem.

This is deliberately *not* what the tag tree displays. ``format_value`` caps a
value at ``MAX_VALUE_LENGTH`` and renders binary and sequence elements as a
byte-count caption. Both are right for a four-column row and wrong for a
search, because a filter matching only the displayed text has two blind spots:

* a value longer than the display cap cannot be found past the cap;
* nothing inside a binary or UN element can be found at all -- and a private UN
  block is exactly where a vendor puts the identifiers someone goes looking for.

What is returned here is the full value, plus a ``strings(1)``-style reading of
binary content, for the filter to match against alongside the four columns.
"""

import re

#: Longest search text kept for one element. Values are already in memory as
#: part of the dataset, so this caps the *duplication*, not the dataset.
MAX_SEARCH_LENGTH = 64 * 1024

#: Binary values above this are not read at all. A private blob of a few
#: kilobytes is worth searching; a multi-megabyte one costs more to scan on
#: every keystroke than the match is worth.
DECODE_LIMIT = 64 * 1024

#: Shortest printable run kept from binary content. Below this, arbitrary bytes
#: decode into incidental fragments that match short queries by coincidence.
MIN_PRINTABLE_RUN = 4

#: Share of a binary value's bytes that must be printable single-byte text for
#: it to be read as such (latin-1) rather than as binary. Random bytes score
#: about three quarters, so this keeps the fallback to values that are text.
TEXT_FRACTION = 0.9

_PIXEL_DATA_TAG = (0x7FE0, 0x0010)

# What ends a run: control characters (tab aside) and lone surrogates. Every
# other character is kept. Matched by one character class, so the scan runs
# in C rather than character by character in Python.
_NOT_PRINTABLE = "\\x00-\\x08\\x0a-\\x1f\\x7f-\\x9f\\ud800-\\udfff"
_TEXT_RUNS = re.compile("[^%s]{%d,}" % (_NOT_PRINTABLE, MIN_PRINTABLE_RUN))

# Binary that is not text: printable ASCII only. Any other byte is a code
# point only by accident, and counting it made most random bytes "text".
_ASCII_RUNS = re.compile(rb"[\t\x20-\x7e]{%d,}" % MIN_PRINTABLE_RUN)

# Single-byte text that is not UTF-8: printable latin-1, upper half included.
_LATIN1_PRINTABLE = rb"\t\x20-\x7e\xa0-\xff"
_LATIN1_RUNS = re.compile(rb"[%s]{%d,}" % (_LATIN1_PRINTABLE, MIN_PRINTABLE_RUN))
_LATIN1_TEXT_BYTES = bytes(b for b in range(256)
                           if re.match(rb"[%s\n\r]" % _LATIN1_PRINTABLE, bytes([b])))


def printable_runs(text: str, min_run: int = MIN_PRINTABLE_RUN) -> str:
    """Runs of at least *min_run* printable characters, one per line.

    The heuristic the `strings` utility uses, and for the same reason: text
    embedded in binary content is worth finding, and the bytes around it are
    not. Runs are newline-joined rather than concatenated so that a query
    cannot match across the gap between two of them, which would be a match on
    text that is not adjacent in the data.
    """
    pattern = (_TEXT_RUNS if min_run == MIN_PRINTABLE_RUN
               else re.compile("[^%s]{%d,}" % (_NOT_PRINTABLE, min_run)))
    return "\n".join(pattern.findall(text))


def _is_single_byte_text(raw: bytes) -> bool:
    """True when nearly every byte of *raw* is printable latin-1 text.

    Trailing NUL and space padding is not counted either way.
    """
    body = raw.rstrip(b"\x00 ")
    if not body:
        return False
    other = len(body.translate(None, _LATIN1_TEXT_BYTES))
    return other <= (1 - TEXT_FRACTION) * len(body)


def _text_from_bytes(raw: bytes) -> str:
    """A best-effort text reading of binary content, or "" when not worth one.

    Content that is valid UTF-8 (ASCII included) is read as such. A value
    that is not, but is nearly all printable single-byte text -- a private
    text element in ISO_IR 100 read as UN, say -- is read as latin-1. Anything
    else is binary, and only its printable ASCII runs are kept. Reading all
    binary as latin-1, as this used to, made three bytes in four printable:
    a blob became mostly runs of noise, which short queries matched by
    coincidence.
    """
    if not raw or len(raw) > DECODE_LIMIT:
        return ""

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        pass
    else:
        return printable_runs(text)[:MAX_SEARCH_LENGTH]

    if _is_single_byte_text(raw):
        runs = _LATIN1_RUNS.findall(raw)
        return "\n".join(run.decode("latin-1") for run in runs)[:MAX_SEARCH_LENGTH]

    runs = _ASCII_RUNS.findall(raw)
    return "\n".join(run.decode("ascii") for run in runs)[:MAX_SEARCH_LENGTH]


def search_text(element) -> str:
    """The searchable text of *element*'s value.

    Returns "" when the element has nothing worth searching -- pixel data, a
    sequence, an empty or oversized binary value, or a value that raises on
    access. Never raises: an element the filter cannot read must cost that row
    its match, not cost the tree its filter.
    """
    try:
        if element.tag == _PIXEL_DATA_TAG:
            # Megabytes of pixels, and not something anyone substring-searches.
            return ""
    except Exception:
        return ""

    try:
        # Each sequence item's elements are rows of their own, and are searched
        # as themselves.
        if element.VR == "SQ":
            return ""
    except Exception:
        pass

    try:
        value = element.value
    except Exception:
        return ""

    if value is None:
        return ""

    # Tested on the value rather than the VR: finding S3, a binary element can
    # hold a str after an edit, and a str is searched as one whatever its VR.
    if isinstance(value, (bytes, bytearray, memoryview)):
        return _text_from_bytes(bytes(value))

    try:
        return str(value)[:MAX_SEARCH_LENGTH]
    except Exception:
        return ""
