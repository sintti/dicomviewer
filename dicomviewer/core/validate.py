"""Check a dataset against the fixed rule catalogue of SRS-046.

Pure domain logic: no Qt, no widgets, no filesystem. The rules follow from
the file's own declarations (its transfer syntax, its pixel description, its
VRs) and from pydicom's data dictionary, so every one of them holds for every
SOP class. The required-element rules per SOP class are not here; they are
SRS-046's next revision.

Three constraints shape the code:

* **The dataset is never changed.** Elements still in the raw form the reader
  left them in are converted into a copy, never written back, so the tag tree
  sees exactly what it would have seen without validation (AC-046-9).
* **VRs are read as stored.** pydicom replaces a stored ``UN`` with the
  dictionary VR the first time an element is converted, and the tag tree
  converts every element. The first run, made before the tree is filled,
  records which elements were stored as ``UN``; later runs, after an edit,
  are handed that record (AC-046-6).
* **No value reaches the log.** A finding's message may quote a value, for
  the panel; the log and the diagnostics report get rule IDs, severities,
  locations and counts only (AC-046-16, AC-046-17).
"""

from __future__ import annotations

import calendar
import logging
import re
from collections import Counter
from dataclasses import dataclass, field

from pydicom.datadict import dictionary_VM, dictionary_VR, tag_for_keyword
from pydicom.dataelem import RawDataElement
from pydicom.multival import MultiValue
from pydicom.tag import Tag
from pydicom.uid import UID, UID_dictionary

from dicomviewer.core.values import MAX_VALUE_LENGTH, SINGLE_TEXT_VRS, tag_str

try:                                    # pydicom 3
    from pydicom.dataelem import convert_raw_data_element as _convert_raw
except ImportError:                     # pydicom 2.4
    from pydicom.dataelem import DataElement_from_raw

    def _convert_raw(raw, encoding=None, ds=None):
        return DataElement_from_raw(raw, encoding, ds)

# Already under the application's logger tree, as get_logger would make it.
log = logging.getLogger(__name__)

ERROR = "Error"
WARNING = "Warning"
#: Where a finding about the file as a whole is located.
FILE = "File"

#: The catalogue: rule ID, what it checks, its severity. PIX-04 is an error
#: when the pixel data is short and a warning when it is long; it is listed
#: by its worse case. Rule IDs are never renumbered or reused.
RULES: tuple[tuple[str, str, str], ...] = (
    ("META-01", "128-byte preamble followed by DICM", WARNING),
    ("META-02", "File Meta Information group and its required elements", ERROR),
    ("META-03", "Media Storage SOP Class UID equals SOP Class UID", ERROR),
    ("META-04", "Media Storage SOP Instance UID equals SOP Instance UID", ERROR),
    ("META-05", "Transfer Syntax UID is a registered transfer syntax", WARNING),
    ("META-06", "Encoding agrees with the declared transfer syntax", ERROR),
    ("DEC-01", "Every element can be decoded", ERROR),
    ("VAL-DA", "DA values are YYYYMMDD and a real date", ERROR),
    ("VAL-TM", "TM values are HHMMSS.FFFFFF, each part in range", ERROR),
    ("VAL-DT", "DT values are YYYYMMDDHHMMSS.FFFFFF&ZZXX, each part in range", ERROR),
    ("VAL-UI", "UI values are dotted digits with no leading zero", ERROR),
    ("VAL-IS", "IS values are 32-bit signed integers", ERROR),
    ("VAL-DS", "DS values are decimal numbers", ERROR),
    ("VAL-LEN", "Values are within their VR's maximum length", ERROR),
    ("VR-01", "Stored VR is one the dictionary allows", WARNING),
    ("VR-02", "A public element with a known VR is not stored as UN", WARNING),
    ("VM-01", "Value multiplicity is within the dictionary's", WARNING),
    ("PRIV-01", "Private elements have their Private Creator", WARNING),
    ("PIX-01", "Pixel Data comes with its pixel description", ERROR),
    ("PIX-02", "The pixel description is self-consistent", ERROR),
    ("PIX-03", "Pixel Data is encapsulated exactly under an encapsulated syntax", ERROR),
    ("PIX-04", "Pixel Data has the length the pixel description gives", ERROR),
)
RULE_IDS = tuple(rule for rule, _, _ in RULES)
#: Said wherever an empty result is reported: nothing here establishes that
#: a file is conformant (SRS-046 rationale).
NOT_CHECKED = "the required elements of the file's SOP class"

#: Longest diagnostics section, in finding lines (AC-046-17).
REPORT_LINES = 40

#: An element's location: each enclosing sequence tag with its item index,
#: then the element's tag. ((seq, index), ..., tag).
Path = tuple


@dataclass(frozen=True)
class Finding:
    """One rule violation."""

    rule: str
    severity: str
    #: As shown: ``File``, ``(0008,0020)`` or ``(0040,A730)[2] > (0008,0100)``.
    location: str
    #: May quote the offending value, truncated: for the panel, never the log.
    message: str
    #: The element to jump to, or None for a file-level finding or an element
    #: found missing (AC-046-14).
    path: Path | None = None


@dataclass
class ValidationResult:
    """What one run found, and what it could not finish."""

    findings: list[Finding] = field(default_factory=list)
    #: Checks that raised and so could not be completed (AC-046-8).
    incomplete: int = 0
    #: Paths of the elements stored as UN, for the next run to be handed.
    stored_un: frozenset = frozenset()
    #: The encoding the data was read in, (implicit VR, little endian), or
    #: None when nothing was read from a file.
    encoding: tuple | None = None

    @property
    def rules_checked(self) -> int:
        return len(RULES)

    @property
    def errors(self) -> int:
        return sum(f.severity == ERROR for f in self.findings)

    @property
    def warnings(self) -> int:
        return sum(f.severity == WARNING for f in self.findings)

    def per_rule(self) -> dict[str, int]:
        counts = Counter(f.rule for f in self.findings)
        return {rule: counts[rule] for rule in RULE_IDS if counts[rule]}

    def summary(self) -> str:
        """Counts only, safe for the log: never a value or a message."""
        text = f"{self.errors} errors, {self.warnings} warnings"
        rules = self.per_rule()
        if rules:
            text += " (" + ", ".join(f"{r} {n}" for r, n in rules.items()) + ")"
        if self.incomplete:
            text += f"; {self.incomplete} checks could not be completed"
        return text

    def report_lines(self, limit: int = REPORT_LINES) -> list[str]:
        """The diagnostics section: severity, rule and location of each finding."""
        if not self.findings:
            lines = [f"No findings from {self.rules_checked} rules "
                     f"(not checked: {NOT_CHECKED})."]
        else:
            lines = [f"{self.summary()} from {self.rules_checked} rules:"]
            lines += [f"{f.severity} {f.rule} {f.location}"
                      for f in self.findings[:limit]]
            if len(self.findings) > limit:
                lines.append(f"… {len(self.findings) - limit} more not listed")
        if self.incomplete and not self.findings:
            lines.append(f"{self.incomplete} checks could not be completed.")
        return lines


def validate(ds, previous: ValidationResult | None = None) -> ValidationResult:
    """Check *ds* against the catalogue; *ds* is left exactly as it was.

    *previous* is an earlier run's result for the same dataset. What a file
    stored, as opposed to what pydicom made of it, can only be read before
    anything converts the elements: which were stored as UN, and the encoding
    the data actually uses. A first run records both; a later run, after an
    edit, takes them from *previous*.
    """
    run = _Run(ds, previous)
    run.check()
    return run.result


def location_text(path: Path | None) -> str:
    if not path:
        return FILE
    parts = [f"{tag_str(Tag(seq))}[{index}]" for seq, index in path[:-1]]
    return " > ".join(parts + [tag_str(Tag(path[-1]))])


# ── the run ───────────────────────────────────────────────────────────────────

#: Text VRs whose characters are all in the default repertoire: their bytes
#: are checked as stored rather than as pydicom converted them.
_ASCII_VRS = {"AE", "AS", "CS", "DA", "DS", "DT", "IS", "TM", "UI"}
_TEXT_VRS = _ASCII_VRS | {"LO", "LT", "PN", "SH", "ST", "UC", "UR", "UT"}
#: Maximum lengths, PS3.5 Table 6.2-1, in characters. PN is per component group.
_MAX_LENGTH = {"AE": 16, "AS": 4, "CS": 16, "DA": 8, "DS": 16, "DT": 26,
               "IS": 12, "LO": 64, "LT": 10240, "PN": 64, "SH": 16, "ST": 1024,
               "TM": 14, "UI": 64}
_BINARY_VRS = {"OB", "OD", "OF", "OL", "OV", "OW", "UN"}

_TM = re.compile(r"(\d{2})(?:(\d{2})(?:(\d{2})(?:\.(\d{1,6}))?)?)?")
_DT = re.compile(r"(\d{4})(?:(\d{2})(?:(\d{2})(?:(\d{2})(?:(\d{2})(?:(\d{2})"
                 r"(?:\.\d{1,6})?)?)?)?)?)?(?:([+-])(\d{2})(\d{2}))?")
_UI = re.compile(r"(0|[1-9]\d*)(\.(0|[1-9]\d*))*")
_IS = re.compile(r" *[+-]?\d+ *")
_DS = re.compile(r" *[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)? *")

_META_REQUIRED = (0x00020001, 0x00020002, 0x00020003, 0x00020010, 0x00020012)
_PIXEL_DATA = Tag(0x7FE0, 0x0010)
_PIXEL_DESCRIPTION = ("Rows", "Columns", "BitsAllocated", "BitsStored", "HighBit",
                      "PixelRepresentation", "SamplesPerPixel",
                      "PhotometricInterpretation")
_ONE_SAMPLE = {"MONOCHROME1", "MONOCHROME2", "PALETTE COLOR"}
_UNDEFINED = 0xFFFFFFFF


@dataclass
class _Element:
    """One element as stored, and as converted for the rules."""

    tag: Tag
    path: Path
    #: The VR the file stored, or None when it does not say (implicit VR).
    stored_vr: str | None
    #: The VR the rules read the value by.
    vr: str
    #: The converted element, or None if conversion failed or was not needed.
    elem: object
    #: Stored length in bytes, or None when unknown.
    length: int | None
    undefined_length: bool
    #: The values as text, or None for a binary or sequence element.
    texts: list[str] | None
    error: Exception | None = None
    #: Bytes of the value actually in memory, or None when the reader
    #: deferred it. Short of *length* when the file ends early.
    present: int | None = None


class _Run:
    def __init__(self, ds, previous):
        self.ds = ds
        self.result = ValidationResult()
        self._given_un = previous.stored_un if previous is not None else None
        self._found_un: set = set()
        self.encoding = (previous.encoding if previous is not None
                         else _read_encoding(ds))
        self.result.encoding = self.encoding
        meta = getattr(ds, "file_meta", None)
        self.meta = meta if meta is not None and len(meta) else None
        self.ts = self._declared_ts()
        #: Item paths whose pixel description PIX-01 or PIX-02 found wanting.
        self._pix_failed: set = set()
        self._top_pixel_data = None

    # ── helpers ──────────────────────────────────────────────────────────────

    def add(self, rule, severity, path, message, jump=True, location=None):
        self.result.findings.append(Finding(
            rule, severity, location or location_text(path), message,
            path if jump and path else None))

    def _guarded(self, rule, tag, check, *args):
        """Run one rule; one that raises is logged and counted, never fatal."""
        try:
            return check(*args)
        except Exception as e:          # noqa: BLE001 - AC-046-8
            self.result.incomplete += 1
            log.warning("Validation rule %s could not check %s: %s",
                        rule, tag_str(Tag(tag)), type(e).__name__)
            return None

    def _declared_ts(self):
        if self.meta is None:
            return None
        raw = self.meta._dict.get(Tag(0x00020010))
        try:
            value = raw.value if not isinstance(raw, RawDataElement) else \
                _convert_raw(raw).value
        except Exception:               # noqa: BLE001 - DEC-01 reports it
            return None
        text = str(value or "").strip("\0 ")
        return UID(text) if text else None

    def _registered_ts(self) -> bool:
        entry = UID_dictionary.get(str(self.ts)) if self.ts else None
        return bool(entry) and entry[1] == "Transfer Syntax"

    # ── whole file ───────────────────────────────────────────────────────────

    def check(self):
        ds = self.ds
        if hasattr(ds, "preamble") and ds.preamble is None:
            self.add("META-01", WARNING, None,
                     "The file has no 128-byte preamble and DICM prefix.")
        self._check_meta()
        if self.meta is not None:
            self._walk(self.meta, ())
        self._walk(ds, ())
        top = self._top_pixel_data
        if top is not None:
            self._check_pixel_encoding(*top)
        self.result.stored_un = frozenset(
            self._given_un if self._given_un is not None else self._found_un)

    def _check_meta(self):
        if self.meta is None:
            self.add("META-02", ERROR, None,
                     "The File Meta Information group (0002,xxxx) is absent.")
            return
        for tag in _META_REQUIRED:
            if Tag(tag) not in self.meta._dict:
                self.add("META-02", ERROR, (tag,),
                         f"File meta element {tag_str(Tag(tag))} is absent.",
                         jump=False)
        for meta_tag, ds_tag, rule in ((0x00020002, 0x00080016, "META-03"),
                                       (0x00020003, 0x00080018, "META-04")):
            self._guarded(rule, meta_tag, self._check_meta_pair, meta_tag, ds_tag, rule)
        if self.ts is not None and not self._registered_ts():
            self.add("META-05", WARNING, (0x00020010,),
                     f"Transfer syntax {_quote(self.ts)} is not registered.")
        self._guarded("META-06", 0x00020010, self._check_encoding)

    def _check_meta_pair(self, meta_tag, ds_tag, rule):
        a = _uid_value(self.meta, meta_tag)
        b = _uid_value(self.ds, ds_tag)
        if a is not None and b is not None and a != b:
            self.add(rule, ERROR, (meta_tag,),
                     f"{tag_str(Tag(meta_tag))} is {_quote(a)} but "
                     f"{tag_str(Tag(ds_tag))} is {_quote(b)}.")

    def _check_encoding(self):
        if self.ts is None or not self._registered_ts() or self.encoding is None:
            return                      # nothing declared, or nothing read
        implicit, little = self.encoding
        declared = (self.ts.is_implicit_VR, self.ts.is_little_endian)
        if (implicit, little) != declared:
            def name(i, le):
                return (f"{'implicit' if i else 'explicit'} VR "
                        f"{'little' if le else 'big'} endian")
            self.add("META-06", ERROR, (0x00020010,),
                     f"Declared {name(*declared)}, but the dataset is "
                     f"encoded {name(implicit, little)}.")

    # ── elements ─────────────────────────────────────────────────────────────

    def _walk(self, ds, prefix):
        elements = [self._read(ds, tag, raw, prefix)
                    for tag, raw in sorted(ds._dict.items())]
        by_tag = {e.tag: e for e in elements}
        for e in elements:
            self._check_element(e, by_tag)
            if e.vr == "SQ" and e.elem is not None and e.error is None:
                for index, item in enumerate(e.elem.value or ()):
                    self._walk(item, prefix + ((int(e.tag), index),))
        pixel = by_tag.get(_PIXEL_DATA)
        if pixel is not None and ds is not self.meta:
            self._guarded("PIX-01", _PIXEL_DATA, self._check_pixel_description,
                          ds, pixel, prefix)

    def _read(self, ds, tag, raw, prefix) -> _Element:
        tag = Tag(tag)
        path = prefix + (int(tag),)
        is_raw = isinstance(raw, RawDataElement)
        stored_vr = (raw.VR if is_raw else getattr(raw, "VR", None)) or None
        if is_raw and raw.is_implicit_VR:
            stored_vr = None
        if self._given_un is not None:
            was_un = path in self._given_un
        else:
            was_un = stored_vr == "UN"
            if was_un:
                self._found_un.add(path)
        if was_un:
            stored_vr = "UN"
        length = raw.length if is_raw else None
        undefined = bool(getattr(raw, "is_undefined_length", False)) or length == _UNDEFINED

        # Binary values are never converted: their VR and, for Pixel Data,
        # their length are all a rule reads (AC-046-7).
        vr_guess = stored_vr if stored_vr and stored_vr != "UN" else _dictionary_vr(tag)
        # A value deferred by the reader is not read in for validation either.
        deferred = is_raw and raw.value is None and bool(length)
        if is_raw and (deferred or vr_guess in _BINARY_VRS
                       or stored_vr == "UN" and tag.is_private):
            present = len(raw.value) if isinstance(raw.value, bytes) else None
            return _Element(tag, path, stored_vr, stored_vr or vr_guess or "UN",
                            None, length, undefined, None, present=present)
        elem, error = raw, None
        if is_raw:
            try:
                elem = _convert_raw(raw, encoding=getattr(ds, "_character_set", None),
                                    ds=ds)
            except Exception as e:      # noqa: BLE001 - DEC-01
                elem, error = None, e
        else:
            try:
                elem.value              # noqa: B018 - may raise on access
            except Exception as e:      # noqa: BLE001 - DEC-01
                elem, error = None, e
        vr = elem.VR if elem is not None else (stored_vr or vr_guess or "UN")
        if elem is not None and length is None and isinstance(elem.value, bytes):
            length = len(elem.value)
            undefined = undefined or bool(getattr(elem, "is_undefined_length", False))
        texts = None
        if elem is not None and error is None and vr in _TEXT_VRS and stored_vr != "UN":
            texts = (_stored_texts(raw, vr) if is_raw and vr in _ASCII_VRS
                     else _element_texts(elem, vr))
        return _Element(tag, path, stored_vr, vr, elem, length, undefined, texts, error)

    def _check_element(self, e: _Element, by_tag):
        if e.error is not None:
            self.add("DEC-01", ERROR, e.path,
                     f"The value could not be decoded ({type(e.error).__name__}).")
            return
        public = not e.tag.is_private
        if public:
            self._guarded("VR-02", e.tag, self._check_un, e)
            self._guarded("VR-01", e.tag, self._check_vr, e)
            self._guarded("VM-01", e.tag, self._check_vm, e)
        else:
            self._guarded("PRIV-01", e.tag, self._check_creator, e, by_tag)
        if e.texts is not None:
            self._guarded(f"VAL-{e.vr}", e.tag, self._check_values, e)
        if e.tag == _PIXEL_DATA and len(e.path) == 1:
            self._top_pixel_data = (e, by_tag)

    def _check_un(self, e):
        if e.stored_vr != "UN":
            return
        known = _dictionary_vr(e.tag)
        if known and known != "UN":
            self.add("VR-02", WARNING, e.path,
                     f"Stored as UN; the dictionary VR is {known}.")

    def _check_vr(self, e):
        if e.stored_vr in (None, "UN") or self._implicit():
            return
        known = _dictionary_vr(e.tag)
        if not known:
            return                      # unknown public tag: not a finding
        allowed = set(known.split(" or "))
        # An element made in memory may still carry the dictionary's own
        # ambiguous VR, "OB or OW", until it is written.
        if not set(e.stored_vr.split(" or ")) <= allowed:
            self.add("VR-01", WARNING, e.path,
                     f"Stored as {e.stored_vr}; the dictionary allows {known}.")

    def _implicit(self) -> bool:
        if self.encoding is not None:
            return self.encoding[0]
        return bool(self.ts is not None and self.ts.is_implicit_VR)

    def _check_vm(self, e):
        if e.elem is None or e.vr in _BINARY_VRS | {"SQ"} or e.stored_vr == "UN":
            return
        try:
            spec = dictionary_VM(e.tag)
        except KeyError:
            return
        vm = e.elem.VM
        if vm and not _vm_allows(spec, vm):
            self.add("VM-01", WARNING, e.path,
                     f"{vm} values; the dictionary allows {spec}.")

    def _check_creator(self, e, by_tag):
        block = e.tag.element >> 8
        if block < 0x10:
            return
        creator = Tag(e.tag.group, block)
        if creator not in by_tag:
            self.add("PRIV-01", WARNING, e.path,
                     f"No Private Creator at {tag_str(creator)}.")

    def _check_values(self, e):
        if e.tag.is_private and e.stored_vr == "UN":
            return
        rule = {"DA": "VAL-DA", "TM": "VAL-TM", "DT": "VAL-DT", "UI": "VAL-UI",
                "IS": "VAL-IS", "DS": "VAL-DS"}.get(e.vr)
        length_reported = False
        for text in e.texts:
            if not text:
                continue                # emptiness is the Type 1/2 rules' question
            if rule and not _VALUE_CHECKS[e.vr](text):
                self.add(rule, ERROR, e.path, f"{_quote(text)} is not a valid {e.vr}.")
                continue                # one fault, one finding
            if not length_reported and _too_long(e.vr, text):
                self.add("VAL-LEN", ERROR, e.path,
                         f"A value is longer than {e.vr} allows "
                         f"({_MAX_LENGTH[e.vr]}): {_quote(text)}.")
                length_reported = True

    # ── pixels ───────────────────────────────────────────────────────────────

    def _check_pixel_description(self, ds, pixel: _Element, prefix):
        missing = [kw for kw in _PIXEL_DESCRIPTION if kw not in ds]
        if missing:
            self.add("PIX-01", ERROR, pixel.path,
                     "Pixel Data without " + ", ".join(missing) + ".")
            self._pix_failed.add(prefix)
            return
        problems = _pixel_inconsistencies(_Values(ds))
        if problems:
            self.add("PIX-02", ERROR, pixel.path, " ".join(problems))
            self._pix_failed.add(prefix)

    def _check_pixel_encoding(self, pixel: _Element, by_tag):
        if self.ts is None or not self._registered_ts():
            return
        encapsulated = _is_encapsulated(self.ts)
        if pixel.undefined_length != encapsulated:
            self.add("PIX-03", ERROR, pixel.path,
                     "Pixel Data is encapsulated under a native transfer syntax."
                     if pixel.undefined_length else
                     "Pixel Data is native under an encapsulated transfer syntax.")
            return
        if () in self._pix_failed or encapsulated or pixel.length is None:
            return
        self._guarded("PIX-04", _PIXEL_DATA, self._check_pixel_length, pixel)

    def _check_pixel_length(self, pixel: _Element):
        # The bytes in memory when there are any: a file that ends early
        # declares more than it holds. A deferred value is judged by its
        # declared length (AC-046-7).
        if pixel.present is not None and pixel.present < pixel.length:
            self.add("PIX-04", ERROR, pixel.path,
                     f"Pixel Data is cut short: {pixel.present:,} of "
                     f"{pixel.length:,} declared bytes.")
            return
        ds = _Values(self.ds)
        frames = _int(ds.get("NumberOfFrames") or 1)
        bits = _int(ds.BitsAllocated)
        # YBR_FULL_422 keeps two values per pixel: each pair of pixels shares
        # its Cb and Cr (PS3.3 C.7.6.3.1.2).
        per_pixel = (2 if str(ds.PhotometricInterpretation).strip() == "YBR_FULL_422"
                     else _int(ds.SamplesPerPixel))
        samples = _int(ds.Rows) * _int(ds.Columns) * frames * per_pixel
        expected = (samples * bits + 7) // 8
        expected += expected % 2
        if pixel.length < expected:
            self.add("PIX-04", ERROR, pixel.path,
                     f"Pixel Data is {pixel.length:,} bytes; the pixel "
                     f"description needs {expected:,}.")
        elif pixel.length > expected:
            self.add("PIX-04", WARNING, pixel.path,
                     f"Pixel Data is {pixel.length:,} bytes; the pixel "
                     f"description needs only {expected:,}.")


def _read_encoding(ds) -> tuple | None:
    """The encoding the reader found the data in.

    pydicom detects a dataset encoded otherwise than its transfer syntax
    says, and reads it the way that works; each raw element records how it
    was read, while ``original_encoding`` on pydicom 3 repeats the declared
    syntax. So the raw elements are asked first.
    """
    for raw in ds._dict.values():
        if isinstance(raw, RawDataElement):
            return (bool(raw.is_implicit_VR), bool(raw.is_little_endian))
    return None


# ── value checks ──────────────────────────────────────────────────────────────

def _valid_da(text: str) -> bool:
    if not (len(text) == 8 and text.isascii() and text.isdigit()):
        return False
    return _real_date(int(text[:4]), int(text[4:6]), int(text[6:]))


def _real_date(year, month, day) -> bool:
    return 1 <= month <= 12 and 1 <= day <= calendar.monthrange(max(year, 1), month)[1]


def _valid_tm(text: str) -> bool:
    m = _TM.fullmatch(text)
    if not m:
        return False
    hh, mm, ss, _ = m.groups()
    return (int(hh) <= 23 and (mm is None or int(mm) <= 59)
            and (ss is None or int(ss) <= 60))


def _valid_dt(text: str) -> bool:
    m = _DT.fullmatch(text)
    if not m:
        return False
    year, month, day, hh, mm, ss, sign, zh, zm = m.groups()
    if month is not None and not 1 <= int(month) <= 12:
        return False
    if day is not None and not _real_date(int(year), int(month), int(day)):
        return False
    if hh is not None and int(hh) > 23 or mm is not None and int(mm) > 59:
        return False
    if ss is not None and int(ss) > 60:
        return False
    return sign is None or int(zh) <= 14 and int(zm) <= 59


def _valid_is(text: str) -> bool:
    return bool(_IS.fullmatch(text)) and -2**31 <= int(text) <= 2**31 - 1


_VALUE_CHECKS = {
    "DA": _valid_da, "TM": _valid_tm, "DT": _valid_dt,
    "UI": lambda t: bool(_UI.fullmatch(t)),
    "IS": _valid_is, "DS": lambda t: bool(_DS.fullmatch(t)),
}


def _too_long(vr: str, text: str) -> bool:
    limit = _MAX_LENGTH.get(vr)
    if limit is None:
        return False
    if vr == "PN":
        return any(len(group) > limit for group in text.split("="))
    return len(text) > limit


def _stored_texts(raw, vr: str) -> list[str]:
    """The values exactly as the file stores them, padding removed."""
    data = raw.value or b""
    if isinstance(data, bytes):
        data = data.decode("latin-1")
    data = data.rstrip("\0 ") if vr == "UI" else data.rstrip(" ")
    if not data:
        return []
    return data.split("\\")


def _element_texts(elem, vr: str) -> list[str]:
    """The values of a converted element as text."""
    value = elem.value
    if value is None or value == "":
        return []
    # Only a MultiValue (or a list) holds several values: a PersonName is
    # iterable too, character by character, and is one value.
    values = list(value) if isinstance(value, (MultiValue, list, tuple)) else [value]
    if vr in SINGLE_TEXT_VRS:
        values = [value] if not isinstance(value, list) else values
    texts = []
    for v in values:
        # DS and IS keep the text they were read from; a PersonName's
        # original_string is its encoded bytes, so it is read as str().
        text = getattr(v, "original_string", None)
        if not isinstance(text, str):
            text = v.decode("latin-1") if isinstance(v, bytes) else str(v)
        texts.append(text.rstrip("\0 ") if vr == "UI" else text.rstrip(" "))
    return texts


# ── pixel helpers ─────────────────────────────────────────────────────────────

def _int(value) -> int:
    return int(value)


class _Values:
    """Read element values by keyword without converting them in the dataset.

    ``ds.Rows`` would convert a raw element and keep the result in the
    dataset; this converts a copy, so the dataset stays as it was read.
    """

    def __init__(self, ds):
        self._ds = ds

    def get(self, keyword):
        tag = tag_for_keyword(keyword)
        raw = self._ds._dict.get(Tag(tag)) if tag is not None else None
        if raw is None:
            return None
        if isinstance(raw, RawDataElement):
            raw = _convert_raw(raw, encoding=getattr(self._ds, "_character_set", None),
                               ds=self._ds)
        return raw.value

    def __contains__(self, keyword):
        return keyword in self._ds

    def __getattr__(self, keyword):
        value = self.get(keyword)
        if value is None:
            raise AttributeError(keyword)
        return value


def _pixel_inconsistencies(ds) -> list[str]:
    problems = []
    allocated, stored, high = _int(ds.BitsAllocated), _int(ds.BitsStored), _int(ds.HighBit)
    if stored > allocated:
        problems.append(f"Bits Stored {stored} exceeds Bits Allocated {allocated}.")
    if high != stored - 1:
        problems.append(f"High Bit {high} is not Bits Stored − 1 ({stored - 1}).")
    representation = _int(ds.PixelRepresentation)
    if representation not in (0, 1):
        problems.append(f"Pixel Representation {representation} is not 0 or 1.")
    samples = _int(ds.SamplesPerPixel)
    photometric = str(ds.PhotometricInterpretation).strip()
    if photometric in _ONE_SAMPLE and samples != 1:
        problems.append(f"{photometric} needs 1 sample per pixel, not {samples}.")
    if (photometric == "RGB" or photometric.startswith("YBR")) and samples != 3:
        problems.append(f"{photometric} needs 3 samples per pixel, not {samples}.")
    if samples > 1 and "PlanarConfiguration" not in ds:
        problems.append("Planar Configuration is absent with more than one sample.")
    return problems


def _is_encapsulated(ts: UID) -> bool:
    flag = getattr(ts, "is_encapsulated", None)
    return bool(flag if flag is not None else ts.is_compressed)


# ── dictionary helpers ────────────────────────────────────────────────────────

def _dictionary_vr(tag) -> str | None:
    try:
        return dictionary_VR(tag)
    except KeyError:
        return None


def _vm_allows(spec: str, vm: int) -> bool:
    """Whether a value multiplicity of *vm* is within a dictionary VM like ``1-n``."""
    for option in spec.split(" or "):
        option = option.strip()
        if "-" not in option:
            if option.isdigit() and vm == int(option):
                return True
            continue
        low, high = option.split("-", 1)
        low = int(low)
        if high.endswith("n"):
            step = int(high[:-1] or 1)
            if vm >= low and vm % step == 0:
                return True
        elif low <= vm <= int(high):
            return True
    return False


def _uid_value(ds, tag) -> str | None:
    raw = ds._dict.get(Tag(tag)) if ds is not None else None
    if raw is None:
        return None
    value = _convert_raw(raw).value if isinstance(raw, RawDataElement) else raw.value
    text = str(value or "").strip("\0 ")
    return text or None


def _quote(text) -> str:
    text = str(text)
    if len(text) > MAX_VALUE_LENGTH:
        text = text[:MAX_VALUE_LENGTH] + "…"
    return f"“{text}”"
