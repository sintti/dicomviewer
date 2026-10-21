"""TEST_CASES §3.4 — TagEditDialog (Widget).

Headless QApplication. The dialog is instantiated directly with a synthetic
DataElement; ``.exec()`` is never called — ``_setup_ui`` / ``_on_accept`` /
``get_result_value`` are driven directly.

TC-TED-01 .. TC-TED-12.
"""

from __future__ import annotations

import json
import types

import pytest
from pydicom import Dataset, Sequence
from pydicom.dataelem import DataElement
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QLineEdit, QPlainTextEdit, QLabel, QDialogButtonBox

from dicomviewer.ui.tag_edit_dialog import TagEditDialog

pytestmark = pytest.mark.usefixtures("qapp")

EM_DASH = "—"


def _ok_button(d):
    return d.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)


def _labels_text(d):
    return [lbl.text() for lbl in d.findChildren(QLabel)]


def _sq_elem(n_items=2):
    items = []
    for i in range(n_items):
        it = Dataset()
        it.PatientName = f"DOE^{i}"
        it.PatientID = str(i)
        items.append(it)
    return DataElement(0x00082112, "SQ", Sequence(items))


# ── TC-TED-01 ────────────────────────────────────────────────────────────────

def test_TC_TED_01_string_vr_fields_prefill_accept():
    """TC-TED-01 — non-binary/non-SQ VR: fields shown, value pre-filled, edit accepted."""
    elem = DataElement(0x00100010, "PN", "DOE^JANE")
    d = TagEditDialog(elem)
    assert d.windowTitle() == f"Edit (0010,0010) {EM_DASH} {elem.keyword or elem.name}"
    assert EM_DASH in d.windowTitle()

    line = d.findChild(QLineEdit)
    assert line is not None
    assert line.text() == "DOE^JANE"                        # AC-017-3 pre-fill

    # tag / VR / description shown as (read-only) labels
    texts = _labels_text(d)
    assert "(0010,0010)" in texts and "PN" in texts

    line.setText("DOE^JOHN")
    d._on_accept()
    assert d.get_result_value() == "DOE^JOHN"               # AC-017-4


# ── TC-TED-02 ────────────────────────────────────────────────────────────────

def test_TC_TED_02_multivalue_prefills_backslash_joined():
    """TC-TED-02 — multi-valued element pre-fills backslash-joined (AC-017-3)."""
    d = TagEditDialog(DataElement(0x00280030, "DS", [0.25, 0.25]))
    assert d.findChild(QLineEdit).text() == "0.25\\0.25"


# ── TC-TED-03 ────────────────────────────────────────────────────────────────

def test_TC_TED_03_binary_vr_message_no_field_ok_disabled():
    """TC-TED-03 — binary VR / Pixel Data: byte-count message, no field, OK disabled."""
    d = TagEditDialog(DataElement(0x7FE00010, "OW", b"\x00" * 524288))
    assert any(f"Binary data (524,288 bytes) {EM_DASH} not editable" == t
               for t in _labels_text(d))                    # AC-018-3
    assert d.findChild(QLineEdit) is None
    assert d.findChild(QPlainTextEdit) is None               # AC-018-3
    assert _ok_button(d).isEnabled() is False                # AC-018-4


# ── TC-TED-04 ────────────────────────────────────────────────────────────────

def test_TC_TED_04_sq_vr_json_text_area_prefilled():
    """TC-TED-04 — SQ VR: DICOM-JSON text area pre-filled (AC-021-1/2)."""
    d = TagEditDialog(_sq_elem(2))
    area = d.findChild(QPlainTextEdit)
    assert area is not None
    assert area.minimumHeight() >= 320                       # AC-021-1
    parsed = json.loads(area.toPlainText())
    assert isinstance(parsed, list) and len(parsed) == 2     # AC-021-2
    assert "\n  " in area.toPlainText()                      # 2-space indent
    # Q3: the platform's fixed-pitch face, not a hardcoded macOS one. Asserted
    # on the request rather than the resolved family, which depends on the
    # fonts the machine (or the offscreen platform) happens to have.
    assert area.font().fixedPitch() is True
    assert area.font().styleHint() == QFont.StyleHint.Monospace


# ── TC-TED-05 ────────────────────────────────────────────────────────────────

def test_TC_TED_05_unserialisable_sequence_shows_error_comment():
    """TC-TED-05 — unserialisable sequence pre-fills an error comment, still opens (AC-021-3)."""
    bad = Dataset()
    bad.to_json = types.MethodType(
        lambda self, *a, **k: (_ for _ in ()).throw(RuntimeError("cannot encode")), bad)
    elem = DataElement(0x00082112, "SQ", Sequence([bad]))
    d = TagEditDialog(elem)                                  # must not raise
    area = d.findChild(QPlainTextEdit)
    text = area.toPlainText()
    assert "Error serializing sequence" in text
    with pytest.raises(json.JSONDecodeError):
        json.loads(text)                                     # present but not valid JSON


# ── TC-TED-06 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("n_objects", [3, 0])
def test_TC_TED_06_sq_accept_valid_array_rebuilds_sequence(n_objects):
    """TC-TED-06 — SQ accept: valid JSON array rebuilds the sequence, incl. [] (AC-021-4)."""
    d = TagEditDialog(_sq_elem(1))
    objs = []
    for i in range(n_objects):
        src = Dataset()
        src.PatientName = f"NEW^{i}"
        objs.append(json.loads(src.to_json()))
    d.findChild(QPlainTextEdit).setPlainText(json.dumps(objs))
    d._on_accept()
    result = d.get_result_value()
    assert isinstance(result, Sequence)
    assert len(result) == n_objects
    assert all(isinstance(x, Dataset) for x in result)


# ── TC-TED-07 ────────────────────────────────────────────────────────────────

def test_TC_TED_07_sq_accept_non_array_warns_stays_open(qmb):
    """TC-TED-07 — SQ accept: non-array top-level JSON warns and stays open (AC-021-5)."""
    calls = qmb(None)
    d = TagEditDialog(_sq_elem(2))
    d.findChild(QPlainTextEdit).setPlainText('{"not": "an array"}')
    d._on_accept()
    assert any(c[0] == "warning" and c[1][1] == "Invalid JSON" for c in calls)
    assert d.get_result_value() is None


# ── TC-TED-08 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text", ["not json at all", '[{"nonsense":1}]'])
def test_TC_TED_08_sq_accept_bad_entries_warn_stay_open(qmb, text):
    """TC-TED-08 — SQ accept: non-JSON / bad DICOM-JSON entries warn and stay open (AC-021-6)."""
    calls = qmb(None)
    d = TagEditDialog(_sq_elem(1))
    d.findChild(QPlainTextEdit).setPlainText(text)
    d._on_accept()
    assert any(c[0] == "warning" and c[1][1] == "Invalid JSON" for c in calls)
    assert d.get_result_value() is None


# ── TC-TED-09 ────────────────────────────────────────────────────────────────

def test_TC_TED_09_non_sq_accept_unparseable_warns_names_vr(qmb):
    """TC-TED-09 — non-SQ accept: unparseable text warns, names the VR, stays open (AC-019-10)."""
    calls = qmb(None)
    d = TagEditDialog(DataElement(0x00280010, "US", 512))
    d.findChild(QLineEdit).setText("abc")
    d._on_accept()
    warn = [c for c in calls if c[0] == "warning"]
    assert warn and warn[0][1][1] == "Invalid Value"
    assert "US" in warn[0][1][2]
    assert d.get_result_value() is None


# ── TC-TED-10 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("elem", [
    DataElement(0x00100010, "PN", "A^B"),
    DataElement(0x7FE00010, "OW", b"\x00" * 16),
    _sq_elem(1),
])
def test_TC_TED_10_cancel_at_every_branch_returns_none(elem):
    """TC-TED-10 — cancel at every VR branch: result is None, no exception (AC-017-5)."""
    d = TagEditDialog(elem)
    d.reject()
    assert d.get_result_value() is None


# ── TC-TED-11 ────────────────────────────────────────────────────────────────

def test_TC_TED_11_title_uses_em_dash_and_description():
    """TC-TED-11 — title uses an em dash and the element description (AC-017-1).

    The spec doc illustrates the description as "Series Description" (the
    element's ``.name``); the implementation uses ``.keyword``. AC-017-1 only
    constrains the format and the em-dash separator, both asserted here.
    """
    elem = DataElement(0x0008103E, "LO", "AX T2")
    d = TagEditDialog(elem)
    assert d.windowTitle() == f"Edit (0008,103E) {EM_DASH} {elem.keyword or elem.name}"
    assert "--" not in d.windowTitle()
    assert " - " not in d.windowTitle()


# ── TC-TED-12 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("vr,value", [
    ("LT", " Path C:\\data \\ note"),
    ("UT", "first\\second"),
    ("DS", "1.10"),
    ("DS", ["1.10", "2.50"]),
    ("IS", "007"),
    ("AT", 0x00100010),
])
def test_TC_TED_12_ok_on_an_untouched_value_changes_nothing(vr, value):
    """TC-TED-12 — pressing OK without editing returns the value as it was (AC-019-13).

    Before audit P1 item 7 the LT was split into three values, the DS became
    1.1, and the AT could not be read back at all.
    """
    elem = DataElement(0x00091010, vr, value)
    d = TagEditDialog(elem)
    before = d.findChild(QLineEdit).text()
    d._on_accept()
    elem.value = d.get_result_value()
    reopened = TagEditDialog(elem)
    assert reopened.findChild(QLineEdit).text() == before
