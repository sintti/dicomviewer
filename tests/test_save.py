"""TEST_CASES §3.12 — DicomViewerApp saving (Integration).

Temp files via tmp_path; written files re-read with a fresh pydicom.dcmread.
``qfd`` stubs the save dialog; ``qmb`` records QMessageBox.critical.

TC-SAVE-01 .. TC-SAVE-16.
"""

from __future__ import annotations

import hashlib
import json
import os

import pydicom
import pytest
from pydicom import Sequence
from pydicom.dataelem import DataElement
from PyQt6.QtWidgets import QDialog, QFileDialog

import main
from main import DicomViewerApp, _set_element_value
from factory import ds_flat_multivr, ds_min, ds_topcon

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")

BULLET = "•"


# ── helpers ──────────────────────────────────────────────────────────────────

def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    return a


def _save_ds(ds, path):
    ds.save_as(str(path), enforce_file_format=False)
    return str(path)


def _fake_dialog(monkeypatch, value, accepted=True):
    code = QDialog.DialogCode.Accepted if accepted else QDialog.DialogCode.Rejected

    class _D:
        def __init__(self, element, parent=None):
            pass

        def exec(self):
            return code

        def get_result_value(self):
            return value

    monkeypatch.setattr(main, "TagEditDialog", _D)


def _row(app, tag_text):
    root = app.tag_tree.invisibleRootItem()
    for i in range(root.childCount()):
        if root.child(i).text(0) == tag_text:
            return root.child(i)
    raise AssertionError(f"no row {tag_text}")


def _md5(path):
    return hashlib.md5(open(path, "rb").read()).hexdigest()


# ── TC-SAVE-01 ───────────────────────────────────────────────────────────────

def test_TC_SAVE_01_save_with_no_current_path_falls_through_to_save_as(qtbot, tmp_path, qfd):
    app = _app(qtbot)
    app._dataset = ds_min()
    assert app.current_file is None
    out = tmp_path / "new.dcm"
    qfd(out)

    app.save_file()

    assert out.exists()
    assert app.current_file == str(out)


# ── TC-SAVE-02 ───────────────────────────────────────────────────────────────

def test_TC_SAVE_02_save_with_no_dataset_does_nothing(qtbot, monkeypatch):
    calls = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (calls.append(1), ("", ""))[1]))
    app = _app(qtbot)
    app.save_file()                              # no dataset -> immediate return
    assert calls == []


# ── TC-SAVE-03 ───────────────────────────────────────────────────────────────

def test_TC_SAVE_03_save_actions_disabled_until_load(qtbot, tmp_path):
    app = _app(qtbot)
    assert app.save_action.isEnabled() is False
    assert app.save_as_action.isEnabled() is False

    app.load_file(_save_ds(ds_min(), tmp_path / "a.dcm"))
    assert app.save_action.isEnabled() is True
    assert app.save_as_action.isEnabled() is True


# ── TC-SAVE-04 (EXPECTED-FAIL Q7) ──────────────────────────────────────────

@pytest.mark.xfail(
    strict=True,
    reason="SRS-034 Known deviation 2 / finding Q7: save_action is not gated on "
    "_modified, so Save on a loaded-but-untouched file runs _write_dataset and "
    "rewrites the original for no reason. Target after fix: Save on an unmodified "
    "file is a no-op (or the action is disabled).",
)
def test_TC_SAVE_04_save_on_unmodified_file_is_noop(qtbot, tmp_path, monkeypatch):
    app = _app(qtbot)
    app.load_file(_save_ds(ds_min(), tmp_path / "a.dcm"))
    assert app._modified is False
    calls = []
    monkeypatch.setattr(app, "_write_dataset", lambda p: calls.append(p))

    app.save_file()
    assert calls == []                           # target: nothing written


# ── TC-SAVE-05 ───────────────────────────────────────────────────────────────

def test_TC_SAVE_05_save_persists_tag_and_sector_edits(qtbot, tmp_path, qid, monkeypatch):
    qid("88", True)
    path = _save_ds(ds_topcon("rnfl"), tmp_path / "in.dcm")
    app = _app(qtbot)
    app.load_file(path)

    _fake_dialog(monkeypatch, "Edited^Patient")
    app.tag_tree.itemDoubleClicked.emit(_row(app, "(0010,0010)"), 0)     # PN edit
    app._sector_panel._on_rnfl_sector_clicked(3)                          # sector 3 -> 88

    app.save_file()

    rd = pydicom.dcmread(path, force=True)
    assert str(rd.PatientName) == "Edited^Patient"
    payload = json.loads(rd[0x3F93, 0x101F].value[1][0x3F93, 0x1023].value)
    assert float(payload["12_N"]) == 88.0


# ── TC-SAVE-06 ───────────────────────────────────────────────────────────────

def test_TC_SAVE_06_successful_save_clears_indicator_refreshes_status_recent(qtbot, tmp_path):
    path = _save_ds(ds_flat_multivr(), tmp_path / "in.dcm")
    app = _app(qtbot)
    app.load_file(path)
    app._modified = True
    app.setWindowTitle(f"{BULLET} in.dcm — DICOM Viewer")

    app.save_file()

    assert BULLET not in app.windowTitle()
    S = os.path.getsize(path)
    assert f"{S:,} bytes" in app.status_label.text()
    assert f"{len(app._dataset)} top-level tags" in app.status_label.text()
    assert app._get_recent()[0] == path


# ── TC-SAVE-07 ───────────────────────────────────────────────────────────────

def test_TC_SAVE_07_failed_save_critical_dialog_indicator_stays(qtbot, tmp_path, qmb, monkeypatch):
    calls = qmb()
    path = _save_ds(ds_flat_multivr(), tmp_path / "in.dcm")
    app = _app(qtbot)
    app.load_file(path)
    app._modified = True
    app.setWindowTitle(f"{BULLET} in.dcm — DICOM Viewer")

    monkeypatch.setattr(app._dataset, "save_as",
                        lambda *a, **k: (_ for _ in ()).throw(OSError("permission denied")))
    app.save_file()

    crit = [c for c in calls if c[0] == "critical"][-1]
    assert crit[1][1] == "Save Failed"
    assert "permission denied" in crit[1][2]
    assert BULLET in app.windowTitle()
    assert app._modified is True


# ── TC-SAVE-08 (EXPECTED-FAIL D2) ──────────────────────────────────────────

@pytest.mark.xfail(
    strict=True,
    reason="SRS-034 Known deviation 1 / finding D2: _write_dataset calls "
    "Dataset.save_as directly on the target path, so a write that fails partway "
    "leaves the original truncated/corrupted with no backup or temp file. Target "
    "after fix: write to a temp file in the same directory then os.replace onto "
    "the target, unlinking the temp on failure so the original is byte-for-byte "
    "unchanged.",
)
def test_TC_SAVE_08_interrupted_write_destroys_original(qtbot, tmp_path, qmb, monkeypatch):
    qmb()
    path = _save_ds(ds_flat_multivr(), tmp_path / "in.dcm")
    before = _md5(path)
    app = _app(qtbot)
    app.load_file(path)
    app._modified = True

    def partial_then_raise(p, *a, **k):
        with open(p, "wb") as fh:
            fh.write(b"PARTIAL-CORRUPT")
        raise OSError("write interrupted")

    monkeypatch.setattr(app._dataset, "save_as", partial_then_raise)
    app.save_file()

    assert _md5(path) == before                  # target: original intact


# ── TC-SAVE-09 ───────────────────────────────────────────────────────────────

def test_TC_SAVE_09_save_as_dialog_title_filters_prefill(qtbot, tmp_path, monkeypatch):
    cap = {}
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (cap.update(a=a), ("", ""))[1]))
    path = _save_ds(ds_min(), tmp_path / "in.dcm")
    app = _app(qtbot)
    app.load_file(path)
    app.save_file_as()

    args = cap["a"]
    assert "Save DICOM File As" in args
    filt = next(x for x in args if isinstance(x, str) and "DICOM Files" in x)
    assert "*.dcm *.dicom" in filt and "All Files (*)" in filt
    assert path in args                          # pre-filled with the current file


# ── TC-SAVE-10 ───────────────────────────────────────────────────────────────

def test_TC_SAVE_10_save_as_no_dataset_does_nothing(qtbot, monkeypatch):
    calls = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (calls.append(1), ("", ""))[1]))
    app = _app(qtbot)
    app.save_file_as()
    assert calls == []
    assert app.save_as_action.isEnabled() is False


# ── TC-SAVE-11 ───────────────────────────────────────────────────────────────

def test_TC_SAVE_11_save_as_cancelled_untouched(qtbot, tmp_path, qfd):
    path = _save_ds(ds_flat_multivr(), tmp_path / "in.dcm")
    before = _md5(path)
    app = _app(qtbot)
    app.load_file(path)
    app._modified = True
    cur = app.current_file

    qfd("")
    app.save_file_as()

    assert app.current_file == cur
    assert app._modified is True
    assert _md5(path) == before


# ── TC-SAVE-12 ───────────────────────────────────────────────────────────────

def test_TC_SAVE_12_save_as_success_retargets_and_refreshes(qtbot, tmp_path, qfd, monkeypatch):
    dir_a = tmp_path / "dirA"
    dir_a.mkdir()
    dir_b = tmp_path / "dirB"
    dir_b.mkdir()
    path = _save_ds(ds_flat_multivr(), dir_a / "in.dcm")
    app = _app(qtbot)
    app.load_file(path)
    _fake_dialog(monkeypatch, "Retarget^Name")
    app.tag_tree.itemDoubleClicked.emit(_row(app, "(0010,0010)"), 0)

    out = dir_b / "out.dcm"
    qfd(out)
    app.save_file_as()

    rd = pydicom.dcmread(str(out), force=True)
    assert str(rd.PatientName) == "Retarget^Name"
    assert app.current_file == str(out)
    assert app.windowTitle() == "out.dcm — DICOM Viewer"
    assert str(out) in app.status_label.text()
    assert app._get_recent()[0] == str(out)
    assert app._modified is False


# ── TC-SAVE-13 ───────────────────────────────────────────────────────────────

def test_TC_SAVE_13_save_as_failure_not_retargeted(qtbot, tmp_path, qfd, qmb, monkeypatch):
    calls = qmb()
    path = _save_ds(ds_flat_multivr(), tmp_path / "in.dcm")
    app = _app(qtbot)
    app.load_file(path)
    app._modified = True

    qfd(tmp_path / "bad" / "out.dcm")
    monkeypatch.setattr(app._dataset, "save_as",
                        lambda *a, **k: (_ for _ in ()).throw(OSError("no such dir")))
    app.save_file_as()

    crit = [c for c in calls if c[0] == "critical"][-1]
    assert crit[1][1] == "Save Failed"
    assert app.current_file == path


# ── TC-SAVE-14 ───────────────────────────────────────────────────────────────

def test_TC_SAVE_14_round_trip_fidelity_all_vr_families_and_na(qtbot, tmp_path, monkeypatch):
    ds = ds_flat_multivr()
    ds.add(DataElement(0x00181050, "DS", "5.0"))      # Slice Thickness -> n/a
    ds.add(DataElement(0x00280030, "DS", ["1.0", "2.0"]))   # Pixel Spacing (DS) -> multi n/a
    path = _save_ds(ds, tmp_path / "in.dcm")
    app = _app(qtbot)
    app.load_file(path)

    edits = {
        0x00281050: 2.5,                    # DS scalar
        0x00200013: 7,                      # IS
        0x00100010: "New^Name",             # PN
        0x0008103E: "New Description",       # LO
        0x00280010: 256,                    # US
        0x00181050: "n/a",                  # DS scalar n/a marker (Q2 bypass)
        0x00280030: ["1", "n/a", "3"],       # DS multi-value with n/a
    }
    for tag, val in edits.items():
        _set_element_value(app._dataset[tag], val)

    out = tmp_path / "out.dcm"
    app._dataset.save_as(str(out), enforce_file_format=False)

    monkeypatch.setattr(pydicom.config.settings, "reading_validation_mode", pydicom.config.WARN)
    rd = pydicom.dcmread(str(out), force=True)
    assert float(rd[0x00281050].value) == 2.5
    assert int(rd[0x00200013].value) == 7
    assert str(rd[0x00100010].value) == "New^Name"
    assert str(rd[0x0008103E].value) == "New Description"
    assert int(rd[0x00280010].value) == 256
    assert str(rd[0x00181050].value) == "n/a"
    assert "n/a" in [str(v) for v in rd[0x00280030].value]


# ── TC-SAVE-15 (EXPECTED-FAIL S3) ──────────────────────────────────────────

@pytest.mark.medical_correctness
@pytest.mark.xfail(
    strict=True,
    reason="SRS-032 Known deviation 3 / finding S3: a str (json.dumps result) is "
    "assigned to the (3F93,1023) UN element on a sector edit, so Save either "
    "raises at encode time or writes a file whose element type has changed from "
    "bytes to str. Target after fix: the original bytes/UN type is captured on "
    "read and restored on write so Save succeeds and the element keeps VR UN.",
)
def test_TC_SAVE_15_sector_json_payload_type_not_round_tripped(qtbot, tmp_path, qid, qmb):
    qid("80", True)
    qmb()
    path = _save_ds(ds_topcon("un_vr"), tmp_path / "in.dcm")
    app = _app(qtbot)
    app.load_file(path)
    app._sector_panel._on_rnfl_sector_clicked(0)

    out = tmp_path / "out.dcm"
    app._dataset.save_as(str(out), enforce_file_format=False)   # target: succeeds

    rd = pydicom.dcmread(str(out), force=True)
    elem = rd[0x3F93, 0x101F].value[0][0x3F93, 0x1023]
    assert elem.VR == "UN" and isinstance(elem.value, bytes)


# ── TC-SAVE-16 (EXPECTED-FAIL M4) ──────────────────────────────────────────

@pytest.mark.xfail(
    strict=True,
    reason="SRS-034 Known deviation 3 / finding M4: a content-modifying save "
    "keeps the original SOPInstanceUID, so two instances with different content "
    "share one identity. Target: on first modification a new SOPInstanceUID is "
    "generated (original recorded in a derivation sequence), or the in-place "
    "correction policy is documented and this case retired.",
)
def test_TC_SAVE_16_sop_instance_uid_changes_after_content_edit(qtbot, tmp_path, monkeypatch):
    path = _save_ds(ds_flat_multivr(), tmp_path / "in.dcm")
    original_uid = str(pydicom.dcmread(path, force=True).SOPInstanceUID)
    app = _app(qtbot)
    app.load_file(path)

    _fake_dialog(monkeypatch, "Changed^Name")
    app.tag_tree.itemDoubleClicked.emit(_row(app, "(0010,0010)"), 0)
    app.save_file()

    rd = pydicom.dcmread(path, force=True)
    assert str(rd.SOPInstanceUID) != original_uid
