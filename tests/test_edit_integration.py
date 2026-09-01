"""TEST_CASES §3.11 — DicomViewerApp tag editing integration (Integration).

``_on_edit_requested`` is driven through the real ``tag_tree.itemDoubleClicked``
signal chain with ``TagEditDialog`` monkeypatched to a fake that returns a fixed
``get_result_value()`` and a fixed ``exec()`` result code.

TC-EDIT-01 .. TC-EDIT-08.
"""

from __future__ import annotations

import pytest
from pydicom import Dataset, Sequence
from pydicom.dataelem import DataElement
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QDialog

import main
from main import DicomViewerApp
from factory import ds_flat_multivr, ds_min, ds_topcon

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")

BULLET = "•"
EM_DASH = "—"
USER_ROLE = Qt.ItemDataRole.UserRole


# ── helpers ──────────────────────────────────────────────────────────────────

def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    return a


def _save(ds, path):
    ds.save_as(str(path), enforce_file_format=False)
    return str(path)


def _row(app, tag_text):
    root = app.tag_tree.invisibleRootItem()
    for i in range(root.childCount()):
        if root.child(i).text(0) == tag_text:
            return root.child(i)
    raise AssertionError(f"no row {tag_text}")


def _fake_dialog(monkeypatch, value, accepted=True):
    code = QDialog.DialogCode.Accepted if accepted else QDialog.DialogCode.Rejected

    class _D:
        def __init__(self, element, parent=None):
            self._e = element

        def exec(self):
            return code

        def get_result_value(self):
            return value

    monkeypatch.setattr(main, "TagEditDialog", _D)


def _dbl(app, row):
    app.tag_tree.itemDoubleClicked.emit(row, 0)


# ── TC-EDIT-01 ───────────────────────────────────────────────────────────────

def test_TC_EDIT_01_double_click_ok_refreshes_row_sets_modified_and_bullet(qtbot, tmp_path, monkeypatch):
    ds = ds_flat_multivr()
    ds.add(DataElement(0x00181050, "DS", "5.0"))          # Slice Thickness
    app = _app(qtbot)
    app.load_file(_save(ds, tmp_path / "a.dcm"))

    _fake_dialog(monkeypatch, 2.5)
    row = _row(app, "(0018,1050)")
    _dbl(app, row)

    assert row.text(3) == "2.5"
    assert app._modified is True
    assert app.windowTitle() == f"{BULLET} a.dcm {EM_DASH} DICOM Viewer"


# ── TC-EDIT-02 ───────────────────────────────────────────────────────────────

def test_TC_EDIT_02_sq_edit_rebuilds_children_expanded_count_refreshed(qtbot, tmp_path, monkeypatch):
    app = _app(qtbot)
    app.load_file(_save(ds_flat_multivr(), tmp_path / "a.dcm"))

    new_seq = Sequence([Dataset(), Dataset(), Dataset()])
    _fake_dialog(monkeypatch, new_seq)
    row = _row(app, "(0008,2112)")                         # SQ, 1 item originally
    _dbl(app, row)

    assert row.text(3) == "[Sequence: 3 items]"
    assert [row.child(i).text(0) for i in range(row.childCount())] == ["Item 0", "Item 1", "Item 2"]
    assert row.isExpanded() is True


# ── TC-EDIT-03 ───────────────────────────────────────────────────────────────

def test_TC_EDIT_03_cancelled_edit_changes_nothing(qtbot, tmp_path, monkeypatch):
    app = _app(qtbot)
    app.load_file(_save(ds_flat_multivr(), tmp_path / "a.dcm"))
    row = _row(app, "(0010,0010)")                         # PatientName
    before = row.text(3)
    element = row.data(0, USER_ROLE)
    before_val = str(element.value)

    _fake_dialog(monkeypatch, "Nobody", accepted=False)    # dialog rejected
    _dbl(app, row)

    assert row.text(3) == before
    assert str(element.value) == before_val
    assert app._modified is False
    assert BULLET not in app.windowTitle()


# ── TC-EDIT-04 (EXPECTED-FAIL — SRS-014 / SRS-017 known gap) ────────────────

@pytest.mark.xfail(
    strict=True,
    reason="SRS-014 / SRS-017 Limitation: _on_edit_requested refreshes the row "
    "and rebuilds SQ children but never re-applies the active tag filter, so an "
    "edited value that no longer matches the filter stays visible (and new SQ "
    "child rows appear regardless of the filter). Target after fix: the active "
    "filter is re-applied after every edit.",
)
def test_TC_EDIT_04_edit_does_not_reapply_active_filter(qtbot, tmp_path, monkeypatch):
    app = _app(qtbot)
    app.load_file(_save(ds_flat_multivr(), tmp_path / "a.dcm"))   # PatientName == "Multi^VR"
    app.tag_tree.filter("Multi")
    pn = _row(app, "(0010,0010)")
    assert pn.isHidden() is False

    _fake_dialog(monkeypatch, "Zzz")                       # value no longer contains "Multi"
    _dbl(app, pn)

    assert pn.isHidden() is True                           # target: filter re-applied


# ── TC-EDIT-05 ───────────────────────────────────────────────────────────────

def test_TC_EDIT_05_title_bar_exact_string_across_lifecycle(qtbot, tmp_path, qmb, monkeypatch):
    qmb()
    app = _app(qtbot)
    path = _save(ds_flat_multivr(), tmp_path / "scan.dcm")
    app.load_file(path)
    assert app.windowTitle() == f"scan.dcm {EM_DASH} DICOM Viewer"

    _fake_dialog(monkeypatch, "Edited^Name")
    _dbl(app, _row(app, "(0010,0010)"))
    assert app.windowTitle() == f"{BULLET} scan.dcm {EM_DASH} DICOM Viewer"

    app.save_file()                                        # succeeds -> bullet cleared
    assert app.windowTitle() == f"scan.dcm {EM_DASH} DICOM Viewer"

    _fake_dialog(monkeypatch, "Edited^Again")
    _dbl(app, _row(app, "(0010,0010)"))
    monkeypatch.setattr(app._dataset, "save_as",
                        lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    app.save_file()                                        # fails -> bullet stays
    assert app.windowTitle() == f"{BULLET} scan.dcm {EM_DASH} DICOM Viewer"


# ── TC-EDIT-06 ───────────────────────────────────────────────────────────────

def test_TC_EDIT_06_saved_sector_change_sets_bullet(qtbot, tmp_path, qid):
    qid("50", True)
    app = _app(qtbot)
    app.load_file(_save(ds_topcon("rnfl"), tmp_path / "sect.dcm"))
    assert BULLET not in app.windowTitle()

    app._sector_panel._on_rnfl_sector_clicked(3)

    assert app._modified is True
    assert app.windowTitle() == f"{BULLET} sect.dcm {EM_DASH} DICOM Viewer"


# ── TC-EDIT-07 ───────────────────────────────────────────────────────────────

def test_TC_EDIT_07_title_bare_before_any_load(qtbot):
    app = _app(qtbot)
    assert app.windowTitle() == "DICOM Viewer"


# ── TC-EDIT-08 ───────────────────────────────────────────────────────────────

def test_TC_EDIT_08_loading_new_file_resets_modification_state(qtbot, tmp_path, monkeypatch):
    app = _app(qtbot)
    app.load_file(_save(ds_flat_multivr(), tmp_path / "A.dcm"))
    _fake_dialog(monkeypatch, "Changed^Name")
    _dbl(app, _row(app, "(0010,0010)"))
    assert app._modified is True

    app.load_file(_save(ds_min(), tmp_path / "B.dcm"))

    assert app._modified is False
    assert app.windowTitle() == f"B.dcm {EM_DASH} DICOM Viewer"
    assert BULLET not in app.windowTitle()
