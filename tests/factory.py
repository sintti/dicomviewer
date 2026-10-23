"""Synthetic DICOM fixture factory (TEST_PLAN §5 / TEST_CASES fixture vocabulary).

Every dataset is built in-memory from ``pydicom``. No real patient data is ever
referenced. Builders here are deliberately minimal — each carries only the
attributes the tests that use it need — and composable.

Naming and behaviour follow the "Fixture-factory vocabulary" table in
``aidocs/TEST_CASES.md``.
"""

from __future__ import annotations

import json

import numpy as np
import pydicom
from pydicom.dataset import Dataset, FileDataset, FileMetaDataset
from pydicom.dataelem import DataElement
from pydicom.sequence import Sequence
from pydicom.uid import ExplicitVRLittleEndian, generate_uid

# Standard Encapsulated PDF Storage SOP Class UID.
ENCAPSULATED_PDF_SOP = "1.2.840.10008.5.1.4.1.1.104.1"
TOPCON_PRIVATE_GROUP = 0x3F93

# A minimal but structurally valid single-page PDF byte string. Built by hand so
# the fixture does not depend on PyMuPDF to *produce* test input (PyMuPDF is only
# the code under test's renderer). ``pages`` copies the page object N times.
_PDF_HEADER = b"%PDF-1.4\n"


def _file_meta(sop_class=None, ts=ExplicitVRLittleEndian):
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = sop_class or "1.2.840.10008.5.1.4.1.1.7"
    meta.MediaStorageSOPInstanceUID = generate_uid()
    meta.TransferSyntaxUID = ts
    meta.ImplementationClassUID = generate_uid()
    return meta


def _new_ds(sop_class=None, preamble=True):
    """A FileDataset with explicit-VR-little-endian meta, ready for save/read."""
    meta = _file_meta(sop_class)
    ds = FileDataset(None, {}, file_meta=meta,
                     preamble=(b"\x00" * 128) if preamble else None)
    # Endianness / VR encoding are carried by the meta TransferSyntaxUID
    # (ExplicitVRLittleEndian); the legacy is_little_endian / is_implicit_VR
    # attributes are deprecated in pydicom 3 and deliberately left unset.
    return ds


# ── Non-pixel datasets ────────────────────────────────────────────────────────

def ds_min():
    """Bare dataset: a handful of string/UI elements, no pixel data, no preamble."""
    ds = _new_ds(preamble=False)
    ds.SOPClassUID = "1.2.840.10008.5.1.4.1.1.7"
    ds.SOPInstanceUID = generate_uid()
    ds.PatientName = "Synthetic^Test"
    ds.PatientID = "SYN-001"
    ds.Modality = "OT"
    return ds


def ds_flat_multivr():
    """One element of each of DS, IS, UI, PN, DA, LO, US, SQ(1 item), OB(Pixel Data)."""
    ds = ds_min()
    ds.add(DataElement(0x00281050, "DS", "128"))          # WindowCenter (DS)
    ds.add(DataElement(0x00200013, "IS", "7"))            # InstanceNumber (IS)
    ds.add(DataElement(0x0008103E, "LO", "ACME Hospital"))  # SeriesDescription (LO)
    ds.add(DataElement(0x00080020, "DA", "20260101"))     # StudyDate (DA)
    ds.add(DataElement(0x00280010, "US", 512))            # Rows (US)
    ds.PatientName = "Multi^VR"                           # PN
    # SQ with one item
    item = Dataset()
    item.CodeValue = "CODE1"
    ds.add(DataElement(0x00082112, "SQ", Sequence([item])))  # SourceImageSequence
    # OB pixel data (binary)
    ds.add(DataElement(0x7FE00010, "OB", b"\x00" * 32))
    return ds


def ds_nested_sq(depth):
    """Dataset with an SQ nested *depth* levels deep, >=2 items at each level."""
    ds = ds_min()

    def build(level):
        items = []
        for i in range(2):
            it = Dataset()
            it.add(DataElement(0x00080100, "SH", f"L{level}I{i}"))  # CodeValue
            if level < depth:
                it.add(DataElement(0x00400100, "SQ", Sequence(build(level + 1))))
            items.append(it)
        return items

    ds.add(DataElement(0x00082112, "SQ", Sequence(build(1))))
    return ds


class _RaisingLen:
    """An object that is truthy but whose ``__len__`` raises.

    Models a sequence/binary value pydicom hands back that cannot be introspected
    for its length. ``__bool__`` is defined so the truthiness guard in
    ``format_value`` (`if element.value`) succeeds and execution actually reaches
    the ``len(...)`` call, which is the point the test asserts on.
    """

    def __bool__(self):
        return True

    def __len__(self):
        raise RuntimeError("length unavailable")


def ds_bad_element(kind):
    """Dataset carrying one element that raises on retrieval/format.

    kind ∈ {comma_ds, undecodable_un, sq_len_raises}. Returns the dataset; the
    offending element can be fetched by tag by the caller.
    """
    ds = ds_min()
    if kind == "comma_ds":
        # A DS element whose stored text uses a comma decimal. Modelled as a
        # deferred RawDataElement — exactly how such a value arrives from a file
        # on disk — so pydicom raises on *access* (under strict read validation,
        # set for the suite in conftest), not at construction. This reproduces
        # the SRS-013 "unreadable element" contract that pydicom <=2.4 exhibited
        # by default and pydicom 3 exhibits only under RAISE validation.
        from pydicom.dataelem import RawDataElement
        from pydicom.tag import Tag
        raw = RawDataElement(Tag(0x0028, 0x1051), "DS", 4, b"1,5 ", 0, True, True)
        ds._dict[Tag(0x0028, 0x1051)] = raw
    elif kind == "undecodable_un":
        # Pixel-Data / OB style element whose ``__len__`` raises.
        elem = DataElement(0x7FE00010, "OW", None)
        elem._value = _RaisingLen()
        ds.add(elem)
    elif kind == "sq_len_raises":
        # An SQ element whose ``value.__len__`` raises. Inserted straight into
        # the dataset dict: ``Dataset.add`` / ``__setitem__`` re-wraps an SQ
        # value in ``pydicom.Sequence(...)``, which would iterate the value at
        # construction time. TC-FMT-06 case (c) needs the raise to happen inside
        # ``format_value``'s un-guarded ``len(element.value)`` on the SQ branch.
        from pydicom.tag import Tag
        elem = DataElement(0x00082112, "SQ", None)
        elem._value = _RaisingLen()
        ds._dict[Tag(0x00082112)] = elem
    else:  # pragma: no cover - guard
        raise ValueError(f"unknown ds_bad_element kind: {kind!r}")
    return ds


def bad_element(kind):
    """Return just the offending element from :func:`ds_bad_element`."""
    ds = ds_bad_element(kind)
    tag = {"comma_ds": 0x00281051,
           "undecodable_un": 0x7FE00010,
           "sq_len_raises": 0x00082112}[kind]
    return ds[tag]


# ── Pixel datasets ────────────────────────────────────────────────────────────

def _apply_pixels(ds, arr, photometric, bits=16, samples=1):
    arr = np.ascontiguousarray(arr)
    ds.Rows = int(arr.shape[-2] if samples == 1 or arr.ndim < 3 else arr.shape[-3])
    if samples == 1:
        ds.Rows = int(arr.shape[-2])
        ds.Columns = int(arr.shape[-1])
    else:
        ds.Rows = int(arr.shape[-3])
        ds.Columns = int(arr.shape[-2])
    ds.SamplesPerPixel = samples
    ds.PhotometricInterpretation = photometric
    ds.BitsAllocated = bits
    ds.BitsStored = bits
    ds.HighBit = bits - 1
    ds.PixelRepresentation = 0
    if samples > 1:
        ds.PlanarConfiguration = 0
    ds.PixelData = arr.tobytes()
    return ds


def _ramp(rows=8, cols=8, bits=16):
    dt = {8: np.uint8, 16: np.uint16}[bits]
    n = rows * cols
    return np.arange(n, dtype=dt).reshape(rows, cols)


def ds_monochrome2(frames=1, bits=16):
    ds = ds_min()
    ds.SOPClassUID = "1.2.840.10008.5.1.4.1.1.7"
    if frames == 1:
        arr = _ramp(bits=bits)
    else:
        arr = np.stack([_ramp(bits=bits) + i for i in range(frames)])
        ds.NumberOfFrames = frames
    _apply_pixels(ds, arr, "MONOCHROME2", bits=bits)
    return ds


def ds_monochrome1(frames=1):
    ds = ds_monochrome2(frames=frames)
    ds.PhotometricInterpretation = "MONOCHROME1"
    return ds


def ds_rgb(frames=1):
    ds = ds_min()
    if frames == 1:
        arr = np.zeros((8, 8, 3), dtype=np.uint8)
        arr[..., 0] = 200  # red channel
    else:
        arr = np.zeros((frames, 8, 8, 3), dtype=np.uint8)
        for i in range(frames):
            arr[i, ..., 0] = 50 * (i + 1)
        ds.NumberOfFrames = frames
    _apply_pixels(ds, arr, "RGB", bits=8, samples=3)
    return ds


def ds_palette():
    ds = ds_min()
    arr = _ramp(bits=8).astype(np.uint8)
    _apply_pixels(ds, arr, "PALETTE COLOR", bits=8, samples=1)
    # Minimal palette LUT descriptors (256 entries, 8-bit).
    n = 256
    ds.RedPaletteColorLookupTableDescriptor = [n, 0, 16]
    ds.GreenPaletteColorLookupTableDescriptor = [n, 0, 16]
    ds.BluePaletteColorLookupTableDescriptor = [n, 0, 16]
    lut = np.arange(n, dtype=np.uint16).tobytes()
    ds.RedPaletteColorLookupTableData = lut
    ds.GreenPaletteColorLookupTableData = lut
    ds.BluePaletteColorLookupTableData = lut
    return ds


def ds_ybr():
    ds = ds_min()
    arr = np.full((8, 8, 3), 128, dtype=np.uint8)
    _apply_pixels(ds, arr, "YBR_FULL", bits=8, samples=3)
    return ds


def ds_multiframe_gray(n):
    return ds_monochrome2(frames=n)


def ds_wl(center, width, multi=False, as_str=False):
    ds = ds_monochrome2()
    if multi:
        ds.WindowCenter = [center, center]
        ds.WindowWidth = [width, width]
    elif as_str:
        ds.add(DataElement(0x00281050, "DS", str(center)))
        ds.add(DataElement(0x00281051, "DS", str(width)))
    else:
        ds.WindowCenter = center
        ds.WindowWidth = width
    return ds


# ── Topcon private sector datasets ────────────────────────────────────────────
#
# The simple ``ds_topcon(kind)`` string kinds cover the happy / basic-adversarial
# cases. For the §3.2 selection-discriminator and probe-order variants, tests
# compose their own sequence from the public item builders below plus
# ``topcon_seq(*items)``.

RNFL_KEYS = ["12_S", "12_SN", "12_NS", "12_N", "12_NI", "12_IN",
             "12_I", "12_IT", "12_TI", "12_T", "12_TS", "12_ST"]
RNFL_LABELS = [k[3:] for k in RNFL_KEYS]           # 12_ prefix stripped
MACULA_KEYS = ["S", "NS", "NI", "I", "TI", "TS"]
_RNFL_KEYS = RNFL_KEYS       # backwards-compatible aliases
_MACULA_KEYS = MACULA_KEYS


def rnfl_payload(values=None, total=95.0, na=False):
    """A 12-key RNFL JSON object. ``values`` overrides the per-sector numbers."""
    if values is None:
        values = [float(30 + i * 2) for i in range(12)]
    d = {k: values[i] for i, k in enumerate(RNFL_KEYS)}
    if na:
        d["12_S"] = "n/a"
        d["12_I"] = "n/a"
    if total is not None:
        d["Total"] = "n/a" if na else total
    return d


def macula_payload(values=None, total=280.0, na=False):
    """A 6-key Macula6 JSON object."""
    if values is None:
        values = [float(250 + i * 5) for i in range(6)]
    d = {k: values[i] for i, k in enumerate(MACULA_KEYS)}
    if na:
        d["NI"] = "n/a"
        d["TS"] = "n/a"
    if total is not None:
        d["Total"] = "n/a" if na else total
    return d


def _payload_elem(payload, as_bytes):
    raw = payload if isinstance(payload, str) else json.dumps(payload)
    return DataElement(0x3F931023, "UN" if as_bytes else "LT",
                       raw.encode() if as_bytes else raw)


def rnfl_item(payload=None, *, as_bytes=False, marker=("TSNIT", "RNFL")):
    """A ``(3F93,101F)`` item shaped like a Topcon TSNIT/RNFL record.

    ``marker`` sets ``(3F93,1020)`` / ``(3F93,1021)``; override it to model an
    item that carries a valid 12-key payload but the wrong discriminator.
    """
    it = Dataset()
    it.add(DataElement(0x3F931020, "LO", marker[0]))
    it.add(DataElement(0x3F931021, "LO", marker[1]))
    it.add(_payload_elem(rnfl_payload() if payload is None else payload, as_bytes))
    return it


def macula_item(payload=None, *, as_bytes=False, layer="Macula6", include_layer=True):
    it = Dataset()
    it.add(DataElement(0x3F931020, "LO", "Grid"))
    if include_layer:
        it.add(DataElement(0x3F931021, "LO", layer))
    it.add(_payload_elem(macula_payload() if payload is None else payload, as_bytes))
    return it


def filler_item(tag_1020="Other"):
    it = Dataset()
    it.add(DataElement(0x3F931020, "LO", tag_1020))
    it.add(DataElement(0x3F931021, "LO", "X"))
    return it


def topcon_seq(*items):
    """A dataset carrying a ``(3F93,101F)`` SQ of the given item Datasets."""
    ds = ds_min()
    ds.add(DataElement(0x3F93101F, "SQ", Sequence(list(items))))
    return ds


# Private-name aliases kept for existing call sites.
_rnfl_payload = rnfl_payload
_macula_payload = macula_payload
_rnfl_item = rnfl_item
_macula_item = macula_item
_filler_item = filler_item


def ds_topcon(kind):
    """Dataset carrying a private ``(3F93,101F)`` sequence.

    kind ∈ {rnfl, macula, both, rnfl_bytes, macula_bytes, missing_key, bad_json,
    na_values, no_seq, empty_seq, un_vr}.
    """
    ds = ds_min()

    def seq(items):
        ds.add(DataElement(0x3F93101F, "SQ", Sequence(items)))
        return ds

    if kind == "no_seq":
        return ds
    if kind == "empty_seq":
        return seq([])
    if kind == "rnfl":
        # Macula scan looks at index 2 first; keep the RNFL item findable.
        return seq([_filler_item(), _rnfl_item(_rnfl_payload())])
    if kind == "macula":
        # Put macula at index 2 (the probe-first position).
        return seq([_filler_item(), _filler_item(), _macula_item(_macula_payload())])
    if kind == "both":
        return seq([_rnfl_item(_rnfl_payload()), _filler_item(),
                    _macula_item(_macula_payload())])
    if kind == "rnfl_bytes":
        return seq([_rnfl_item(_rnfl_payload(), as_bytes=True)])
    if kind == "macula_bytes":
        return seq([_filler_item(), _filler_item(),
                    _macula_item(_macula_payload(), as_bytes=True)])
    if kind == "na_values":
        return seq([_rnfl_item(_rnfl_payload(na=True)), _filler_item(),
                    _macula_item(_macula_payload(na=True))])
    if kind == "un_vr":
        return seq([_rnfl_item(_rnfl_payload(), as_bytes=True)])
    if kind == "missing_key":
        # First matching item is missing a key; a good item follows.
        bad = _rnfl_payload()
        del bad["12_ST"]
        good = _rnfl_item(_rnfl_payload())
        badmac = _macula_payload()
        del badmac["TS"]
        return seq([_rnfl_item(bad), good,
                    _macula_item(badmac), _macula_item(_macula_payload())])
    if kind == "bad_json":
        bad = _rnfl_item(_rnfl_payload())
        bad[0x3F931023].value = "{not valid json"
        good = _rnfl_item(_rnfl_payload())
        return seq([bad, good])
    raise ValueError(f"unknown ds_topcon kind: {kind!r}")


# ── Macular Grid Thickness and Volume Report (TID 2100) ──────────────────────

#: Subfield codes in ETDRS-9 order (C, IS, IN, II, IT, OS, ON, OI, OT).
ETDRS_CODES = ["57109-1", "57110-9", "57111-7", "57112-5", "57113-3",
               "57114-1", "57115-8", "57116-6", "57117-4"]
ETDRS_VALUES = [262.0, 320.0, 318.0, 315.0, 305.0, 280.0, 295.0, 270.0, 265.0]


def _code_item(value, scheme, meaning):
    item = Dataset()
    item.CodeValue = value
    item.CodingSchemeDesignator = scheme
    item.CodeMeaning = meaning
    return item


def _num(code, value, unit="um"):
    item = Dataset()
    item.RelationshipType = "CONTAINS"
    item.ValueType = "NUM"
    item.ConceptNameCodeSequence = Sequence([_code_item(code, "LN", code)])
    if value is not None:
        measured = Dataset()
        measured.NumericValue = str(value)
        measured.MeasurementUnitsCodeSequence = Sequence([_code_item(unit, "UCUM", unit)])
        item.MeasuredValueSequence = Sequence([measured])
    else:
        item.MeasuredValueSequence = Sequence([])
    return item


def etdrs_measurement(eye="R", values=None, centre_point=258.0, volume=8.61,
                      laterality_scheme="SCT"):
    """A TID 2101 container: Finding Site (Eye) with its Laterality, the nine
    subfields, the centre point thickness and the total volume."""
    values = ETDRS_VALUES if values is None else values
    eyes = {"SCT": {"R": "24028007", "L": "7771000"}, "SRT": {"R": "G-A100", "L": "G-A101"}}
    names = {"SCT": "272741003", "SRT": "G-C171"}
    laterality = Dataset()
    laterality.RelationshipType = "HAS CONCEPT MOD"
    laterality.ValueType = "CODE"
    laterality.ConceptNameCodeSequence = Sequence([
        _code_item(names[laterality_scheme], laterality_scheme, "Laterality")])
    laterality.ConceptCodeSequence = Sequence([
        _code_item(eyes[laterality_scheme][eye], laterality_scheme,
                   "Right" if eye == "R" else "Left")])
    site = Dataset()
    site.RelationshipType = "HAS CONCEPT MOD"
    site.ValueType = "CODE"
    site.ConceptNameCodeSequence = Sequence([_code_item("363698007", "SCT", "Finding Site")])
    site.ConceptCodeSequence = Sequence([_code_item("81745001", "SCT", "Eye")])
    site.ContentSequence = Sequence([laterality])
    container = Dataset()
    container.RelationshipType = "CONTAINS"
    container.ValueType = "CONTAINER"
    container.ConceptNameCodeSequence = Sequence([_code_item("121070", "DCM", "Findings")])
    items = [site] + [_num(code, value) for code, value in zip(ETDRS_CODES, values)]
    if centre_point is not None:
        items.append(_num("57108-3", centre_point))
    if volume is not None:
        items.append(_num("57118-2", volume, "mm3"))
    container.ContentSequence = Sequence(items)
    return container


def ds_etdrs_report(*measurements):
    """A Macular Grid Thickness and Volume Report holding *measurements*
    (a right eye's by default)."""
    ds = ds_min()
    ds.SOPClassUID = "1.2.840.10008.5.1.4.1.1.88.33"     # Comprehensive SR
    if getattr(ds, "file_meta", None) is not None:
        ds.file_meta.MediaStorageSOPClassUID = ds.SOPClassUID
    ds.Modality = "SR"
    ds.ValueType = "CONTAINER"
    ds.ConceptNameCodeSequence = Sequence([
        _code_item("111690", "DCM", "Macular Grid Thickness and Volume Report")])
    ds.ContentSequence = Sequence(list(measurements) or [etdrs_measurement()])
    return ds


# ── Encapsulated PDF ──────────────────────────────────────────────────────────

def _minimal_pdf(pages=1):
    """Build a minimal multi-page PDF byte string (no PyMuPDF)."""
    objects = []
    # 1: Catalog, 2: Pages, 3..: Page objects
    kids = " ".join(f"{3 + i} 0 R" for i in range(pages))
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(
        f"<< /Type /Pages /Kids [{kids}] /Count {pages} >>".encode())
    for _ in range(pages):
        objects.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>")

    out = bytearray(_PDF_HEADER)
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_pos = len(out)
    n = len(objects) + 1
    out += f"xref\n0 {n}\n".encode()
    out += b"0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {n} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF".encode()
    return bytes(out)


def ds_encap_pdf(pages=1, payload="valid", with_pixels=False):
    ds = ds_min()
    ds.SOPClassUID = ENCAPSULATED_PDF_SOP
    ds.file_meta.MediaStorageSOPClassUID = ENCAPSULATED_PDF_SOP
    ds.MIMETypeOfEncapsulatedDocument = "application/pdf"
    if payload == "valid":
        data = _minimal_pdf(pages)
    elif payload == "corrupt":
        data = b"%PDF-1.4\n%corrupted-not-a-real-pdf"
    elif payload == "empty":
        data = b""
    elif payload == "not_pdf":
        data = b"This is plainly not a PDF document at all."
    else:  # pragma: no cover
        raise ValueError(f"unknown payload: {payload!r}")
    ds.add(DataElement(0x00420011, "OB", data))  # EncapsulatedDocument
    if with_pixels:
        _apply_pixels(ds, _ramp(bits=8).astype(np.uint8), "MONOCHROME2", bits=8)
    return ds


# ── Malformed datasets (bytes on disk) ────────────────────────────────────────

def write_malformed(path, kind):
    """Write a malformed file to *path*. kind ∈ {no_preamble, comma_ds, truncated, non_dicom}."""
    if kind == "non_dicom":
        path.write_bytes(b"this is not a dicom file, not even close\n" * 4)
        return path
    if kind == "no_preamble":
        ds = ds_min()
        ds.save_as(str(path), enforce_file_format=False)
        return path
    if kind == "comma_ds":
        ds = ds_bad_element("comma_ds")
        ds.save_as(str(path), enforce_file_format=False)
        return path
    if kind == "truncated":
        ds = ds_monochrome2()
        ds.save_as(str(path))
        raw = path.read_bytes()
        path.write_bytes(raw[: len(raw) // 2])
        return path
    raise ValueError(f"unknown malformed kind: {kind!r}")


def save_and_reread(ds, path):
    """Persist *ds* to *path* and read it back with a fresh dcmread (force)."""
    ds.save_as(str(path), enforce_file_format=False)
    return pydicom.dcmread(str(path), force=True)
