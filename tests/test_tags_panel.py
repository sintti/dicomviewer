"""SRS-052 — the tags panel beside the image (Unit / Widget / Integration).

TC-TAGS-01 .. TC-TAGS-07. Isolated QSettings scope (``iso_settings``).
"""

from __future__ import annotations

import pytest
from pydicom.dataelem import DataElement
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QHelpEvent
from PySide6.QtWidgets import QStyleOptionViewItem, QToolTip

from dicomviewer.app.window import DicomViewerApp
from dicomviewer.core.tag_groups import GROUPS, group_of
from dicomviewer.ui import tag_tree as treemod
from dicomviewer.ui import tags_panel as panelmod
from dicomviewer.ui.tag_tree import DicomTagTree, element_rows, is_group
from factory import ds_min, ds_monochrome2

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")


def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1400, 800)
    a.show()
    qtbot.waitExposed(a)
    return a


def _groups(tree):
    return [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]


def _ds_every_group():
    ds = ds_monochrome2()
    ds.StudyDate = "20260114"
    ds.SeriesNumber = 3
    ds.Manufacturer = "ACME"
    ds.SliceThickness = "1.5"            # (0018,0050): acquisition
    ds.SpecificCharacterSet = "ISO_IR 100"   # (0008,0005): other
    ds.add(DataElement(0x00091010, "LO", "private"))
    return ds


# ── TC-TAGS-01 ───────────────────────────────────────────────────────────────

def test_TC_TAGS_01_panel_sits_right_of_the_image(qtbot, tmp_path):
    """AC-052-1."""
    a = _app(qtbot)
    panel = a.tags_panel
    assert a._splitter.widget(0) is a._right_tabs
    assert a._splitter.widget(1) is panel
    assert panel.tree is a.tag_tree
    image_right = a.image_panel.mapTo(a, a.image_panel.rect().topRight()).x()
    assert panel.mapTo(a, panel.rect().topLeft()).x() > image_right
    assert abs(panel.width() - panelmod.TAGS_PANEL_WIDTH) <= 12
    assert panel.label.text() == "TAGS"
    assert panel.head.height() == panelmod.TAGS_HEAD_HEIGHT
    # Inside the viewer area: under the header strip, above the status bar.
    assert panel.mapTo(a, panel.rect().topLeft()).y() > a.header_strip.y()
    # A wider window widens the image, not the panel.
    width = panel.width()
    a.resize(1600, 800)
    qtbot.waitUntil(lambda: a._splitter.width() > 1400, timeout=3000)
    assert panel.width() == width


# ── TC-TAGS-02 ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("keyword_or_tag, group", [
    ("PatientName", "Patient"), ("PatientBirthDate", "Patient"),
    ("StudyInstanceUID", "Study"), ("AccessionNumber", "Study"),
    ("Modality", "Series"), ("SeriesInstanceUID", "Series"),
    ("BodyPartExamined", "Series"),
    ("Manufacturer", "Equipment"), ("SoftwareVersions", "Equipment"),
    ("SliceThickness", "Acquisition"), ("KVP", "Acquisition"),
    ("SOPInstanceUID", "Image"), ("Rows", "Image"), ("PixelData", "Image"),
    ("SpecificCharacterSet", "Other"), (0x00091010, "Other"),
])
def test_TC_TAGS_02_each_element_has_one_group(keyword_or_tag, group):
    """AC-052-2."""
    from pydicom.datadict import tag_for_keyword
    tag = (tag_for_keyword(keyword_or_tag) if isinstance(keyword_or_tag, str)
           else keyword_or_tag)
    assert group_of(tag) == group


# ── TC-TAGS-03 ───────────────────────────────────────────────────────────────

def test_TC_TAGS_03_groups_in_order_each_counting_its_rows():
    """AC-052-2, AC-052-3."""
    tree = DicomTagTree()
    ds = _ds_every_group()
    tree.populate(ds)
    groups = _groups(tree)
    assert [g.text(0) for g in groups] == list(GROUPS)
    assert all(is_group(g) and g.isExpanded() for g in groups)
    for g in groups:
        assert g.childCount() > 0
        assert all(group_of(g.child(i).data(0, Qt.ItemDataRole.UserRole).tag) == g.text(0)
                   for i in range(g.childCount()))
    # Every element once, in dataset order within its group.
    assert len(element_rows(tree)) == len(ds)
    patient = groups[0]
    assert [patient.child(i).text(2) for i in range(patient.childCount())] == [
        e.keyword for e in ds if group_of(e.tag) == "Patient"]
    # A file without, say, equipment tags has no Equipment heading.
    tree.populate(ds_min())
    assert "Equipment" not in [g.text(0) for g in _groups(tree)]


# ── TC-TAGS-04 ───────────────────────────────────────────────────────────────

def test_TC_TAGS_04_headings_are_not_elements(qtbot):
    """AC-052-4: no match, no edit, no selection; hidden when nothing under it shows."""
    tree = DicomTagTree(editable=True)
    tree.populate(_ds_every_group())
    emitted = []
    tree.edit_requested.connect(lambda *args: emitted.append(args))
    heading = _groups(tree)[0]
    assert heading.data(0, Qt.ItemDataRole.UserRole) is None
    assert not heading.flags() & Qt.ItemFlag.ItemIsSelectable
    tree.itemDoubleClicked.emit(heading, 0)
    assert emitted == []

    tree.filter("patient")              # the Patient heading's own name
    assert all(not is_group(m) for m in tree._matches)
    tree.filter("ACME")
    shown = [g.text(0) for g in _groups(tree) if not g.isHidden()]
    assert shown == ["Equipment"]
    tree.filter("")
    assert not any(g.isHidden() for g in _groups(tree))


# ── TC-TAGS-05 ───────────────────────────────────────────────────────────────

def _paint_texts(tree, item, monkeypatch):
    """The strings the delegate draws for *item*, in order."""
    drawn = []
    from PySide6.QtGui import QImage, QPainter
    image = QImage(400, 60, QImage.Format.Format_RGB32)
    painter = QPainter(image)
    real = QPainter.drawText
    monkeypatch.setattr(QPainter, "drawText",
                        lambda self, *args: (drawn.append(args[-1]), real(self, *args))[1])
    option = QStyleOptionViewItem()
    option.rect = image.rect()
    tree.itemDelegate().paint(painter, option, tree.indexFromItem(item))
    painter.end()
    monkeypatch.setattr(QPainter, "drawText", real)
    return drawn


def test_TC_TAGS_05_row_shows_name_number_and_value(qtbot, monkeypatch):
    """AC-052-5: name and (gggg,eeee) above the value, two lines high."""
    tree = DicomTagTree()
    tree.populate(_ds_every_group())
    row = next(r for r in element_rows(tree) if r.text(2) == "PatientName")
    drawn = _paint_texts(tree, row, monkeypatch)
    assert "Patient's Name" in drawn
    assert any(t.endswith("(0010,0010)") and "PN" in t for t in drawn)
    assert row.text(3) in drawn
    option = QStyleOptionViewItem()
    delegate = tree.itemDelegate()
    assert delegate.sizeHint(option, tree.indexFromItem(row)).height() == \
        treemod.ELEMENT_ROW_HEIGHT
    heading = _groups(tree)[0]
    assert delegate.sizeHint(option, tree.indexFromItem(heading)).height() == \
        treemod.GROUP_ROW_HEIGHT
    assert _paint_texts(tree, heading, monkeypatch) == [str(heading.childCount()), "Patient"]


# ── TC-TAGS-06 ───────────────────────────────────────────────────────────────

def test_TC_TAGS_06_long_value_cut_short_whole_on_hover(qtbot, monkeypatch):
    """AC-052-6: elided in the row, whole (and literal) in the tooltip."""
    tree = DicomTagTree()
    ds = ds_min()
    long_uid = "1.2.826.0.1.3680043.8.498." + "1234567890" * 3 + "12345678"   # 64
    ds.StudyInstanceUID = long_uid
    ds.StudyDescription = "<b>bold?</b>"
    tree.populate(ds)
    row = next(r for r in element_rows(tree) if r.text(2) == "StudyInstanceUID")
    drawn = _paint_texts(tree, row, monkeypatch)
    value_drawn = drawn[-1]
    assert value_drawn != long_uid and value_drawn.endswith("…")
    assert long_uid.startswith(value_drawn[:-1])

    shown = []
    monkeypatch.setattr(QToolTip, "showText", lambda pos, text, *a: shown.append(text))
    index = tree.indexFromItem(row)
    event = QHelpEvent(QEvent.Type.ToolTip, QPoint(5, 5), QPoint(5, 5))
    assert tree.itemDelegate().helpEvent(event, tree, QStyleOptionViewItem(), index)
    assert shown == [long_uid]

    markup = next(r for r in element_rows(tree) if r.text(2) == "StudyDescription")
    tree.itemDelegate().helpEvent(event, tree, QStyleOptionViewItem(),
                                  tree.indexFromItem(markup))
    assert "&lt;b&gt;" in shown[-1]


# ── TC-TAGS-07 ───────────────────────────────────────────────────────────────

def test_TC_TAGS_07_old_tree_left_split_is_not_restored(qtbot):
    """AC-052-7: the split saved when the tree was on the left is left alone."""
    first = DicomViewerApp()
    qtbot.addWidget(first)
    first._splitter.setSizes([300, 900])      # the old way round: tree 300 wide
    first.settings.setValue("splitter_state", first._splitter.saveState())
    first.settings.remove("splitter_state_tags_right")
    first.settings.sync()

    a = _app(qtbot)
    assert abs(a._splitter.sizes()[1] - panelmod.TAGS_PANEL_WIDTH) <= 12
