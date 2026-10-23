"""SRS-070 — export the tags as CSV or DICOM JSON, and the sector values as
CSV (Unit / Integration).

The pure builders in ``dicomviewer.core.tag_export`` and the three File menu
commands in ``dicomviewer.app.export`` that write them.

TC-TEX-01 .. TC-TEX-10.
"""

from __future__ import annotations

import csv
import io
import json
import logging

import pydicom
import pytest
from pydicom.dataelem import DataElement
from pydicom.dataset import Dataset
from pydicom.sequence import Sequence
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QFileDialog

from dicomviewer.app.window import DicomViewerApp
from dicomviewer.core.tag_export import (
    SECTOR_COLUMNS, TAG_COLUMNS, sectors_csv, tags_csv, tags_json,
)
from dicomviewer.sectors.detection import detect_macula, detect_rnfl
from factory import ds_bad_element, ds_min, ds_monochrome2, ds_topcon

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")

LABELS = ("Export &Tags as CSV…", "Export Tags as DICOM &JSON…",
          "Export &Sector Values as CSV…")


# ── helpers ──────────────────────────────────────────────────────────────────

def _rows(data: bytes) -> list[list[str]]:
    assert data.startswith(b"\xef\xbb\xbf")             # UTF-8 with a BOM
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))


def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    return a


def _open(qtbot, ds, tmp_path, name="scan.dcm"):
    path = tmp_path / name
    ds.save_as(str(path), enforce_file_format=False)
    a = _app(qtbot)
    a.load_file(str(path))
    return a, path


def _answer(monkeypatch, path):
    offered = []

    def save(_parent, _title, default, _filter):
        offered.append(default)
        return (str(path) if path else "", "")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(save))
    return offered


def _nested():
    ds = ds_min()
    ds.StudyDate = "20240305"
    inner = Dataset()
    inner.CodeValue = "A1"
    inner.CodeMeaning = "First"
    other = Dataset()
    other.CodeValue = "B2"
    ds.ProcedureCodeSequence = Sequence([inner, other])
    return ds


# ── TC-TEX-01 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("mode", ["0", "1"], ids=["read-only", "editing"])
def test_TC_TEX_01_commands_exist_and_wait_for_a_file(qtbot, editing_env, mode):
    """AC-070-1 — three commands in both modes, none enabled with no file."""
    editing_env(mode)
    a = _app(qtbot)
    assert set(LABELS) <= {act.text() for act in a.findChildren(QAction)}
    assert not any(act.isEnabled() for act in (
        a.export_tags_csv_action, a.export_tags_json_action, a.export_sectors_action))


# ── TC-TEX-02 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("build, sectors", [
    (ds_min, False), (lambda: ds_topcon("rnfl"), True),
    (lambda: ds_topcon("macula"), True), (lambda: ds_topcon("empty_seq"), False),
])
def test_TC_TEX_02_tags_with_a_dataset_sectors_with_a_wheel(qtbot, tmp_path,
                                                             build, sectors):
    """AC-070-1 — tags for any dataset; sector values only with a wheel."""
    a, _ = _open(qtbot, build(), tmp_path)
    assert a.export_tags_csv_action.isEnabled()
    assert a.export_tags_json_action.isEnabled()
    assert a.export_sectors_action.isEnabled() is sectors


# ── TC-TEX-03 ────────────────────────────────────────────────────────────────

def test_TC_TEX_03_csv_has_a_row_per_element_in_document_order():
    """AC-070-2 — columns, locations into sequences, full values."""
    rows = _rows(tags_csv(_nested()).data)
    assert rows[0] == list(TAG_COLUMNS)
    tags = [r[1] for r in rows[1:]]
    assert tags == ["(0008,0016)", "(0008,0018)", "(0008,0020)", "(0008,0060)",
                    "(0008,1032)", "(0008,0100)", "(0008,0104)", "(0008,0100)",
                    "(0010,0010)", "(0010,0020)"]
    seq = rows[5]
    assert seq[0] == "(0008,1032)" and seq[3] == "SQ"
    assert rows[6][0] == "(0008,1032)[0] > (0008,0100)"
    assert rows[8][0] == "(0008,1032)[1] > (0008,0100)"
    assert rows[3][2] == "Study Date" and rows[3][4] == "20240305"


def test_TC_TEX_03b_long_and_multi_values_are_written_whole():
    """AC-070-2 — not cut at the panel's 200 characters; multi-values joined."""
    ds = ds_min()
    ds.ImageComments = "x" * 500
    ds.ImageType = ["ORIGINAL", "PRIMARY"]
    by_tag = {r[1]: r for r in _rows(tags_csv(ds).data)[1:]}
    assert by_tag["(0020,4000)"][4] == "x" * 500
    assert by_tag["(0008,0008)"][4] == "ORIGINAL\\PRIMARY"


def test_TC_TEX_03c_binary_is_described_not_dumped():
    """AC-070-2 — binary and pixel values read as the panel shows them."""
    by_tag = {r[1]: r for r in _rows(tags_csv(ds_monochrome2()).data)[1:]}
    assert by_tag["(7FE0,0010)"][4] == "[Pixel Data: 128 bytes]"


def test_TC_TEX_03d_a_person_name_is_one_value():
    """AC-070-2 — a PN is written whole; several names are joined by \\."""
    ds = ds_min()
    ds.PatientName = "Virtanen^Matti"
    ds.ReferringPhysicianName = "Äyräpää^Ölli"
    ds.OtherPatientNames = ["Doe^John", "Roe^Jane"]
    by_tag = {r[1]: r[4] for r in _rows(tags_csv(ds).data)[1:]}
    assert by_tag["(0010,0010)"] == "Virtanen^Matti"
    assert by_tag["(0008,0090)"] == "Äyräpää^Ölli"
    assert by_tag["(0010,1001)"] == "Doe^John\\Roe^Jane"


# ── TC-TEX-04 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("value, written", [
    ("=HYPERLINK(\"x\")", "'=HYPERLINK(\"x\")"),
    ("+1+2", "'+1+2"),
    ("@SUM(A1)", "'@SUM(A1)"),
    ("-cmd", "'-cmd"),
    ("-1.5", "-1.5"),
    ("-1.5\\2\\3", "-1.5\\2\\3"),
    ("-1.5\\=cmd", "'-1.5\\=cmd"),
    ("Doe^John", "Doe^John"),
])
def test_TC_TEX_04_a_value_a_spreadsheet_would_run_is_written_as_text(
        value, written):
    """AC-070-3 — a cell that would start a formula gets a leading apostrophe."""
    ds = ds_min()
    ds.StudyDescription = value
    by_tag = {r[1]: r for r in _rows(tags_csv(ds).data)[1:]}
    assert by_tag["(0008,1030)"][4] == written


# ── TC-TEX-05 ────────────────────────────────────────────────────────────────

def test_TC_TEX_05_json_is_the_dicom_json_model():
    """AC-070-4 — PS3.18 F.2 keys, vr, Value; sequences nested; reads back."""
    ds = _nested()
    export = tags_json(ds)
    body = json.loads(export.data)
    assert body["00080020"] == {"vr": "DA", "Value": ["20240305"]}
    assert body["00100010"]["Value"] == [{"Alphabetic": "Synthetic^Test"}]
    items = body["00081032"]["Value"]
    assert [i["00080100"]["Value"] for i in items] == [["A1"], ["B2"]]
    back = Dataset.from_json(export.data.decode())
    assert back.ProcedureCodeSequence[0].CodeMeaning == "First"
    assert export.elements == 10 and export.skipped == 0


def test_TC_TEX_05b_binary_values_are_inline_base64():
    """AC-070-4 — InlineBinary, the whole value."""
    ds = ds_monochrome2()
    body = json.loads(tags_json(ds).data)
    assert "InlineBinary" in body["7FE00010"]
    back = Dataset.from_json(json.dumps(body))
    assert back.PixelData == ds.PixelData


def test_TC_TEX_05c_an_element_that_will_not_encode_is_left_out_and_counted():
    """AC-070-4 — one bad element costs only itself."""
    export = tags_json(ds_bad_element("comma_ds"))
    body = json.loads(export.data)
    assert "00281051" not in body and "00100010" in body
    assert export.skipped == 1


# ── TC-TEX-06 ────────────────────────────────────────────────────────────────

def test_TC_TEX_06_the_filter_decides_what_is_written(qtbot, tmp_path, monkeypatch):
    """AC-070-5 — "export what I am looking at": the panel's filter applies."""
    a, _ = _open(qtbot, _nested(), tmp_path)
    a.tag_tree.filter("first")                  # CodeMeaning of item 0 only
    target = tmp_path / "out.csv"
    _answer(monkeypatch, target)
    a.export_tags_csv()
    rows = _rows(target.read_bytes())[1:]
    assert [r[0] for r in rows] == ["(0008,1032)", "(0008,1032)[0] > (0008,0104)"]
    assert "(filtered)" in a.status_bar.currentMessage()

    target = tmp_path / "out.json"
    _answer(monkeypatch, target)
    a.export_tags_json()
    body = json.loads(target.read_bytes())
    assert list(body) == ["00081032"]
    assert len(body["00081032"]["Value"]) == 1


def test_TC_TEX_06b_without_a_filter_everything_is_written(qtbot, tmp_path,
                                                         monkeypatch):
    """AC-070-5 — a cleared filter writes the whole dataset."""
    a, _ = _open(qtbot, _nested(), tmp_path)
    a.tag_tree.filter("first")
    a.tag_tree.filter("")
    target = tmp_path / "out.csv"
    _answer(monkeypatch, target)
    a.export_tags_csv()
    assert len(_rows(target.read_bytes())) == 1 + 10


# ── TC-TEX-07 ────────────────────────────────────────────────────────────────

def test_TC_TEX_07_sector_values_one_row_per_sector_and_total():
    """AC-070-6 — layout, sector, payload key, value; n/a kept as n/a."""
    ds = ds_topcon("na_values")
    wheels = [("RNFL-12", detect_rnfl(ds)), ("Macula-6", detect_macula(ds))]
    rows = _rows(sectors_csv(wheels))
    assert rows[0] == list(SECTOR_COLUMNS)
    rnfl = [r for r in rows[1:] if r[0] == "RNFL-12"]
    macula = [r for r in rows[1:] if r[0] == "Macula-6"]
    assert len(rnfl) == 13 and len(macula) == 7
    assert rnfl[0][1:3] == ["S", "12_S"]
    assert rnfl[-1][1] == "Total"
    assert "n/a" in {r[3] for r in rows[1:]}


def test_TC_TEX_07b_sector_values_follow_an_edit(qtbot, tmp_path, monkeypatch,
                                                 editing_env):
    """AC-070-6 — the values written are the dataset's as it now is."""
    editing_env("1")
    a, _ = _open(qtbot, ds_topcon("rnfl"), tmp_path)
    data = detect_rnfl(a._dataset)
    item = a._dataset[0x3F93101F].value[data.item_index]
    payload = json.loads(item[0x3F931023].value)
    payload["12_S"] = 42.5
    item[0x3F931023].value = json.dumps(payload)
    a._mark_modified(None, item[0x3F931023])

    target = tmp_path / "s.csv"
    offered = _answer(monkeypatch, target)
    a.export_sectors_csv()
    rows = _rows(target.read_bytes())
    assert rows[1] == ["RNFL-12", "S", "12_S", "42.5"]
    assert offered[0].endswith("scan_sectors.csv")


# ── TC-TEX-08 ────────────────────────────────────────────────────────────────

def test_TC_TEX_08_default_names_beside_the_dicom_file(qtbot, tmp_path, monkeypatch):
    """AC-070-7 — <name>_tags.csv and <name>.json in the file's folder."""
    a, path = _open(qtbot, ds_min(), tmp_path)
    offered = _answer(monkeypatch, "")
    a.export_tags_csv()
    a.export_tags_json()
    assert offered == [str(tmp_path / "scan_tags.csv"), str(tmp_path / "scan.json")]
    assert not list(tmp_path.glob("*.csv")) + list(tmp_path.glob("*.json"))


# ── TC-TEX-09 ────────────────────────────────────────────────────────────────

def test_TC_TEX_09_never_over_the_open_file(qtbot, tmp_path, monkeypatch, qmb):
    """AC-070-8 — the open DICOM file is refused as a target."""
    calls = qmb()
    a, path = _open(qtbot, ds_topcon("rnfl"), tmp_path)
    before = path.read_bytes()
    _answer(monkeypatch, path)
    for command in (a.export_tags_csv, a.export_tags_json, a.export_sectors_csv):
        command()
    assert path.read_bytes() == before
    assert [c[0] for c in calls] == ["warning"] * 3


# ── TC-TEX-10 ────────────────────────────────────────────────────────────────

def test_TC_TEX_10_the_log_names_counts_never_values(qtbot, tmp_path, monkeypatch,
                                                     caplog):
    """AC-070-9 — what was written, not what it says; the dataset untouched."""
    ds = ds_min()
    ds.PatientName = "Secret^Name"
    a, _ = _open(qtbot, ds, tmp_path)
    target = tmp_path / "out.json"
    _answer(monkeypatch, target)
    with caplog.at_level(logging.INFO, logger="dicomviewer"):
        a.export_tags_json()
    assert "Exported 5 elements as DICOM JSON" in caplog.text
    assert "Secret" not in caplog.text
    assert not a._modified
    assert "Secret^Name" in target.read_text(encoding="utf-8")


def test_TC_TEX_10b_a_failed_write_is_reported_and_leaves_nothing(
        qtbot, tmp_path, monkeypatch, qmb):
    """AC-070-8 — through SRS-045's atomic write: a failure leaves no file."""
    calls = qmb()
    a, _ = _open(qtbot, ds_min(), tmp_path)
    _answer(monkeypatch, tmp_path / "missing-folder" / "out.csv")
    a.export_tags_csv()
    assert [c[0] for c in calls] == ["critical"]
    assert not (tmp_path / "missing-folder").exists()
