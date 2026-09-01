"""TEST_CASES §3.14 — End-to-end scenarios (E2E).

Full DicomViewerApp in-process under QT_QPA_PLATFORM=offscreen, isolated
QSettings, real temp files. TC-E2E-10 / TC-E2E-11 launch ``python main.py`` as a
subprocess through the ``DICOMVIEWER_SELFTEST`` seam. TC-E2E-09 (packaged build)
is skipped — no build output in this environment.

TC-E2E-01 .. TC-E2E-11.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pydicom
import pytest
from pydicom import Dataset, Sequence
from pydicom.dataelem import DataElement
from PyQt6.QtGui import QCloseEvent
from PyQt6.QtWidgets import QDialog, QMessageBox

import main
from main import DicomViewerApp
from factory import (
    ds_encap_pdf,
    ds_flat_multivr,
    ds_min,
    ds_monochrome2,
    ds_topcon,
    write_malformed,
)

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SB = QMessageBox.StandardButton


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
            pass

        def exec(self):
            return code

        def get_result_value(self):
            return value

    monkeypatch.setattr(main, "TagEditDialog", _D)


def _write_comma_ds(path):
    """A genuine on-disk file whose DS element (0028,1051) stores '1,5 '."""
    ds = ds_min()
    ds.add(DataElement(0x00281051, "DS", "1.5 "))
    ds.save_as(str(path), enforce_file_format=False)
    raw = open(path, "rb").read().replace(b"1.5 ", b"1,5 ")
    open(path, "wb").write(raw)
    return str(path)


def _img_hash(panel):
    img = panel._image_label.pixmap().toImage()
    return hashlib.md5(img.bits().asstring(img.sizeInBytes())).hexdigest()


def _run_selftest(*args):
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["DICOMVIEWER_SELFTEST"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    p = subprocess.run([sys.executable, "main.py", *args], cwd=REPO, env=env,
                       capture_output=True, timeout=60)
    return p.returncode, p.stdout.decode("utf-8", "replace")


# ── TC-E2E-01 ────────────────────────────────────────────────────────────────

def test_TC_E2E_01_open_inspect_close(qtbot, tmp_path, qmb):
    calls = qmb()
    path = _save(ds_flat_multivr(), tmp_path / "study.dcm")
    K = len(pydicom.dcmread(path, force=True))
    S = os.path.getsize(path)
    app = _app(qtbot)

    app.load_file(path)
    assert app.tag_tree.invisibleRootItem().childCount() == K
    status = app.status_label.text()
    assert f"{S:,} bytes" in status and f"{K} top-level tags" in status

    app.tag_tree.filter("Patient")
    visible = {r.text(2) for i in range(app.tag_tree.invisibleRootItem().childCount())
               for r in [app.tag_tree.invisibleRootItem().child(i)] if not r.isHidden()}
    assert visible and all("patient" in v.lower() for v in visible)

    app.tag_tree.filter("")
    ev = QCloseEvent()
    app.closeEvent(ev)
    assert [c for c in calls if c[0] == "question"] == []      # no unsaved prompt


# ── TC-E2E-02 ────────────────────────────────────────────────────────────────

def test_TC_E2E_02_edit_and_save_round_trip(qtbot, tmp_path, monkeypatch):
    path = _save(ds_flat_multivr(), tmp_path / "in.dcm")
    app = _app(qtbot)
    app.load_file(path)

    _fake_dialog(monkeypatch, 3.75)
    app.tag_tree.itemDoubleClicked.emit(_row(app, "(0028,1050)"), 0)      # DS

    _fake_dialog(monkeypatch, Sequence([Dataset(), Dataset()]))
    app.tag_tree.itemDoubleClicked.emit(_row(app, "(0008,2112)"), 0)      # SQ 1 -> 2

    app.save_file()

    rd = pydicom.dcmread(path, force=True)
    assert float(rd[0x00281050].value) == 3.75
    assert len(rd[0x00082112].value) == 2


# ── TC-E2E-03 ────────────────────────────────────────────────────────────────

def test_TC_E2E_03_sector_detect_edit_save_round_trip(qtbot, tmp_path, qid):
    qid("79", True)
    path = _save(ds_topcon("both"), tmp_path / "oct.dcm")          # str-VR payload
    app = _app(qtbot)
    app.load_file(path)

    assert app._right_tabs.currentIndex() == 1
    assert any(v is not None for v in app._sector_panel._rnfl_widget._values)
    assert any(v is not None for v in app._sector_panel._macula_widget._values)

    app._sector_panel._on_rnfl_sector_clicked(5)                  # key 12_IN
    assert app._sector_panel._rnfl_widget._values[5] == 79.0

    app.save_file()
    rd = pydicom.dcmread(path, force=True)
    seq = rd[0x3F93, 0x101F].value
    payload = None
    for item in seq:
        try:
            payload = json.loads(item[0x3F93, 0x1023].value)
        except Exception:
            continue
        if "12_IN" in payload:
            break
    assert float(payload["12_IN"]) == 79.0


# ── TC-E2E-04 ────────────────────────────────────────────────────────────────

def test_TC_E2E_04_multiframe_navigation_with_window_level(qtbot, tmp_path):
    frames = np.stack([
        (np.linspace(0, 4000, 64).reshape(8, 8) + i * 60).astype(np.uint16)
        for i in range(12)
    ])
    ds = ds_monochrome2(frames=1)
    from factory import _apply_pixels
    _apply_pixels(ds, frames, "MONOCHROME2", bits=16)
    ds.NumberOfFrames = 12
    path = _save(ds, tmp_path / "vol.dcm")
    app = _app(qtbot)
    app.load_file(path)
    panel = app.image_panel

    assert panel._frame_label.text() == "Frame 1 / 12"
    assert panel._prev_btn.isEnabled() is False
    prev_hash = _img_hash(panel)
    for n in range(2, 13):
        panel._next_frame()
        assert panel._frame_label.text() == f"Frame {n} / 12"
        h = _img_hash(panel)
        assert h != prev_hash
        prev_hash = h
    assert panel._next_btn.isEnabled() is False

    panel._show_frame(5)                               # mid-range frame for W/L
    h0 = _img_hash(panel)
    panel._wc_slider.setValue(panel._wc_slider.value() + 300)
    assert _img_hash(panel) != h0
    assert panel._wc_val_label.text() == str(panel._wc_slider.value())
    h1 = _img_hash(panel)
    panel._ww_slider.setValue(panel._ww_slider.value() + 500)
    assert _img_hash(panel) != h1
    assert panel._ww_val_label.text() == str(panel._ww_slider.value())


# ── TC-E2E-05 ────────────────────────────────────────────────────────────────

def test_TC_E2E_05_encapsulated_pdf(qtbot, tmp_path):
    path = _save(ds_encap_pdf(pages=4, with_pixels=True), tmp_path / "report.dcm")
    app = _app(qtbot)
    app.load_file(path)
    panel = app.image_panel

    assert len(panel._raw_frames) == 4                # PDF pages, not pixel data
    assert panel._frame_label.text() == "Frame 1 / 4"
    for n in range(2, 5):
        panel._next_frame()
        assert panel._frame_label.text() == f"Frame {n} / 4"
    assert panel._wl_widget.isHidden() is True


# ── TC-E2E-06 ────────────────────────────────────────────────────────────────

def test_TC_E2E_06_folder_browse_with_unsaved_edit_interruption(qtbot, tmp_path, qmb, monkeypatch):
    f1 = _save(ds_flat_multivr(), tmp_path / "f1.dcm")
    f2 = _save(ds_flat_multivr(), tmp_path / "f2.dcm")
    _save(ds_flat_multivr(), tmp_path / "f3.dcm")
    app = _app(qtbot)
    app.load_file(f1)

    _fake_dialog(monkeypatch, "Edit^One")
    app.tag_tree.itemDoubleClicked.emit(_row(app, "(0010,0010)"), 0)
    assert app._modified is True

    qmb(SB.Cancel)
    app._navigate(1)
    assert os.path.basename(app.current_file) == "f1.dcm"
    assert app._modified is True

    qmb(SB.Discard)
    app._navigate(1)
    assert os.path.basename(app.current_file) == "f2.dcm"
    assert app._modified is False

    app.load_file(f1)
    _fake_dialog(monkeypatch, "Edit^Two")
    app.tag_tree.itemDoubleClicked.emit(_row(app, "(0010,0010)"), 0)
    qmb(SB.Save)
    app._navigate(1)
    assert os.path.basename(app.current_file) == "f2.dcm"
    assert str(pydicom.dcmread(f1, force=True).PatientName) == "Edit^Two"


# ── TC-E2E-07 ────────────────────────────────────────────────────────────────

def test_TC_E2E_07_recent_files_across_simulated_restart(qtbot, tmp_path):
    a = _save(ds_min(), tmp_path / "A.dcm")
    b = _save(ds_min(), tmp_path / "B.dcm")
    app1 = _app(qtbot)
    app1.load_file(a)
    app1.load_file(b)
    del app1

    app2 = _app(qtbot)
    app2._update_recent_menu()
    acts = app2.recent_menu.actions()
    assert [x.text() for x in acts] == ["B.dcm", "A.dcm"]
    assert acts[0].toolTip() == b and acts[1].toolTip() == a


# ── TC-E2E-08 — malformed / hostile battery ────────────────────────────────

@pytest.mark.parametrize("kind", ["truncated", "non_dicom"])
def test_TC_E2E_08_dcmread_level_files_survive(qtbot, tmp_path, qmb, kind):
    qmb()
    app = _app(qtbot)
    path = str(write_malformed(tmp_path / f"{kind}.bad", kind))
    app.load_file(path)                                # must not raise
    # App is still responsive: a good file loads right after.
    good = _save(ds_flat_multivr(), tmp_path / "good.dcm")
    app.load_file(good)
    assert app.current_file == good


def test_TC_E2E_08_comma_ds_tree_has_one_error_row(qtbot, tmp_path, qmb):
    qmb()
    app = _app(qtbot)
    app.load_file(_write_comma_ds(tmp_path / "comma.dcm"))
    rows = [app.tag_tree.invisibleRootItem().child(i)
            for i in range(app.tag_tree.invisibleRootItem().childCount())]
    errs = [r for r in rows if r.text(2) == "<decode error>"]
    assert len(errs) == 1
    assert all(r.text(2) != "<decode error>" for r in rows if r is not errs[0])


def test_TC_E2E_08_corrupt_pdf_shows_inplace_error(qtbot, tmp_path, qmb):
    # PyMuPDF refuses to open the corrupt payload; _load_pdf catches it and shows
    # an in-place message. (The unguarded mid-loop rasterise abort is finding S1,
    # covered as a strict-xfail by TC-IMG-45.)
    qmb()
    app = _app(qtbot)
    app.load_file(_save(ds_encap_pdf(payload="corrupt"), tmp_path / "corrupt.dcm"))
    assert app.image_panel._image_label.text().startswith("Cannot")
    good = _save(ds_flat_multivr(), tmp_path / "after.dcm")
    app.load_file(good)                                # still responsive
    assert app.current_file == good


@pytest.mark.medical_correctness
@pytest.mark.xfail(
    strict=True,
    reason="finding S3: after a sector edit the (3F93,1023) UN element holds a "
    "str, so Save into the same file is liable to raise / change the element "
    "type. Target after fix: the bytes/UN type is preserved and Save succeeds.",
)
def test_TC_E2E_08_un_vr_save_survives(qtbot, tmp_path, qid, qmb):
    qid("80", True)
    qmb()
    path = _save(ds_topcon("un_vr"), tmp_path / "un.dcm")
    app = _app(qtbot)
    app.load_file(path)
    app._sector_panel._on_rnfl_sector_clicked(0)
    app.save_file()
    rd = pydicom.dcmread(path, force=True)
    elem = rd[0x3F93, 0x101F].value[0][0x3F93, 0x1023]
    assert elem.VR == "UN" and isinstance(elem.value, bytes)


# ── TC-E2E-09 ────────────────────────────────────────────────────────────────

@pytest.mark.skip(reason="packaged-build smoke: no dist/ output and no display in this environment "
                         "(manual / packaging-CI tier per TEST_PLAN §3.14 / §8)")
def test_TC_E2E_09_cold_launch_packaged_build():
    ...


# ── TC-E2E-10 ────────────────────────────────────────────────────────────────

def test_TC_E2E_10_command_line_argument_handling_subprocess(qtbot, tmp_path):
    study = _save(ds_flat_multivr(), tmp_path / "study.dcm")
    other = _save(ds_min(), tmp_path / "other.dcm")

    rc, out = _run_selftest(study)                     # 1) valid path
    assert rc == 0
    assert "TITLE=study.dcm" in out
    assert "DIALOG=" not in out

    rc, out = _run_selftest()                          # 2) no arguments
    assert rc == 0
    assert "TREE_ROW0=Open a DICOM file to view its tags" in out

    rc, out = _run_selftest(str(tmp_path / "missing.dcm"))   # 3) absent path
    assert rc == 0
    assert "DIALOG=File Not Found" in out
    assert "TREE_ROW0=Open a DICOM file to view its tags" in out

    rc, out = _run_selftest(study, other)             # 4) two paths -> 2nd ignored
    assert rc == 0
    assert "TITLE=study.dcm" in out


# ── TC-E2E-11 (EXPECTED-FAIL Q7) ──────────────────────────────────────────

@pytest.mark.xfail(
    strict=True,
    reason="SRS-003 Known deviation (finding Q7): main() passes the first argv "
    "entry straight to load_file with no os.path.isfile guard, so a non-path "
    "token like -psn_0_123 pops a File Not Found dialog at startup. Target after "
    "fix: a non-path first argument is ignored and the app opens to the empty "
    "placeholder state with no dialog.",
)
def test_TC_E2E_11_command_line_non_path_token_no_dialog():
    rc, out = _run_selftest("-psn_0_123")
    assert rc == 0
    assert "DIALOG=" not in out                        # target: token ignored
    assert "TREE_ROW0=Open a DICOM file to view its tags" in out
