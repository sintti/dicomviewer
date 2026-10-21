"""Every view follows an edit, whichever view made it (Integration).

Audit P3 item 20: each edit path refreshed only the views it knew about.
After a sector edit the tag tree went on showing the old payload; after an
edit in the tree the wheels went on showing the old values, and when the
edit moved the sector item within its sequence the next wheel click wrote
into the item that had taken its place.

TC-DOC-01 .. TC-DOC-03.
"""

from __future__ import annotations

import json

import pytest
from pydicom import Sequence
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog

from dicomviewer.app import file_io as fileiomod
from dicomviewer.app.window import DicomViewerApp
from dicomviewer.sectors.tags import SECTOR_PAYLOAD, SECTOR_SEQUENCE
from factory import filler_item, rnfl_item, rnfl_payload, topcon_seq

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")


def _app(qtbot, ds, tmp_path):
    app = DicomViewerApp()
    qtbot.addWidget(app)
    path = tmp_path / "study.dcm"
    ds.save_as(str(path), enforce_file_format=False)
    app.load_file(str(path))
    return app


def _rows(item):
    for i in range(item.childCount()):
        yield item.child(i)
        yield from _rows(item.child(i))


def _row_of(app, element):
    for row in _rows(app.tag_tree.invisibleRootItem()):
        if row.data(0, Qt.ItemDataRole.UserRole) is element:
            return row
    raise AssertionError("no row for the element")


def _payload(app, index):
    raw = app._dataset[SECTOR_SEQUENCE].value[index][SECTOR_PAYLOAD].value
    return json.loads(raw.decode() if isinstance(raw, bytes) else raw)


def _edit_in_tree(app, monkeypatch, row, value):
    class _Dialog:
        def __init__(self, element, parent=None):
            pass

        def exec(self):
            return QDialog.DialogCode.Accepted

        def get_result_value(self):
            return value

    monkeypatch.setattr(fileiomod, "TagEditDialog", _Dialog)
    app.tag_tree.itemDoubleClicked.emit(row, 0)


# ── TC-DOC-01 ────────────────────────────────────────────────────────────────

def test_TC_DOC_01_a_sector_edit_refreshes_its_tag_tree_row(qtbot, qid, tmp_path):
    app = _app(qtbot, topcon_seq(rnfl_item()), tmp_path)
    qid("88", True)
    app._sector_panel._on_rnfl_sector_clicked(3)            # 12_N
    element = app._dataset[SECTOR_SEQUENCE].value[0][SECTOR_PAYLOAD]
    row = _row_of(app, element)
    assert '"12_N": 88' in row.text(3)
    app.tag_tree.filter('"12_n": 88')
    assert app.tag_tree.match_count == 1
    assert app._modified and app.windowTitle().startswith("• ")


# ── TC-DOC-02 ────────────────────────────────────────────────────────────────

def test_TC_DOC_02_a_tree_edit_of_the_payload_refreshes_the_wheels(
        qtbot, monkeypatch, tmp_path):
    app = _app(qtbot, topcon_seq(rnfl_item()), tmp_path)
    element = app._dataset[SECTOR_SEQUENCE].value[0][SECTOR_PAYLOAD]
    payload = rnfl_payload()
    payload["12_S"] = 123.0
    _edit_in_tree(app, monkeypatch, _row_of(app, element), json.dumps(payload))
    assert app._sector_panel._rnfl_widget.value(0) == 123.0


# ── TC-DOC-03 ────────────────────────────────────────────────────────────────

def test_TC_DOC_03_a_wheel_edit_after_items_moved_writes_the_right_item(
        qtbot, monkeypatch, qid, qmb, tmp_path):
    app = _app(qtbot, topcon_seq(filler_item(), rnfl_item()), tmp_path)
    assert app._sector_panel._rnfl.item_index == 1
    seq_element = app._dataset[SECTOR_SEQUENCE]
    moved = Sequence([seq_element.value[1], seq_element.value[0]])  # RNFL first now
    _edit_in_tree(app, monkeypatch, _row_of(app, seq_element), moved)
    assert app._sector_panel._rnfl.item_index == 0

    calls = qmb()
    qid("77", True)
    app._sector_panel._on_rnfl_sector_clicked(0)            # 12_S
    assert [c for c in calls if c[0] == "warning"] == []
    assert _payload(app, 0)["12_S"] == 77.0
