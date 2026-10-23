"""SRS-046 — validate the open file: the rule catalogue (Unit / Integration).

The rules in ``dicomviewer.core.validate``, the runs on load and after an
edit, the log line and the diagnostics section. The panel is SRS-046's
AC-046-10 to 14 and comes with the improvements backlog's R7.

TC-VAL-01 .. TC-VAL-15.
"""

from __future__ import annotations

import logging

import numpy as np
import pydicom
import pytest
from pydicom.dataelem import DataElement, RawDataElement
from pydicom.dataset import Dataset
from pydicom.sequence import Sequence
from pydicom.tag import Tag
from pydicom.uid import (
    ExplicitVRLittleEndian, ImplicitVRLittleEndian, RLELossless, generate_uid,
)

from dicomviewer.app.window import DicomViewerApp
from dicomviewer.core import validate as validation
from dicomviewer.core.validate import (
    ERROR, FILE, RULE_IDS, RULES, WARNING, location_text, validate,
)
from dicomviewer.diagnostics import diagnostics_report
import factory
from factory import (
    ds_bad_element, ds_encap_pdf, ds_min, ds_monochrome2, ds_multiframe_gray,
    ds_nested_sq, ds_rgb, ds_topcon,
)

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")

PIXEL = 0x7FE00010


# ── helpers ──────────────────────────────────────────────────────────────────

@pytest.fixture
def lenient(monkeypatch):
    """Read as the application does: pydicom 3's default WARN, not the
    suite's RAISE, so a bad value reaches the rule that names it rather than
    failing to convert (which is DEC-01's business)."""
    monkeypatch.setattr(pydicom.config.settings, "reading_validation_mode",
                        pydicom.config.WARN)


def conforming(ds):
    """*ds* made into a conforming Part 10 file: preamble, the meta version,
    one SOP instance UID, and a Private Creator wherever private data sits."""
    ds.preamble = b"\0" * 128
    ds.file_meta.MediaStorageSOPInstanceUID = ds.SOPInstanceUID
    ds.file_meta.MediaStorageSOPClassUID = ds.SOPClassUID
    ds.file_meta.FileMetaInformationVersion = b"\0\1"
    _add_creators(ds)
    return ds


def _add_creators(ds):
    blocks = {(t.group, t.element >> 8) for t in ds.keys()
              if t.is_private and t.element >> 8 >= 0x10}
    for group, block in blocks:
        if Tag(group, block) not in ds:
            ds.add(DataElement(Tag(group, block), "LO", "TOPCON"))
    for elem in ds:
        if elem.VR == "SQ":
            for item in elem.value:
                _add_creators(item)


def write(ds, path):
    """Write *ds* as given: a bad value written as it is, a UN left UN."""
    settings = pydicom.config.settings
    mode, un = settings.reading_validation_mode, pydicom.config.replace_un_with_known_vr
    settings.reading_validation_mode = pydicom.config.WARN
    pydicom.config.replace_un_with_known_vr = False
    try:
        ds.save_as(str(path), enforce_file_format=False)
    finally:
        settings.reading_validation_mode = mode
        pydicom.config.replace_un_with_known_vr = un
    return path


def reread(ds, tmp_path, name="f.dcm", **read):
    path = write(ds, tmp_path / name)
    return pydicom.dcmread(str(path), force=True, **read)


def raw(ds, tag, vr, value: bytes):
    """Install an element as a file would carry it: raw, explicit VR."""
    if len(value) % 2:
        value += b"\0" if vr == "UI" else b" "
    ds._dict[Tag(tag)] = RawDataElement(Tag(tag), vr, len(value), value, 0,
                                        False, True)
    return ds


def rules(result) -> list[str]:
    return [f.rule for f in result.findings]


def _grey():
    ds = ds_monochrome2()
    ds.SeriesInstanceUID = generate_uid()
    return conforming(ds)


# ── TC-VAL-01 ────────────────────────────────────────────────────────────────

def test_TC_VAL_01_the_catalogue_is_fixed():
    """SRS-046 rule catalogue — 22 rules, IDs unique, each with a severity."""
    assert len(RULES) == 22
    assert len(set(RULE_IDS)) == 22
    assert {sev for _, _, sev in RULES} == {ERROR, WARNING}


# ── TC-VAL-02 ────────────────────────────────────────────────────────────────

def _no_preamble(ds):
    ds.preamble = None


def _meta_missing(ds):
    del ds.file_meta.ImplementationClassUID


def _sop_class_differs(ds):
    ds.file_meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.2"


def _instance_differs(ds):
    ds.file_meta.MediaStorageSOPInstanceUID = generate_uid()


def _unknown_ts(ds):
    ds.file_meta.TransferSyntaxUID = "1.2.3.4.5"


VIOLATIONS = {
    "META-01": _no_preamble,
    "META-02": _meta_missing,
    "META-03": _sop_class_differs,
    "META-04": _instance_differs,
    "META-05": _unknown_ts,
    "VAL-DA": lambda ds: raw(ds, 0x00080020, "DA", b"2024.01.05"),
    "VAL-TM": lambda ds: raw(ds, 0x00080030, "TM", b"12:30:00"),
    "VAL-DT": lambda ds: raw(ds, 0x0008002A, "DT", b"20241301"),
    "VAL-UI": lambda ds: raw(ds, 0x0020000E, "UI", b"1.2.03.4"),
    "VAL-IS": lambda ds: raw(ds, 0x00200013, "IS", b"1.5"),
    "VAL-DS": lambda ds: raw(ds, 0x00180050, "DS", b"n/a"),
    "VAL-LEN": lambda ds: raw(ds, 0x00081010, "SH", b"A-STATION-NAME-17"),
    "VR-01": lambda ds: raw(ds, 0x00080020, "LO", b"20240105"),
    "VR-02": lambda ds: raw(ds, 0x00081030, "UN", b"Study"),
    "VM-01": lambda ds: raw(ds, 0x00080060, "CS", b"OT\\OP"),
    "PRIV-01": lambda ds: ds.add(DataElement(0x00091001, "LO", "vendor")),
    "PIX-01": lambda ds: delattr(ds, "BitsStored"),
    "PIX-02": lambda ds: setattr(ds, "HighBit", 10),
    "PIX-04": lambda ds: setattr(ds, "PixelData", ds.PixelData[:-2]),
}


def _redeclare(path, ts: str):
    """Change the transfer syntax a written file declares, leaving the data.

    *ts* plus its padding must take the 20 bytes Explicit VR Little Endian's
    UID takes, so no length in the file changes.
    """
    data = path.read_bytes()
    declared = ExplicitVRLittleEndian.encode() + b"\0"
    assert data.count(declared) == 1 and len(ts) <= 20
    path.write_bytes(data.replace(declared, ts.encode().ljust(20, b"\0")))
    return path


@pytest.mark.parametrize("rule", sorted(VIOLATIONS))
def test_TC_VAL_02_each_rule_fires_for_its_violation_and_only_it(
        rule, tmp_path, lenient):
    """AC-046-2 — one violation, one finding, from the rule that names it."""
    ds = _grey()
    VIOLATIONS[rule](ds)
    result = validate(reread(ds, tmp_path))
    assert rules(result) == [rule], [(f.rule, f.message) for f in result.findings]
    finding = result.findings[0]
    severity = dict((r, s) for r, _, s in RULES)[rule]
    assert finding.severity == severity
    assert finding.location and finding.message


def test_TC_VAL_02b_dec01_names_an_element_that_will_not_decode(tmp_path):
    """AC-046-2 — DEC-01, under the strict reading the suite pins."""
    ds = _grey()
    raw(ds, 0x00281051, "DS", b"1,5 ")
    result = validate(reread(ds, tmp_path))
    assert rules(result) == ["DEC-01"]
    assert result.findings[0].location == "(0028,1051)"


def test_TC_VAL_02c_meta06_a_declared_encoding_the_data_does_not_use(
        tmp_path, lenient):
    """AC-046-2 — META-06: the meta says implicit VR, the data is explicit."""
    path = _redeclare(write(_grey(), tmp_path / "f.dcm"), ImplicitVRLittleEndian)
    result = validate(pydicom.dcmread(str(path), force=True))
    assert rules(result) == ["META-06"]
    assert result.findings[0].severity == ERROR


def test_TC_VAL_02f_pix03_native_pixel_data_under_an_encapsulated_syntax(tmp_path):
    """AC-046-2 — PIX-03: RLE Lossless declared, the pixels stored native."""
    path = _redeclare(write(_grey(), tmp_path / "f.dcm"), RLELossless)
    result = validate(pydicom.dcmread(str(path), force=True))
    assert rules(result) == ["PIX-03"]


def test_TC_VAL_02d_pix04_long_pixel_data_is_a_warning(tmp_path):
    """AC-046-2 — PIX-04 is an error when short, a warning when long."""
    ds = _grey()
    ds.PixelData = ds.PixelData + b"\0\0"
    result = validate(reread(ds, tmp_path))
    assert [(f.rule, f.severity) for f in result.findings] == [("PIX-04", WARNING)]


def test_TC_VAL_02e_dependent_pixel_rules_stay_quiet(tmp_path):
    """SRS-046 — one fault, one finding: PIX-04 does not run after PIX-01/02."""
    ds = _grey()
    del ds.BitsAllocated
    ds.PixelData = ds.PixelData[:-2]
    assert rules(validate(reread(ds, tmp_path))) == ["PIX-01"]
    ds = _grey()
    ds.HighBit = 3
    ds.PixelData = ds.PixelData[:-2]
    assert rules(validate(reread(ds, tmp_path))) == ["PIX-02"]


# ── TC-VAL-03 ────────────────────────────────────────────────────────────────

REFERENCES = {
    "greyscale": ds_monochrome2,
    "colour": ds_rgb,
    "multi-frame": lambda: ds_multiframe_gray(4),
    "encapsulated PDF": ds_encap_pdf,
    "Topcon RNFL": lambda: ds_topcon("rnfl"),
    "Topcon Macula": lambda: ds_topcon("macula"),
    "implicit VR greyscale": lambda: _implicit(ds_monochrome2()),
}


def _implicit(ds):
    ds.file_meta.TransferSyntaxUID = ImplicitVRLittleEndian
    return ds


@pytest.mark.parametrize("kind", list(REFERENCES))
def test_TC_VAL_03_conforming_references_have_no_findings(kind, tmp_path):
    """AC-046-3 — a conforming file of each kind, written and reopened."""
    result = validate(reread(conforming(REFERENCES[kind]()), tmp_path))
    assert result.findings == [], [(f.rule, f.location, f.message)
                                   for f in result.findings]
    assert result.incomplete == 0


def test_TC_VAL_03b_the_test_builders_show_what_they_are_known_to_lack(tmp_path):
    """SRS-046 notes — the factory's builders are not conforming, in known ways.

    No preamble (META-01), no File Meta Information Version (META-02),
    independent instance UIDs (META-04), and Topcon private data with no
    Private Creator (PRIV-01). Nothing else.
    """
    for builder in (ds_min, ds_monochrome2, ds_rgb, ds_encap_pdf,
                    lambda: ds_topcon("both")):
        found = set(rules(validate(reread(builder(), tmp_path))))
        assert found <= {"META-01", "META-02", "META-04", "PRIV-01"}, found
        assert {"META-01", "META-02", "META-04"} <= found


# ── TC-VAL-04 ────────────────────────────────────────────────────────────────

def test_TC_VAL_04_rules_apply_inside_sequences_and_say_where(tmp_path, lenient):
    """AC-046-4 — a finding deep in sequences names the path to it."""
    ds = conforming(ds_nested_sq(2))
    result = validate(reread(ds, tmp_path))
    assert result.findings == []

    outer = Dataset()
    inner = Dataset()
    raw(inner, 0x00080020, "DA", b"20240231")              # 31 February
    outer.ReferencedSeriesSequence = Sequence([Dataset(), inner])
    ds = conforming(ds_min())
    ds.ReferencedStudySequence = Sequence([outer])
    result = validate(reread(ds, tmp_path))
    assert rules(result) == ["VAL-DA"]
    finding = result.findings[0]
    assert finding.location == "(0008,1110)[0] > (0008,1115)[1] > (0008,0020)"
    assert finding.path == ((0x00081110, 0), (0x00081115, 1), 0x00080020)


def test_TC_VAL_04b_file_level_findings_are_located_at_file(tmp_path):
    """AC-046-4 — META-01, and META-02 for an absent group, read ``File``."""
    ds = ds_min()
    ds.file_meta = pydicom.dataset.FileMetaDataset()
    result = validate(ds)
    by_rule = {f.rule: f for f in result.findings}
    assert by_rule["META-01"].location == FILE
    assert by_rule["META-02"].location == FILE
    assert by_rule["META-01"].path is None and by_rule["META-02"].path is None
    assert location_text(None) == FILE


# ── TC-VAL-05 ────────────────────────────────────────────────────────────────

def test_TC_VAL_05_dictionary_rules_skip_private_elements(tmp_path, lenient):
    """AC-046-5 — private elements: no VR/VM rules; value rules by stored VR,
    none for UN."""
    ds = _grey()
    ds.add(DataElement(0x00090010, "LO", "VENDOR"))
    raw(ds, 0x00091001, "DA", b"2024-01-05")      # value rule by stored VR
    raw(ds, 0x00091002, "UN", b"2024-01-05")      # private UN: nothing
    raw(ds, 0x00091003, "CS", b"A\\B\\C")          # no VM rule for private
    result = validate(reread(ds, tmp_path))
    assert [(f.rule, f.location) for f in result.findings] == [("VAL-DA", "(0009,1001)")]


# ── TC-VAL-06 ────────────────────────────────────────────────────────────────

def test_TC_VAL_06_vr02_survives_the_tree_converting_the_element(tmp_path):
    """AC-046-6 — UN stays reported once pydicom has swapped in the known VR."""
    ds = _grey()
    raw(ds, 0x00081030, "UN", b"Study ")
    read = reread(ds, tmp_path)
    first = validate(read)
    assert rules(first) == ["VR-02"]

    for elem in read:                           # what the tag tree does
        pass
    assert read[0x00081030].VR == "LO"
    assert rules(validate(read, first)) == ["VR-02"]


# ── TC-VAL-07 ────────────────────────────────────────────────────────────────

def test_TC_VAL_07_pixel_data_is_never_decoded(tmp_path):
    """AC-046-7 — PIX-04 reads the stored length, even of a deferred value."""
    ds = _grey()
    ds.PixelData = ds.PixelData[:-2]
    read = reread(ds, tmp_path, defer_size=100)
    assert read._dict[Tag(PIXEL)].value is None          # not read in
    assert rules(validate(read)) == ["PIX-04"]
    assert isinstance(read._dict[Tag(PIXEL)], RawDataElement)


# ── TC-VAL-08 ────────────────────────────────────────────────────────────────

def test_TC_VAL_08_an_undecodable_element_costs_nothing_else(tmp_path, caplog):
    """AC-046-8 — DEC-01, and every other element still checked."""
    ds = _grey()
    raw(ds, 0x00281051, "DS", b"1,5 ")
    ds.file_meta.MediaStorageSOPInstanceUID = generate_uid()
    result = validate(reread(ds, tmp_path))
    assert sorted(rules(result)) == ["DEC-01", "META-04"]


def test_TC_VAL_08b_a_rule_that_raises_is_logged_and_counted(
        tmp_path, monkeypatch, caplog):
    """AC-046-8 — the rule is named in the log, the value never; the rest run."""
    secret = "Secret^Patient"
    ds = _grey()
    ds.PatientName = secret
    ds.file_meta.MediaStorageSOPInstanceUID = generate_uid()

    def broken(self, e):
        raise RuntimeError(secret)
    monkeypatch.setattr(validation._Run, "_check_vm", broken)

    with caplog.at_level(logging.WARNING, logger="dicomviewer"):
        result = validate(reread(ds, tmp_path))
    assert rules(result) == ["META-04"]
    assert result.incomplete > 0
    assert "VM-01" in caplog.text
    assert secret not in caplog.text
    assert "could not be completed" in result.summary()


# ── TC-VAL-09 ────────────────────────────────────────────────────────────────

def test_TC_VAL_09_validation_leaves_the_dataset_as_it_was(tmp_path, lenient):
    """AC-046-9 — no element converted or changed; the saved bytes are equal."""
    ds = _grey()
    raw(ds, 0x00081030, "UN", b"Study ")
    raw(ds, 0x00080020, "DA", b"2024.01.05")
    read = reread(ds, tmp_path)
    before = dict(read._dict)
    validate(read)
    assert all(read._dict[t] is before[t] for t in before)
    assert set(read._dict) == set(before)

    a, b = tmp_path / "a.dcm", tmp_path / "b.dcm"
    pydicom.dcmread(str(tmp_path / "f.dcm"), force=True).save_as(
        str(a), enforce_file_format=False)
    read.save_as(str(b), enforce_file_format=False)
    assert a.read_bytes() == b.read_bytes()


# ── TC-VAL-10 ────────────────────────────────────────────────────────────────

def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    return a


@pytest.mark.parametrize("editing", [False, True], ids=["read-only", "editing"])
def test_TC_VAL_10_validation_runs_on_every_load(qtbot, tmp_path, editing,
                                                 editing_env):
    """AC-046-1 — each successful load, read-only or editing, is validated."""
    editing_env("1" if editing else "0")
    ds = _grey()
    ds.file_meta.MediaStorageSOPInstanceUID = generate_uid()
    path = write(ds, tmp_path / "a.dcm")

    app = _app(qtbot)
    app.load_file(str(path))
    assert rules(app.document.validation) == ["META-04"]


def test_TC_VAL_10b_a_failed_load_keeps_the_previous_findings(qtbot, tmp_path, qmb):
    """AC-046-1 — the findings stay with the file still on display."""
    qmb()
    ds = _grey()
    ds.file_meta.MediaStorageSOPInstanceUID = generate_uid()
    good = write(ds, tmp_path / "a.dcm")
    bad = tmp_path / "gone.dcm"                  # not there: the load fails

    app = _app(qtbot)
    app.load_file(str(good))
    kept = app.document.validation
    app.load_file(str(bad))
    assert app.current_file == str(good.resolve())
    assert app.document.validation is kept


def test_TC_VAL_10c_an_image_or_pdf_file_has_no_validation(qtbot, tmp_path):
    """AC-046-1 — only a DICOM dataset is validated."""
    from PySide6.QtGui import QImage
    path = tmp_path / "photo.png"
    image = QImage(4, 4, QImage.Format.Format_RGB32)
    image.fill(0)
    image.save(str(path))
    app = _app(qtbot)
    app.load_file(str(path))
    assert app.document.validation is None


# ── TC-VAL-11 ────────────────────────────────────────────────────────────────

def test_TC_VAL_11_an_edit_is_validated(qtbot, tmp_path, editing_env, lenient):
    """AC-046-15 — after an edit the findings describe the dataset as edited."""
    editing_env("1")
    ds = _grey()
    ds.SliceThickness = "1.5"
    path = write(ds, tmp_path / "a.dcm")

    app = _app(qtbot)
    app.load_file(str(path))
    assert app.document.validation.findings == []
    elem = app._dataset[0x00180050]
    elem._value = "n/a"                         # as SRS-020 lets an edit write
    app._mark_modified(app.tag_tree, elem)
    assert rules(app.document.validation) == ["VAL-DS"]


def test_TC_VAL_11b_an_edit_keeps_the_record_of_un_elements(qtbot, tmp_path,
                                                         editing_env):
    """AC-046-6, AC-046-15 — VR-02 is still found once the tree has converted."""
    editing_env("1")
    ds = _grey()
    raw(ds, 0x00081030, "UN", b"Study ")
    path = write(ds, tmp_path / "a.dcm")
    app = _app(qtbot)
    app.load_file(str(path))
    assert rules(app.document.validation) == ["VR-02"]
    app._mark_modified(None, None)
    assert rules(app.document.validation) == ["VR-02"]


# ── TC-VAL-12 ────────────────────────────────────────────────────────────────

def test_TC_VAL_12_the_log_gets_counts_and_never_values(qtbot, tmp_path, caplog,
                                                       lenient):
    """AC-046-16 — one info line: counts per severity and per rule."""
    ds = _grey()
    raw(ds, 0x00080020, "DA", b"1999.12.31")
    raw(ds, 0x00080030, "TM", b"23:59")
    path = write(ds, tmp_path / "a.dcm")
    app = _app(qtbot)
    with caplog.at_level(logging.INFO, logger="dicomviewer"):
        app.load_file(str(path))
    lines = [r.getMessage() for r in caplog.records
             if r.getMessage().startswith("Validation:")]
    assert lines == ["Validation: 2 errors, 0 warnings (VAL-DA 1, VAL-TM 1)"]
    assert "1999" not in caplog.text and "23:59" not in caplog.text


# ── TC-VAL-13 ────────────────────────────────────────────────────────────────

def test_TC_VAL_13_the_diagnostics_section_names_rules_never_values(
        tmp_path, lenient):
    """AC-046-17 — severity, rule and location; bounded; values left out."""
    ds = _grey()
    for n in range(validation.REPORT_LINES + 5):
        ds.add(DataElement(Tag(0x0009, 0x1000 + n), "LO", "x"))
    ds.add(DataElement(0x00090010, "LO", "VENDOR"))
    raw(ds, 0x00080020, "DA", b"1999.12.31")
    del ds[0x00090010]
    result = validate(reread(ds, tmp_path))
    lines = result.report_lines()
    report = diagnostics_report({}, lines)
    section = report.split("Validation:\n", 1)[1]
    assert "Error VAL-DA (0008,0020)" in section
    assert "1999" not in section
    assert len(lines) == validation.REPORT_LINES + 2
    assert lines[-1] == "… 6 more not listed"


def test_TC_VAL_13b_no_findings_is_said_not_left_out(tmp_path):
    """AC-046-17, AC-046-13 — an empty result names what was not checked."""
    lines = validate(reread(_grey(), tmp_path)).report_lines()
    assert lines == [f"No findings from 22 rules (not checked: {validation.NOT_CHECKED})."]
    assert "Validation:\n" + lines[0] in diagnostics_report({}, lines)


# ── TC-VAL-14 ────────────────────────────────────────────────────────────────

def test_TC_VAL_14_ybr_full_422_stores_two_values_per_pixel(tmp_path):
    """SRS-046 PIX-04 — native YBR_FULL_422 at its true length is not short."""
    ds = conforming(factory.ds_ybr())
    ds.PhotometricInterpretation = "YBR_FULL_422"
    ds.BitsAllocated = ds.BitsStored = 8
    ds.HighBit = 7
    ds.PixelData = bytes(ds.Rows * ds.Columns * 2)
    assert validate(reread(ds, tmp_path)).findings == []

    ds.PixelData = bytes(ds.Rows * ds.Columns * 2 - 4)
    assert rules(validate(reread(ds, tmp_path))) == ["PIX-04"]


def test_TC_VAL_14b_pixel_data_cut_short_by_the_end_of_the_file(tmp_path):
    """SRS-046 PIX-04 — a file that ends early holds less than it declares."""
    path = write(_grey(), tmp_path / "f.dcm")
    path.write_bytes(path.read_bytes()[:-62])
    read = pydicom.dcmread(str(path), force=True)
    result = validate(read)
    assert rules(result) == ["PIX-04"]
    finding = result.findings[0]
    assert finding.severity == ERROR
    assert "cut short" in finding.message and "of 128 declared" in finding.message


@pytest.mark.parametrize("name, expected", [
    ("SC_ybr_full_422_uncompressed.dcm", []),
    ("MR_truncated.dcm", ["PIX-04"]),
])
def test_TC_VAL_14c_pydicom_sample_files(name, expected):
    """SRS-046 PIX-04 — the two pydicom sample files the review used."""
    from pydicom.data import get_testdata_file
    try:
        path = get_testdata_file(name, download=False)
    except Exception:                               # noqa: BLE001
        path = None
    if path is None:
        pytest.skip(f"{name} is not bundled with this pydicom")
    found = [f for f in validate(pydicom.dcmread(path, force=True)).findings
             if f.rule.startswith("PIX")]
    assert [f.rule for f in found] == expected


# ── TC-VAL-15 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("stored", ["file", "memory"])
def test_TC_VAL_15_a_person_name_is_checked_as_one_value(tmp_path, lenient, stored):
    """SRS-046 VAL-LEN — a PN's component groups are measured whole."""
    ds = _grey()
    ds.PatientName = "Virtanen^Matti"
    ds.OtherPatientNames = ["Äyräpää^Ölli", "Doe^John"]
    read = reread(ds, tmp_path) if stored == "file" else ds
    assert validate(read).findings == []

    ds = _grey()
    ds.PatientName = "V" * 70 + "^Matti"
    read = reread(ds, tmp_path) if stored == "file" else ds
    result = validate(read)
    assert [(f.rule, f.location) for f in result.findings] == [("VAL-LEN", "(0010,0010)")]
