"""TEST_CASES §3.1 — Pure logic, module-level helpers (Unit).

No ``QApplication``. Covers:
  format_value          TC-FMT-01 .. TC-FMT-07
  tag_str               TC-TSTR-01
  value_to_edit_str     TC-VES-01, TC-VES-02
  _lenient_float        TC-LF-01 .. TC-LF-03
  is_na / _has_na      TC-ISNA-01, TC-ISNA-02
  parse_sector_value   TC-PSV-01 .. TC-PSV-04
  set_element_value    TC-SEV-01 .. TC-SEV-03
  parse_edit_str        TC-PARSE-01 .. TC-PARSE-20
  natural_key          TC-NKEY-01, TC-NKEY-02
  is_browsable         TC-BROW-01 .. TC-BROW-04

Each test names the TC id and the acceptance criteria it traces.
"""

from __future__ import annotations

import pytest
from pydicom.dataelem import DataElement
from pydicom.dataset import Dataset
from pydicom.multival import MultiValue
from pydicom.sequence import Sequence

from dicomviewer.core.paths import is_browsable, natural_key
from dicomviewer.core.values import (
    format_value, tag_str, value_to_edit_str, _lenient_float,
    is_na, _has_na, parse_sector_value, set_element_value, parse_edit_str,
    NA_VALUE,
)


def _elem(tag, vr, raw_value):
    """Build a DataElement and force its stored value, bypassing VR coercion."""
    e = DataElement(tag, vr, None)
    e._value = raw_value
    return e


# ── format_value() — SRS-011 ─────────────────────────────────────────────────

def test_TC_FMT_01_pixel_data_byte_count():
    """TC-FMT-01 — Pixel Data renders as byte-count summary (AC-011-1)."""
    e = DataElement(0x7FE00010, "OW", b"\x00" * 4096)
    assert format_value(e) == "[Pixel Data: 4,096 bytes]"


@pytest.mark.parametrize("vr", ["OB", "OW", "OD", "OF", "OL", "OV", "UN"])
def test_TC_FMT_02_binary_vr_byte_count(vr):
    """TC-FMT-02 — Binary-VR element renders as byte-count summary (AC-011-2)."""
    e = _elem(0x00410010, vr, b"\x00" * 1234)
    assert format_value(e) == "[Binary: 1,234 bytes]"


def test_TC_FMT_03_sequence_item_count_singular_plural():
    """TC-FMT-03 — SQ renders as item count with singular/plural (AC-011-3)."""
    one = DataElement(0x00082112, "SQ", Sequence([Dataset()]))
    three = DataElement(0x00082112, "SQ", Sequence([Dataset(), Dataset(), Dataset()]))
    assert format_value(one) == "[Sequence: 1 item]"
    assert format_value(three) == "[Sequence: 3 items]"


def test_TC_FMT_04_ordinary_value_stringified():
    """TC-FMT-04 — Ordinary value renders as its string form (AC-011-4)."""
    assert format_value(DataElement(0x0008103E, "LO", "ACME Hospital")) == "ACME Hospital"
    assert format_value(DataElement(0x00280010, "US", 42)) == "42"


def test_TC_FMT_05_overlong_value_truncated():
    """TC-FMT-05 — Over-long value truncated to 200 chars plus ellipsis (AC-011-5)."""
    out = format_value(DataElement(0x00184000, "LT", "x" * 500))
    assert len(out) == 201
    assert out[:200] == "x" * 200
    assert out[200] == "…"


def test_TC_FMT_06a_binary_len_undeterminable_reports_zero(app_module):
    """TC-FMT-06 (a) — binary element whose length is undeterminable → size 0, no raise."""
    import factory
    e = factory.bad_element("undecodable_un")            # tag (7FE0,0010), VR OW
    assert format_value(e) == "[Pixel Data: 0 bytes]"


def test_TC_FMT_06b_binary_value_falsy_reports_zero():
    """TC-FMT-06 (a) — non-Pixel-Data binary VR with falsy value → [Binary: 0 bytes]."""
    e = _elem(0x00410010, "OB", None)
    assert format_value(e) == "[Binary: 0 bytes]"


def test_TC_FMT_06c_sq_len_raises_propagates():
    """TC-FMT-06 (b) — SQ whose value.__len__ raises propagates out of format_value.

    The SQ branch (dicomviewer/core/values.py) computes ``len(element.value)`` with no try/except,
    unlike the Pixel-Data / binary branches — see TC-TREE-10.
    """
    import factory
    e = factory.bad_element("sq_len_raises")
    with pytest.raises(Exception):
        format_value(e)


def test_TC_FMT_07_unstringifiable_value_reads_unreadable():
    """TC-FMT-07 — value that cannot be stringified renders as <unreadable> (AC-011-7)."""
    class Boom:
        def __str__(self):
            raise RuntimeError("nope")

    e = _elem(0x00184000, "LT", Boom())
    assert format_value(e) == "<unreadable>"


# ── tag_str() — SRS-010 ──────────────────────────────────────────────────────

def test_TC_TSTR_01_tag_formatting():
    """TC-TSTR-01 — Tag formats as (GGGG,EEEE) uppercase hex (AC-010-2)."""
    from pydicom.tag import Tag
    assert tag_str(Tag(0x0010, 0x0010)) == "(0010,0010)"
    assert tag_str(Tag(0x7FE0, 0x0010)) == "(7FE0,0010)"
    assert tag_str(Tag(0x3F93, 0x101F)) == "(3F93,101F)"


# ── value_to_edit_str() — SRS-017 ────────────────────────────────────────────

def test_TC_VES_01_multivalue_joins_on_backslash():
    """TC-VES-01 — Multi-value joins on backslash (AC-017-3)."""
    mv = MultiValue(float, [1.5, 2.5, 3.0])
    assert value_to_edit_str(mv) == "1.5\\2.5\\3.0"


def test_TC_VES_02_none_becomes_empty_string():
    """TC-VES-02 — None becomes the empty string (AC-017-3)."""
    assert value_to_edit_str(None) == ""


# ── _lenient_float() — SRS-019 ───────────────────────────────────────────────

def test_TC_LF_01_comma_decimal_accepted():
    """TC-LF-01 — Comma decimal separator is accepted (AC-019-5)."""
    r = _lenient_float("1,5")
    assert r == 1.5 and isinstance(r, float)


def test_TC_LF_02_plain_dotted_float_unaffected():
    """TC-LF-02 — Plain dotted float is unaffected (AC-019-5)."""
    assert _lenient_float("1.5") == 1.5
    assert _lenient_float("-3") == -3.0
    assert _lenient_float("2e3") == 2000.0


@pytest.mark.parametrize("bad", ["abc", "1,2,3"])
def test_TC_LF_03_non_numeric_raises(bad):
    """TC-LF-03 — Non-numeric text raises ValueError (AC-019-5)."""
    with pytest.raises(ValueError):
        _lenient_float(bad)


# ── is_na() / _has_na() — SRS-020 ───────────────────────────────────────────

@pytest.mark.parametrize("value,expected", [
    ("n/a", True), ("N/A", True), (" N/a ", True),
    ("na", False), ("5", False), ("", False),
])
def test_TC_ISNA_01_scalar_marker(value, expected):
    """TC-ISNA-01 — Scalar marker recognised case/whitespace-insensitively (AC-020-1)."""
    assert is_na(value) is expected


@pytest.mark.parametrize("value,expected", [
    ([1, 2, "n/a"], True), (["N/A"], True), ([1, 2, 3], False), ("n/a", True),
])
def test_TC_ISNA_02_has_na_scans_multivalue(value, expected):
    """TC-ISNA-02 — _has_na detects a marker anywhere in a multi-value (AC-020-1/3)."""
    assert _has_na(value) is expected


# ── parse_sector_value() — SRS-020 / SRS-030 / SRS-031 ──────────────────────

@pytest.mark.parametrize("value,expected", [("85", 85.0), ("85.4", 85.4), (85, 85.0)])
def test_TC_PSV_01_numeric_string_to_float(value, expected):
    """TC-PSV-01 — Numeric string parses to float (AC-030-7)."""
    r = parse_sector_value(value)
    assert r == expected and isinstance(r, float)


@pytest.mark.parametrize("value", ["n/a", " N/A "])
def test_TC_PSV_02_na_marker_preserved(value):
    """TC-PSV-02 — n/a marker returns the fixed NA_VALUE literal, not normalised (AC-020-6)."""
    r = parse_sector_value(value)
    assert r == NA_VALUE == "n/a"
    assert not isinstance(r, float)


def test_TC_PSV_03_no_value_result_is_caller_guard():
    """TC-PSV-03 — the "no value" result comes from the caller's guard, not this function."""
    with pytest.raises(TypeError):
        parse_sector_value(None)
    with pytest.raises(ValueError):
        parse_sector_value("")


@pytest.mark.parametrize("value", ["eighty", "1,2,3"])
def test_TC_PSV_04_unconvertible_value_raises(value):
    """TC-PSV-04 — unconvertible sector value raises ValueError (caught by the caller loop)."""
    with pytest.raises(ValueError):
        parse_sector_value(value)


# ── set_element_value() — SRS-020 · regression against Q2 ────────────────────

def test_TC_SEV_01_marker_free_uses_validated_path():
    """TC-SEV-01 — Marker-free value uses the normal validated path (AC-020-5)."""
    e = DataElement(0x00281050, "DS", None)
    set_element_value(e, [40, 400])
    assert [float(x) for x in e.value] == [40.0, 400.0]


def test_TC_SEV_02_na_in_numeric_vr_bypasses_validation():
    """TC-SEV-02 — n/a in a numeric VR bypasses validation via _value (AC-020-2/4, finding Q2)."""
    e = DataElement(0x00281050, "DS", "100")
    set_element_value(e, "n/a")            # must not raise
    assert e._value == "n/a"
    assert e.value == "n/a"


def test_TC_SEV_03_mixed_numeric_and_marker_multivalue():
    """TC-SEV-03 — mixed numeric + marker multi-value assigned as str, validation bypassed (AC-020-3)."""
    # The realistic upstream value is what parse_edit_str produces: an all-str
    # MultiValue with the marker preserved.
    value = parse_edit_str("1\\n/a\\3", "DS")
    set_element_value(e := DataElement(0x00281050, "DS", None), value)
    parts = list(e.value)
    assert len(parts) == 3
    assert all(isinstance(p, str) for p in parts)
    assert "n/a" in parts


# ── parse_edit_str() — SRS-019 (all AC) + known-deviation regressions ────────

def test_TC_PARSE_01_splits_on_backslash_and_strips():
    """TC-PARSE-01 — Splits on backslash, strips each part (AC-019-1)."""
    r = parse_edit_str(" a \\ b \\c ", "LO")
    assert list(r) == ["a", "b", "c"]


@pytest.mark.parametrize("vr", ["DS", "FL", "FD"])
def test_TC_PARSE_02_float_vrs_convert_to_float(vr):
    """TC-PARSE-02 — DS/FL/FD parts convert to float (AC-019-2)."""
    r = parse_edit_str("1.25\\2.5", vr)
    assert list(r) == [1.25, 2.5]
    assert all(isinstance(x, float) for x in r)


@pytest.mark.parametrize("vr", ["IS", "SL", "SS", "UL", "US", "SV", "UV"])
def test_TC_PARSE_03_int_vrs_convert_to_int(vr):
    """TC-PARSE-03 — IS/SL/SS/UL/US/SV/UV parts convert to int (AC-019-3)."""
    r = parse_edit_str("3\\4", vr)
    assert list(r) == [3, 4]
    assert all(isinstance(x, int) for x in r)


@pytest.mark.parametrize("vr", ["PN", "LO", "UI", "DA"])
def test_TC_PARSE_04_other_vrs_keep_str(vr):
    """TC-PARSE-04 — Other VRs keep parts as str (AC-019-4)."""
    r = parse_edit_str("A\\B", vr)
    assert list(r) == ["A", "B"]
    assert all(isinstance(x, str) for x in r)


def test_TC_PARSE_05_float_vr_accepts_comma_decimal():
    """TC-PARSE-05 — Float VR accepts comma decimal (AC-019-5/6)."""
    assert parse_edit_str("1,5", "DS") == 1.5


def test_TC_PARSE_06_single_part_is_scalar():
    """TC-PARSE-06 — Single part yields a scalar, not a list (AC-019-6)."""
    assert parse_edit_str("7", "IS") == 7
    assert parse_edit_str("solo", "LO") == "solo"


def test_TC_PARSE_07_multivalue_typed_by_first_part():
    """TC-PARSE-07 — Two-plus parts yield a multi-value typed by the first part (AC-019-7)."""
    r = parse_edit_str("1\\2\\3", "DS")
    assert list(r) == [1.0, 2.0, 3.0]
    assert all(isinstance(x, float) for x in r)


def test_TC_PARSE_08_multivalue_with_marker_typed_str():
    """TC-PARSE-08 — Multi-value containing the marker is typed str (AC-019-7)."""
    r = parse_edit_str("1\\n/a\\3", "DS")
    parts = list(r)
    assert len(parts) == 3
    assert all(isinstance(p, str) for p in parts)
    assert "n/a" in parts


@pytest.mark.parametrize("text,expected", [
    ("", ""),
    ("\\", ""),
    ("\\\\", ""),
    ("1\\2", [1.0, 2.0]),
])
def test_TC_PARSE_09_numeric_vr_discards_empty_parts(text, expected):
    """TC-PARSE-09 — Numeric VR discards empty parts; all-empty → empty string (AC-019-8)."""
    r = parse_edit_str(text, "DS")
    if expected == "":
        assert r == ""
    else:
        assert list(r) == expected


def test_TC_PARSE_10_non_numeric_vr_retains_empty_parts():
    """TC-PARSE-10 — Non-numeric VR retains empty parts (AC-019-9)."""
    r = parse_edit_str("\\", "LO")
    assert list(r) == ["", ""]


@pytest.mark.parametrize("vr,text,token", [("IS", "abc", "abc"), ("FD", "x", "x")])
def test_TC_PARSE_11_unconvertible_text_raises(vr, text, token):
    """TC-PARSE-11 — Unconvertible text for the VR raises with the conversion error (AC-019-10).

    The VR name itself is added by ``TagEditDialog._on_accept`` when it surfaces
    the "Invalid Value" dialog (covered by a §3.4 widget test); ``parse_edit_str``
    itself raises the bare conversion ``ValueError``.
    """
    with pytest.raises(ValueError) as exc:
        parse_edit_str(text, vr)
    assert token in str(exc.value)


def test_TC_PARSE_12_na_into_integer_vr():
    """TC-PARSE-12 — n/a into an integer VR (Q6). Asserts the post-fix target; xfail today."""
    assert parse_edit_str("n/a", "IS") == "n/a"


def test_TC_PARSE_13_na_into_text_numeric_vr_accepted():
    """TC-PARSE-13 — n/a into DS is accepted as the marker string (AC-020-2)."""
    assert parse_edit_str("n/a", "DS") == "n/a"


@pytest.mark.parametrize("vr", ["FL", "FD", "US", "SS", "UL", "SL", "UV", "SV"])
def test_TC_PARSE_14_na_refused_for_binary_numeric_vrs(vr):
    """TC-PARSE-14 — n/a is refused where the VR is a binary number (AC-020-2).

    Accepted, it could not be written: every later save failed, edits to other
    elements included.
    """
    with pytest.raises(ValueError, match=vr):
        parse_edit_str("n/a", vr)
    with pytest.raises(ValueError):
        parse_edit_str("1\\n/a", vr)


@pytest.mark.parametrize("vr,low,high", [
    ("US", 0, 65535), ("SS", -32768, 32767),
    ("UL", 0, 2**32 - 1), ("SL", -2**31, 2**31 - 1),
    ("UV", 0, 2**64 - 1), ("SV", -2**63, 2**63 - 1),
    ("IS", -2**31, 2**31 - 1),
])
def test_TC_PARSE_15_integer_vrs_refuse_values_outside_their_range(vr, low, high):
    """TC-PARSE-15 — the range ends are accepted; one beyond either end is refused."""
    assert parse_edit_str(str(low), vr) == low
    assert parse_edit_str(str(high), vr) == high
    for outside in (low - 1, high + 1):
        with pytest.raises(ValueError, match="outside the range"):
            parse_edit_str(str(outside), vr)


@pytest.mark.parametrize("vr,text", [
    ("DS", "inf"), ("DS", "nan"), ("DS", "1e400"), ("FL", "1e39"), ("FL", "-1e39"),
])
def test_TC_PARSE_16_float_vrs_refuse_values_they_cannot_store(vr, text):
    """TC-PARSE-16 — DS holds a finite decimal only; FL nothing beyond single precision."""
    with pytest.raises(ValueError):
        parse_edit_str(text, vr)
    assert parse_edit_str("3.4e38", "FL") == 3.4e38
    assert parse_edit_str("1e39", "FD") == 1e39



# ── TC-PARSE-17 .. 20 — an untouched value round-trips (audit P1 item 7) ────

@pytest.mark.parametrize("vr", ["LT", "ST", "UT"])
def test_TC_PARSE_17_single_valued_text_keeps_backslashes_and_leading_spaces(vr):
    """TC-PARSE-17 — LT/ST/UT hold one value; a backslash is part of it (AC-019-12)."""
    text = "  Path C:\\data \\ note  "
    assert parse_edit_str(text, vr) == "  Path C:\\data \\ note"
    assert parse_edit_str(r"https://host/a\b ", "UR") == r"https://host/a\b"


@pytest.mark.parametrize("text", ["1.10", "-0.500", "1.2e-05", "+3", "0.12345678901234"])
def test_TC_PARSE_18_ds_and_is_keep_the_text_typed(text):
    """TC-PARSE-18 — DS (and IS) keep their text, so OK on an untouched value
    writes it back unchanged rather than re-formatted through a float (AC-019-13)."""
    value = parse_edit_str(text, "DS")
    assert str(value) == text
    assert value == float(text)
    assert str(parse_edit_str("007", "IS")) == "007"
    assert parse_edit_str("007", "IS") == 7
    assert [str(v) for v in parse_edit_str("1.10\\2.50", "DS")] == ["1.10", "2.50"]
    assert str(parse_edit_str("1,50", "DS")) == "1.50"


@pytest.mark.parametrize("vr,text", [
    ("DS", "12345678901234567"),    # 17 characters
    ("DS", "1_000"), ("DS", "1.5.2"), ("DS", "0x10"),
    ("IS", "1234567890123"),        # 13 characters
    ("IS", "1_000"), ("IS", "1.0"),
])
def test_TC_PARSE_19_ds_and_is_refuse_text_they_cannot_store(vr, text):
    """TC-PARSE-19 — longer than the VR allows, or not its number syntax (AC-019-13)."""
    with pytest.raises(ValueError):
        parse_edit_str(text, vr)


def test_TC_PARSE_20_at_accepts_the_form_it_is_shown_in():
    """TC-PARSE-20 — AT parses (gggg,eeee) as the tree shows it (AC-019-14)."""
    assert parse_edit_str("(0010,0010)", "AT") == 0x00100010
    assert parse_edit_str("0010,0020", "AT") == 0x00100020
    assert parse_edit_str("00280010", "AT") == 0x00280010
    assert list(parse_edit_str("(0010,0010)\\(7fe0,0010)", "AT")) == [0x00100010, 0x7FE00010]
    assert value_to_edit_str(parse_edit_str("(0010,0010)", "AT")) == "(0010,0010)"
    with pytest.raises(ValueError, match="gggg,eeee"):
        parse_edit_str("PatientName", "AT")

# ── natural_key() — SRS-008 ─────────────────────────────────────────────────

def test_TC_NKEY_01_number_aware_ordering():
    """TC-NKEY-01 — Number-aware ordering: file2 before file10 (AC-008-6)."""
    names = ["file10", "file2", "file1", "file20"]
    assert sorted(names, key=natural_key) == ["file1", "file2", "file10", "file20"]


def test_TC_NKEY_02_mixed_alpha_numeric_case_folded():
    """TC-NKEY-02 — Mixed alpha/numeric segments; alpha runs compared case-folded (AC-008-6)."""
    names = ["IMG_9", "img_10", "IMG_1", "scan", "scan2"]
    ordered = sorted(names, key=natural_key)
    assert ordered == ["IMG_1", "IMG_9", "img_10", "scan", "scan2"]


# ── is_browsable() — SRS-008 ────────────────────────────────────────────────

@pytest.mark.parametrize("name", ["a.dcm", "a.DCM", "a.Dicom", "a.DICOM"])
def test_TC_BROW_01_dicom_extensions_any_case(name):
    """TC-BROW-01 — .dcm / .dicom in any case are browsable (AC-008-1)."""
    assert is_browsable(name) is True


@pytest.mark.parametrize("name", ["IM000001", "scan"])
def test_TC_BROW_02_extensionless_browsable(name):
    """TC-BROW-02 — Extensionless files are browsable (AC-008-2)."""
    assert is_browsable(name) is True


@pytest.mark.parametrize("name", [".DS_Store", ".hidden", ".a.dcm"])
def test_TC_BROW_03_dotfiles_excluded(name):
    """TC-BROW-03 — Dotfiles are excluded (AC-008-3)."""
    assert is_browsable(name) is False


@pytest.mark.parametrize("name", ["notes.txt", "report.docx", "archive.zip"])
def test_TC_BROW_04_unrelated_extensions_excluded(name):
    """TC-BROW-04 — Unrelated extensions are excluded (AC-008-1 by exclusion).
    Images and PDFs are listed since SRS-068 (TC-PLAIN-01)."""
    assert is_browsable(name) is False



# ── TC-FLAG-01 ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("raw,expected", [
    ("1", True), ("true", True), (" Yes ", True), ("ON", True),
    ("0", False), ("off", False), ("maybe", False), ("", False), (None, False),
])
def test_TC_FLAG_01_one_switch_vocabulary(raw, expected):
    """Editing and diagnostics read their switches through one definition
    (audit P3 item 21); both kept their own copy of the same set before."""
    from dicomviewer.core.flags import FALSY, TRUTHY, is_truthy
    assert is_truthy(raw) is expected
    assert not TRUTHY & FALSY
