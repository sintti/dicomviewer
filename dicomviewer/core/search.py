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
from functools import lru_cache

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

_PIXEL_DATA_TAG = (0x7FE0, 0x0010)


#: Printable text: tab, ASCII from space to tilde, and every code point from
#: U+00A0 up but the surrogates and U+FFFE/U+FFFF -- C0/C1 controls, DEL and
#: newline are the gaps. Close to str.isprintable, as one compiled scan instead
#: of a Python step per character.
_TEXT_CHARS = "\t\x20-\x7e\u00a0-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff"


@lru_cache(maxsize=8)
def _text_run(min_run: int) -> re.Pattern:
    return re.compile(f"[{_TEXT_CHARS}]{{{min_run},}}")


#: The same for content that is not text as a whole: printable ASCII only.
_ASCII_RUN = re.compile(rb"[\t\x20-\x7e]{%d,}" % MIN_PRINTABLE_RUN)


def printable_runs(text: str, min_run: int = MIN_PRINTABLE_RUN) -> str:
    """Runs of at least *min_run* printable characters, one per line.

    The heuristic the `strings` utility uses, and for the same reason: text
    embedded in binary content is worth finding, and the bytes around it are
    not. Runs are newline-joined rather than concatenated so that a query
    cannot match across the gap between two of them, which would be a match on
    text that is not adjacent in the data.
    """
    return "\n".join(_text_run(min_run).findall(text))


def _text_from_bytes(raw: bytes) -> str:
    """A best-effort text reading of binary content, or "" when not worth one."""
    if not raw or len(raw) > DECODE_LIMIT:
        return ""

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        # Not text as a whole, so read it the way strings(1) does: the runs of
        # printable ASCII. Decoding it as latin-1 instead turned every byte
        # from 0xA0 up into a printable letter, so random binary came out as
        # long runs of mojibake that matched short queries by coincidence.
        runs = _ASCII_RUN.findall(raw)
        return "\n".join(run.decode("ascii") for run in runs)[:MAX_SEARCH_LENGTH]

    return printable_runs(text)[:MAX_SEARCH_LENGTH]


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
