"""SRS-082 — Sector Analysis only for Topcon Maestro's sector data.

TC-STAB-01 .. TC-STAB-05. Files are written to a temporary folder and
opened through the window, one slot or two.
"""

from __future__ import annotations

import pytest
from pydicom import Dataset, Sequence

from dicomviewer.app.window import DicomViewerApp
from factory import ds_min, ds_monochrome2, ds_topcon

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")

SECTORS = 1


def _app(qtbot, layout=None):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1400, 800)
    a.show()
    qtbot.waitExposed(a)
    if layout:
        a.set_slot_layout(layout)
    return a


def _open(a, qtbot, tmp_path, ds, name):
    path = tmp_path / name
    ds.save_as(str(path), enforce_file_format=False)
    a.load_file(str(path))
    qtbot.waitUntil(lambda: not a._loading, timeout=5000)
    return str(path)


def _shown(a, slot=None):
    tabs = (slot or a.active_slot).tabs
    return tabs.isTabVisible(SECTORS)


# ── TC-STAB-01 ───────────────────────────────────────────────────────────────

def test_TC_STAB_01_the_tab_is_there_only_for_topcon_sector_data(qtbot, tmp_path):
    """AC-082-1, AC-082-2: shown and raised for a Topcon file; absent with no
    file, for any other DICOM file, and once the file is closed."""
    a = _app(qtbot)
    assert not _shown(a)
    _open(a, qtbot, tmp_path, ds_topcon("both"), "topcon.dcm")
    assert _shown(a) and a._right_tabs.currentIndex() == SECTORS
    _open(a, qtbot, tmp_path, ds_monochrome2(), "scan.dcm")
    assert not _shown(a) and a._right_tabs.currentIndex() == 0
    _open(a, qtbot, tmp_path, ds_topcon("macula"), "macula.dcm")
    assert _shown(a)
    a._close_file()
    assert not _shown(a) and a._right_tabs.currentIndex() == 0


# ── TC-STAB-02 ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("kind", ["no_seq", "empty_seq", "bad_json"])
def test_TC_STAB_02_private_data_without_sector_json_is_not_enough(
        qtbot, tmp_path, kind):
    """AC-082-1: the (3F93,101F) sequence alone, or a payload that is not the
    sector JSON, does not bring the tab."""
    a = _app(qtbot)
    ds = ds_topcon(kind)
    if kind == "bad_json":
        # Every item's payload unreadable: nothing to show.
        for item in ds[0x3F93, 0x101F].value:
            item[0x3F93, 0x1023].value = "{not valid json"
    _open(a, qtbot, tmp_path, ds, f"{kind}.dcm")
    assert not _shown(a)


# ── TC-STAB-03 ───────────────────────────────────────────────────────────────

def test_TC_STAB_03_an_edit_that_removes_the_data_removes_the_tab(qtbot, tmp_path):
    """AC-082-3: the tab follows the dataset as edited."""
    a = _app(qtbot)
    _open(a, qtbot, tmp_path, ds_topcon("rnfl"), "rnfl.dcm")
    assert _shown(a)
    del a._dataset[0x3F93, 0x101F]
    a._on_document_edited(a.tag_tree, None)
    assert not _shown(a) and a._right_tabs.currentIndex() == 0


# ── TC-STAB-04 ───────────────────────────────────────────────────────────────

def test_TC_STAB_04_each_slot_follows_its_own_file(qtbot, tmp_path):
    """AC-082-1 in two slots."""
    a = _app(qtbot, layout=2)
    a_slot, b_slot = a.slots[:2]
    _open(a, qtbot, tmp_path, ds_topcon("rnfl"), "rnfl.dcm")
    a.activate_slot(b_slot)
    _open(a, qtbot, tmp_path, ds_min(), "plain.dcm")
    assert _shown(a, a_slot) and not _shown(a, b_slot)


# ── TC-STAB-05 ───────────────────────────────────────────────────────────────

def _code(value, scheme, meaning):
    item = Dataset()
    item.CodeValue, item.CodingSchemeDesignator, item.CodeMeaning = value, scheme, meaning
    return item


def test_TC_STAB_05_a_macular_grid_report_shows_no_sector_analysis(qtbot, tmp_path):
    """AC-082-4: an ETDRS grid in a Macular Grid Thickness and Volume Report
    is not Topcon's sector data."""
    num = Dataset()
    num.ValueType = "NUM"
    num.ConceptNameCodeSequence = Sequence([_code("57109-1", "LN", "Center Subfield Thickness")])
    measured = Dataset()
    measured.NumericValue = "262"
    num.MeasuredValueSequence = Sequence([measured])
    findings = Dataset()
    findings.ValueType = "CONTAINER"
    findings.ConceptNameCodeSequence = Sequence([_code("121070", "DCM", "Findings")])
    findings.ContentSequence = Sequence([num])
    ds = ds_min()
    ds.SOPClassUID = "1.2.840.10008.5.1.4.1.1.88.33"
    ds.Modality = "SR"
    ds.ValueType = "CONTAINER"
    ds.ConceptNameCodeSequence = Sequence([
        _code("111690", "DCM", "Macular Grid Thickness and Volume Report")])
    ds.ContentSequence = Sequence([findings])
    a = _app(qtbot)
    _open(a, qtbot, tmp_path, ds, "report.dcm")
    assert not _shown(a) and a._sector_panel.cards == []
