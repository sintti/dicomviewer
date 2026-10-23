"""An element's value as bytes: what the Bytes tab shows (D3, SRS-076).

The bytes are the ones stored in the file wherever they can be: read from the
file at the element's offset while the file on disk is the one that was
opened and the element has not been edited since; taken from the value
itself where the value is its bytes (the binary VRs, Pixel Data, an element
that could not be decoded); otherwise the value as it would now be written,
which the Bytes tab says.

Nothing here changes a dataset, and Pixel Data is never decoded.
"""

from __future__ import annotations

import os
import struct
from dataclasses import dataclass, field

from pydicom.charset import convert_encodings
from pydicom.datadict import dictionary_VR, keyword_for_tag
from pydicom.dataelem import DataElement, RawDataElement
from pydicom.filebase import DicomBytesIO
from pydicom.filewriter import write_data_element
from pydicom.tag import Tag

from dicomviewer.core.private_dict import private_entry
from dicomviewer.core.values import BINARY_VRS, tag_str

PIXEL_DATA = 0x7FE00010
UNDEFINED = 0xFFFFFFFF
#: The VRs whose explicit-VR header has a 4-byte length after two reserved bytes.
LONG_VRS = {"OB", "OD", "OF", "OL", "OV", "OW", "SQ", "SV", "UC", "UN", "UR", "UT", "UV"}
#: Item and delimiter tags, as read in either byte order.
ITEM, ITEM_END, SEQUENCE_END = 0xFFFEE000, 0xFFFEE00D, 0xFFFEE0DD

#: Where the bytes came from.
FROM_FILE, FROM_VALUE, ENCODED = "file", "value", "encoded"

#: How Numbers reads the bytes: (struct code, size), per VR.
NUMBER_VRS = {"US": ("H", 2), "SS": ("h", 2), "UL": ("I", 4), "SL": ("i", 4),
              "FL": ("f", 4), "FD": ("d", 8)}
#: The character sets Text offers after the declared one: (name, codec).
TEXT_CHARSETS = (("ASCII", "ascii"), ("Latin-1", "latin-1"), ("UTF-8", "utf-8"))
#: Shown for a byte or character that has no printable reading.
DOT = "·"


@dataclass
class StoredFile:
    """The file a dataset was read from, as it was when it was read."""

    path: str
    size: int
    mtime_ns: int

    @classmethod
    def of(cls, path: str) -> StoredFile | None:
        try:
            stat = os.stat(path)
        except OSError:
            return None
        return cls(path, stat.st_size, stat.st_mtime_ns)

    def unchanged(self) -> bool:
        """Whether the file on disk is still the one that was read."""
        now = StoredFile.of(self.path)
        return now is not None and (now.size, now.mtime_ns) == (self.size, self.mtime_ns)


@dataclass
class ElementBytes:
    """One element's value as bytes, and what is known about how it was stored."""

    tag: int
    #: "PixelData"; a private element's dictionary name; or "".
    name: str
    #: The VR in the file; "" where the file does not say (implicit VR).
    stored_vr: str
    #: The data dictionary's VR, or "".
    dictionary_vr: str
    #: The length the header gives; None for undefined length.
    declared: int | None
    #: The bytes there are: fewer than declared when the file ends early.
    data: bytes
    #: Where the value starts in the file, when that is known.
    offset: int | None
    little_endian: bool
    #: The declared Specific Character Set ("" for none), and Python's codecs.
    charset_label: str = ""
    codecs: list[str] = field(default_factory=lambda: ["ascii"])
    source: str = FROM_FILE
    #: For encapsulated Pixel Data: the Basic Offset Table, then each fragment.
    fragments: list[bytes] | None = None

    @property
    def present(self) -> int:
        return len(self.data)

    @property
    def difference(self) -> int:
        """Present less declared: negative when bytes are missing."""
        return 0 if self.declared is None else self.present - self.declared

    @property
    def number(self) -> str:
        return tag_str(Tag(self.tag))

    @property
    def file_name(self) -> str:
        """The name Save bytes… suggests: ``3F931022.bin``."""
        return f"{self.tag:08X}.bin"


# ── Finding an element ─────────────────────────────────────────────────────────

def dataset_at(dataset, path) -> object | None:
    """The dataset an element *path* (``((seq tag, index), ..., tag)``) is in."""
    current = dataset
    for tag, index in path[:-1]:
        try:
            current = current[tag].value[index]
        except Exception:
            return None
    return current


def element_at(dataset, tag: int):
    """The element *tag* of *dataset*, decoded if it can be; else as read."""
    try:
        return dataset[tag]
    except Exception:
        try:
            return dataset.get_item(tag)
        except Exception:
            return None


def opens_bytes(element) -> bool:
    """Whether a double-click on *element* opens the Bytes tab: a binary or UN
    value, Pixel Data, or an element that could not be decoded."""
    if element is None or isinstance(element, RawDataElement):
        return True
    return int(element.tag) == PIXEL_DATA or element.VR in BINARY_VRS


def is_sequence(element) -> bool:
    return isinstance(element, DataElement) and element.VR == "SQ"


# ── Reading the bytes ──────────────────────────────────────────────────────────

def _encoding(dataset, tag: int) -> tuple[bool, bool]:
    """(implicit VR, little endian) for *tag* in *dataset*'s file."""
    if Tag(tag).group == 2:
        return False, True
    encoding = getattr(dataset, "original_encoding", (None, None))
    implicit, little = encoding if encoding else (None, None)
    if implicit is None:
        implicit, little = dataset.is_implicit_VR, dataset.is_little_endian
    return bool(implicit), True if little is None else bool(little)


def _charset(dataset) -> tuple[str, list[str]]:
    try:
        value = dataset.get("SpecificCharacterSet")
    except Exception:
        value = None
    if not value:
        return "", ["ascii"]
    names = list(value) if isinstance(value, list | tuple) else [value]
    try:
        codecs = convert_encodings(names)
    except Exception:
        codecs = ["latin-1"]
    return "\\".join(str(n) for n in names), list(codecs)


def _read_header(handle, tell: int, tag: int, implicit: bool, little: bool):
    """(stored VR, declared length) from the header before offset *tell*;
    None when the header there does not name *tag*."""
    start = max(tell - 12, 0)
    handle.seek(start)
    head = handle.read(tell - start)
    order = "<" if little else ">"

    def tag_at(at: int) -> int | None:
        if at < 0 or at + 4 > len(head):
            return None
        group, element = struct.unpack(order + "HH", head[at:at + 4])
        return (group << 16) | element

    n = len(head)
    if implicit:
        if n >= 8 and tag_at(n - 8) == tag:
            return "", struct.unpack(order + "I", head[n - 4:])[0]
        return None
    if n >= 12 and tag_at(n - 12) == tag and head[n - 6:n - 4] == b"\0\0":
        vr = head[n - 8:n - 6].decode("ascii", "replace")
        if vr in LONG_VRS:
            return vr, struct.unpack(order + "I", head[n - 4:])[0]
    if n >= 8 and tag_at(n - 8) == tag:
        return (head[n - 4:n - 2].decode("ascii", "replace"),
                struct.unpack(order + "H", head[n - 2:])[0])
    return None


def _encoded_value(element, implicit: bool, little: bool, codecs) -> bytes:
    """*element*'s value as it would now be written."""
    buffer = DicomBytesIO()
    buffer.is_implicit_VR = implicit
    buffer.is_little_endian = little
    write_data_element(buffer, element, codecs)
    raw = buffer.getvalue()
    long_header = not implicit and element.VR in LONG_VRS
    header = 8 if implicit or not long_header else 12
    return raw[header:]


def element_bytes(dataset, element, stored: StoredFile | None = None,
                  top=None) -> ElementBytes:
    """*element* of *dataset*, as bytes.

    *stored* is the file the dataset was read from, or None when its offsets
    no longer describe it (an edit, a save). *top* is the file's own dataset,
    whose transfer syntax and character set a nested one shares.
    """
    top = top if top is not None else dataset
    tag = int(element.tag)
    implicit, little = _encoding(top, tag)
    label, codecs = _charset(dataset if "SpecificCharacterSet" in dataset else top)
    try:
        dictionary = dictionary_VR(tag)
    except KeyError:
        dictionary = ""
    name = keyword_for_tag(tag)
    if not name:
        entry = private_entry(dataset, tag) if Tag(tag).is_private else None
        name = entry.name if entry is not None else ""
    found = ElementBytes(tag, name, "", dictionary, None, b"", None, little, label, codecs)

    if isinstance(element, RawDataElement):
        # Could not be decoded: the bytes as read are all there is.
        found.stored_vr = element.VR or ""
        found.declared = None if element.length == UNDEFINED else element.length
        found.data = bytes(element.value or b"")
        found.offset = element.value_tell
        found.source = FROM_VALUE
        return found

    tell = getattr(element, "file_tell", None)
    header = None
    if stored is not None and tell is not None and stored.unchanged():
        try:
            with open(stored.path, "rb") as handle:
                header = _read_header(handle, tell, tag, implicit, little)
                if header is not None and header[1] != UNDEFINED and not _value_is_bytes(element):
                    handle.seek(tell)
                    found.data = handle.read(header[1])
        except OSError:
            header = None
    if header is not None:
        found.stored_vr = header[0]
        found.declared = None if header[1] == UNDEFINED else header[1]
        found.offset = tell
        if _value_is_bytes(element) or header[1] == UNDEFINED:
            found.data = bytes(element.value or b"")
            found.source = FROM_VALUE if header[1] == UNDEFINED else FROM_FILE
        else:
            found.source = FROM_FILE
    elif _value_is_bytes(element):
        found.stored_vr = "" if implicit else element.VR
        found.data = bytes(element.value or b"")
        found.declared = None if element.is_undefined_length else len(found.data)
        found.source = FROM_VALUE
    else:
        found.stored_vr = "" if implicit else element.VR
        found.data = _encoded_value(element, implicit, little, codecs)
        found.declared = len(found.data)
        found.source = ENCODED
    if tag == PIXEL_DATA and found.declared is None:
        found.fragments = fragments(found.data, little)
    return found


def _value_is_bytes(element) -> bool:
    """Whether the value held is the bytes as stored (no reading of them)."""
    return (int(element.tag) == PIXEL_DATA or element.VR in BINARY_VRS) and \
        isinstance(element.value, bytes | bytearray)


def fragments(data: bytes, little: bool = True) -> list[bytes]:
    """The items of an encapsulated value: the Basic Offset Table, then each
    fragment. A last item cut short keeps what there is of it."""
    order = "<" if little else ">"
    items = []
    at = 0
    while at + 8 <= len(data):
        group, element, length = struct.unpack(order + "HHI", data[at:at + 8])
        tag = (group << 16) | element
        if tag == SEQUENCE_END:
            break
        if tag != ITEM:
            break
        items.append(data[at + 8:at + 8 + length])
        at += 8 + length
    return items


# ── Readings ───────────────────────────────────────────────────────────────────

def printable(byte: int) -> str:
    return chr(byte) if 0x20 <= byte < 0x7F else DOT


def hex_text(data: bytes) -> str:
    """Space-separated hex, as Copy gives it in Hex."""
    return data.hex(" ").upper()


def decoded_text(data: bytes, codecs) -> str:
    """*data* read in *codecs* (the first that can), control characters as
    ``·``; bytes no codec can read as U+FFFD."""
    codecs = list(codecs) or ["ascii"]
    text = None
    for codec in codecs:
        try:
            text = data.decode(codec)
            break
        except (UnicodeDecodeError, LookupError):
            continue
    if text is None:
        text = data.decode(codecs[0] if _known(codecs[0]) else "latin-1", "replace")
    return "".join(DOT if (ord(c) < 0x20 or 0x7F <= ord(c) < 0xA0) else c for c in text)


def _known(codec: str) -> bool:
    try:
        "".encode(codec)
    except LookupError:
        return False
    return True


def single_byte(codecs) -> bool:
    """Whether a character is one byte in *codecs*, so a text position is a
    byte position."""
    codec = (list(codecs) or ["ascii"])[0]
    try:
        return len("é".encode(codec, "replace")) == 1 and len(codecs) == 1
    except LookupError:
        return False


def numbers(data: bytes, vr: str, little: bool) -> list:
    """*data* read as a run of *vr* numbers; a last part too short for one is
    left out (``leftover`` says how many bytes)."""
    code, size = NUMBER_VRS[vr]
    whole = len(data) - len(data) % size
    order = "<" if little else ">"
    return [v[0] for v in struct.iter_unpack(order + code, data[:whole])]


def leftover(data: bytes, vr: str) -> int:
    return len(data) % NUMBER_VRS[vr][1]


def number_text(value) -> str:
    return f"{value:.9g}" if isinstance(value, float) else str(value)


def count(n: int) -> str:
    """1 018: a byte count, thousands apart by a space (the design's)."""
    return f"{n:,}".replace(",", " ")


def length_words(found: ElementBytes) -> str:
    """The present length, and how it differs from the declared one."""
    text = f"{count(found.present)} byte{'' if found.present == 1 else 's'}"
    difference = found.difference
    if difference < 0:
        text += f", {count(-difference)} short"
    elif difference > 0:
        text += f", {count(difference)} more than declared"
    return text


def parse_offset(text: str) -> int | None:
    """An offset typed as hex (``0x40``, ``40h``, or with a hex letter) or
    decimal; None if it is neither."""
    text = text.strip().lower().replace("_", "")
    if not text:
        return None
    try:
        if text.startswith("0x"):
            return int(text[2:], 16)
        if text.endswith("h"):
            return int(text[:-1], 16)
        if any(c in "abcdef" for c in text):
            return int(text, 16)
        return int(text, 10)
    except ValueError:
        return None
