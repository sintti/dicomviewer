"""TEST_CASES §3.5 — DicomTagTree (Widget).

Headless QApplication. The tree is instantiated directly and driven through its
public surface: ``populate`` / ``filter`` / ``expandAll`` / ``collapseAll`` and
the ``edit_requested`` signal via ``itemDoubleClicked``. The three cases the
spec labels Integration (TC-TREE-11, -22, -23) build a real ``DicomViewerApp``.

TC-TREE-01 .. TC-TREE-24.
"""

from __future__ import annotations

import sys

import pytest
from pydicom import Dataset, Sequence
from pydicom.dataelem import DataElement
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFontInfo
from PyQt6.QtWidgets import QHeaderView, QLabel, QLineEdit, QTreeWidget

from main import DicomTagTree, DicomViewerApp, format_value, tag_str
from factory import (
    ds_bad_element,
    ds_flat_multivr,
    ds_min,
    ds_nested_sq,
)

pytestmark = pytest.mark.usefixtures("qapp")

RM = QHeaderView.ResizeMode
USER_ROLE = Qt.ItemDataRole.UserRole


# ── helpers ──────────────────────────────────────────────────────────────────

def _top_rows(tree):
    r = tree.invisibleRootItem()
    return [r.child(i) for i in range(r.childCount())]


def _cols(item):
    return tuple(item.text(c) for c in range(4))


def _walk(item):
    yield item
    for i in range(item.childCount()):
        yield from _walk(item.child(i))


def _all_rows(tree):
    r = tree.invisibleRootItem()
    for i in range(r.childCount()):
        yield from _walk(r.child(i))


def _row_by_desc(tree, desc):
    for it in _all_rows(tree):
        if it.text(2) == desc:
            return it
    raise AssertionError(f"no row with description {desc!r}")


def _effectively_visible(item):
    """Not hidden and every ancestor expanded."""
    if item.isHidden():
        return False
    p = item.parent()
    while p is not None:
        if p.isHidden() or not p.isExpanded():
            return False
        p = p.parent()
    return True


# ── TC-TREE-01 ───────────────────────────────────────────────────────────────

def test_TC_TREE_01_one_row_per_element_columns_and_order():
    ds = ds_flat_multivr()
    tree = DicomTagTree()
    tree.populate(ds)

    rows = _top_rows(tree)
    keys = list(ds.keys())
    # AC-010-6: exactly one top-level row per element.
    assert len(rows) == len(keys)

    # Row order == dataset iteration order, not sorted-tag order.
    got_tags = [r.text(0) for r in rows]
    assert got_tags == [tag_str(ds[k].tag) for k in keys]
    assert got_tags != sorted(got_tags)

    by_tag = {r.text(0): r for r in rows}
    # (a) Pixel Data / OB row — hard-coded literals, not a re-computed format_value.
    px = by_tag["(7FE0,0010)"]
    assert px.text(1) == "OB"
    assert px.text(3) == "[Pixel Data: 32 bytes]"
    # (b) an ordinary LO row.
    lo = by_tag["(0008,103E)"]
    assert _cols(lo) == ("(0008,103E)", "LO", "SeriesDescription", "ACME Hospital")


# ── TC-TREE-02 ───────────────────────────────────────────────────────────────

def test_TC_TREE_02_header_labels_and_column_sizing():
    tree = DicomTagTree()
    hdr = tree.headerItem()
    assert [hdr.text(i) for i in range(4)] == ["Tag", "VR", "Description", "Value"]

    h = tree.header()
    assert h.sectionResizeMode(0) == RM.ResizeToContents
    assert h.sectionResizeMode(1) == RM.ResizeToContents
    assert h.sectionResizeMode(2) == RM.Interactive
    assert h.sectionResizeMode(3) == RM.Stretch
    assert tree.columnWidth(2) == 240


# ── TC-TREE-03 ───────────────────────────────────────────────────────────────

def test_TC_TREE_03_alternating_rows_and_single_selection():
    tree = DicomTagTree()
    assert tree.alternatingRowColors() is True
    assert tree.selectionMode() == QTreeWidget.SelectionMode.SingleSelection


# ── TC-TREE-04 ───────────────────────────────────────────────────────────────

@pytest.mark.xfail(
    sys.platform != "darwin",
    strict=True,
    reason="Known deviation (finding Q3): the tree hard-codes QFont('Menlo'), "
    "which does not resolve to a fixed-pitch face off macOS. Target after fix: "
    "QFontDatabase.systemFont(FixedFont) so QFontInfo(font).fixedPitch() is True "
    "on every platform.",
)
def test_TC_TREE_04_rows_drawn_in_fixed_width_font():
    tree = DicomTagTree()
    assert QFontInfo(tree.font()).fixedPitch() is True


# ── TC-TREE-05 ───────────────────────────────────────────────────────────────

def test_TC_TREE_05_nested_sq_item_rows_recurse_three_levels():
    ds = ds_nested_sq(depth=3)
    tree = DicomTagTree()
    tree.populate(ds)
    tree.expandAll()

    sq = _top_rows(tree)[-1]
    assert sq.text(1) == "SQ"
    assert sq.childCount() == 2  # expandable

    def item_rows(node):
        return [node.child(i) for i in range(node.childCount())
                if node.child(i).text(0).startswith("Item ")]

    lvl1 = item_rows(sq)
    assert [r.text(0) for r in lvl1] == ["Item 0", "Item 1"]

    it0 = lvl1[0]
    cv1 = [it0.child(i) for i in range(it0.childCount()) if it0.child(i).text(2) == "CodeValue"][0]
    assert cv1.text(3) == "L1I0"
    sq2 = [it0.child(i) for i in range(it0.childCount()) if it0.child(i).text(1) == "SQ"][0]
    lvl2 = item_rows(sq2)
    assert [r.text(0) for r in lvl2] == ["Item 0", "Item 1"]
    sq3 = [lvl2[0].child(i) for i in range(lvl2[0].childCount()) if lvl2[0].child(i).text(1) == "SQ"][0]
    lvl3 = item_rows(sq3)
    assert [r.text(0) for r in lvl3] == ["Item 0", "Item 1"]
    cv3 = lvl3[1].child(0)
    assert cv3.text(2) == "CodeValue" and cv3.text(3) == "L3I1"


# ── TC-TREE-06 ───────────────────────────────────────────────────────────────

def test_TC_TREE_06_item_rows_blank_cols_mid_colour_empty_sq_non_expandable():
    ds = ds_min()
    it = Dataset()
    it.CodeValue = "C1"
    ds.add(DataElement(0x00082112, "SQ", Sequence([it, Dataset()])))  # 2 items
    ds.add(DataElement(0x00081140, "SQ", Sequence([])))               # 0 items
    tree = DicomTagTree()
    tree.populate(ds)

    two = _row_by_desc(tree, "SourceImageSequence")
    item0 = two.child(0)
    assert item0.text(0) == "Item 0"
    assert (item0.text(1), item0.text(2), item0.text(3)) == ("", "", "")
    assert item0.foreground(0).color() == tree.palette().mid().color()

    empty = _row_by_desc(tree, "ReferencedImageSequence")
    assert empty.childCount() == 0
    assert empty.text(3) == format_value(ds[0x00081140]) == "[Sequence: 0 items]"


# ── TC-TREE-07 ───────────────────────────────────────────────────────────────

def test_TC_TREE_07_on_load_top_level_expanded_items_collapsed():
    tree = DicomTagTree()
    tree.populate(ds_flat_multivr())
    sq = _row_by_desc(tree, "SourceImageSequence")
    assert sq.isExpanded() is True
    for i in range(sq.childCount()):
        assert sq.child(i).isExpanded() is False


# ── TC-TREE-08 ───────────────────────────────────────────────────────────────

def test_TC_TREE_08_raising_element_gives_red_error_row_rest_renders():
    ds = ds_bad_element("comma_ds")  # 5 well-formed elements + 1 raiser
    tree = DicomTagTree()
    tree.populate(ds)

    rows = _top_rows(tree)
    assert len(rows) == 6
    err = [r for r in rows if r.text(2) == "<decode error>"]
    assert len(err) == 1
    e = err[0]
    assert e.text(0) == "(0028,1051)"
    assert e.text(1) == "??"
    assert e.text(3).startswith("<unreadable:")
    assert e.foreground(3).color() == QColor("red")
    assert all(r.text(2) != "<decode error>" for r in rows if r is not e)


# ── TC-TREE-09 ───────────────────────────────────────────────────────────────

def test_TC_TREE_09_comma_decimal_ds_one_error_row_rest_complete():
    ds = ds_bad_element("comma_ds")
    tree = DicomTagTree()
    tree.populate(ds)
    rows = _top_rows(tree)
    err = [r for r in rows if r.text(2) == "<decode error>"]
    assert len(err) == 1
    normal = [r for r in rows if r is not err[0]]
    assert len(normal) == 5
    assert all(r.foreground(3).color() != QColor("red") for r in normal)


# ── TC-TREE-10 ───────────────────────────────────────────────────────────────

@pytest.mark.xfail(
    strict=True,
    reason="Known deviation (finding T1): populate()'s SQ branch iterates "
    "element.value unguarded ('for i, seq_item in enumerate(element.value)'), so "
    "an SQ whose iteration raises propagates out of populate(), violating "
    "SRS-013 AC-013-6. Target after fix: that element renders as a single "
    "non-expandable row, the rest of the dataset still renders, populate() does "
    "not raise.",
)
def test_TC_TREE_10_uninspectable_sq_non_expandable_tree_survives():
    ds = ds_bad_element("sq_len_raises")
    tree = DicomTagTree()
    tree.populate(ds)  # must not raise
    rows = _top_rows(tree)
    assert len(rows) == 6
    sq = rows[-1]
    assert sq.childCount() == 0  # single non-expandable row


# ── TC-TREE-11 (Integration) ─────────────────────────────────────────────────

def test_TC_TREE_11_empty_dataset_shows_placeholder_row(qtbot):
    app = DicomViewerApp()
    qtbot.addWidget(app)
    app._show_placeholder()
    root = app.tag_tree.invisibleRootItem()
    assert root.childCount() == 1
    assert root.child(0).text(0) == "Open a DICOM file to view its tags"


# ── TC-TREE-12 ───────────────────────────────────────────────────────────────

def test_TC_TREE_12_repopulate_clears_prior_rows():
    tree = DicomTagTree()
    tree.populate(ds_flat_multivr())
    second = ds_min()
    tree.populate(second)
    got = sorted(r.text(0) for r in _top_rows(tree))
    assert got == sorted(tag_str(second[k].tag) for k in second.keys())


# ── TC-TREE-13 ───────────────────────────────────────────────────────────────

def test_TC_TREE_13_double_click_editable_row_emits_edit_requested():
    ds = ds_flat_multivr()
    tree = DicomTagTree()
    tree.populate(ds)
    pn = _row_by_desc(tree, "PatientName")

    got = []
    tree.edit_requested.connect(lambda el, it: got.append((el, it)))
    tree.setCurrentItem(pn)               # models the preceding press
    tree.itemDoubleClicked.emit(pn, 0)

    assert len(got) == 1
    assert got[0][0] is pn.data(0, USER_ROLE)
    assert got[0][0].keyword == "PatientName"
    assert tree.selectedItems() == [pn]


# ── TC-TREE-14 ───────────────────────────────────────────────────────────────

def test_TC_TREE_14_double_click_binary_row_silent_no_emit_keeps_selection(qmb):
    calls = qmb(None)
    ds = ds_min()
    ds.add(DataElement(0x7FE00010, "OB", b"\x00" * 16))
    ds.add(DataElement(0x00090010, "OB", b"\x01" * 8))  # private OB
    tree = DicomTagTree()
    tree.populate(ds)

    got = []
    tree.edit_requested.connect(lambda el, it: got.append(el))

    for tagtxt in ("(7FE0,0010)", "(0009,0010)"):
        row = [r for r in _top_rows(tree) if r.text(0) == tagtxt][0]
        tree.setCurrentItem(row)
        tree.itemDoubleClicked.emit(row, 0)
        assert tree.selectedItems() == [row]

    assert got == []
    assert calls == []


# ── TC-TREE-15 ───────────────────────────────────────────────────────────────

def test_TC_TREE_15_double_click_item_row_does_nothing():
    tree = DicomTagTree()
    tree.populate(ds_nested_sq(depth=1))
    sq = _top_rows(tree)[-1]
    item0 = sq.child(0)
    assert item0.text(0) == "Item 0"

    got = []
    tree.edit_requested.connect(lambda el, it: got.append(el))
    tree.itemDoubleClicked.emit(item0, 0)
    assert got == []


# ── filter fixture ───────────────────────────────────────────────────────────

def _filter_ds():
    ds = ds_min()
    ds.PatientName = "DOE^JANE"
    ds.PatientID = "0010ABC"
    ds.Modality = "OCT"
    return ds


# ── TC-TREE-16 ───────────────────────────────────────────────────────────────

def test_TC_TREE_16_filter_ci_trimmed_substring_across_all_columns():
    tree = DicomTagTree()
    tree.populate(_filter_ds())

    tree.filter("  PATIENT ")
    vis = {r.text(2) for r in _all_rows(tree) if not r.isHidden()}
    assert "PatientName" in vis and "PatientID" in vis
    assert "Modality" not in vis and "SOPClassUID" not in vis

    tree.filter("0010")
    vis = {r.text(2) for r in _all_rows(tree) if not r.isHidden()}
    assert vis == {"PatientName", "PatientID"}   # tag fragment + value fragment

    tree.filter("jane")
    vis = {r.text(2) for r in _all_rows(tree) if not r.isHidden()}
    assert vis == {"PatientName"}                # value fragment only


# ── TC-TREE-17 ───────────────────────────────────────────────────────────────

def test_TC_TREE_17_filter_non_matching_parent_of_match_stays_visible():
    ds = ds_min()
    it = Dataset()
    it.PatientID = "MATCHME"
    ds.add(DataElement(0x00081140, "SQ", Sequence([it])))
    tree = DicomTagTree()
    tree.populate(ds)

    tree.filter("PatientID")
    sq = _row_by_desc(tree, "ReferencedImageSequence")
    assert not sq.isHidden()
    assert not sq.child(0).isHidden()           # Item 0
    assert not sq.child(0).child(0).isHidden()  # the PatientID match


# ── TC-TREE-18 ───────────────────────────────────────────────────────────────

def test_TC_TREE_18_filter_all_descendants_of_match_stay_visible():
    ds = ds_min()
    it = Dataset()
    it.CodeValue = "aaa"
    it.CodeMeaning = "bbb"
    it.CodingSchemeDesignator = "ccc"
    ds.add(DataElement(0x00081140, "SQ", Sequence([it])))
    tree = DicomTagTree()
    tree.populate(ds)

    tree.filter("ReferencedImageSequence")
    sq = _row_by_desc(tree, "ReferencedImageSequence")
    assert not sq.isHidden()
    item0 = sq.child(0)
    assert not item0.isHidden()
    assert item0.childCount() == 3
    assert all(not item0.child(i).isHidden() for i in range(3))


# ── TC-TREE-19 ───────────────────────────────────────────────────────────────

@pytest.mark.xfail(
    strict=True,
    reason="Known deviation (finding T2): filter() calls setExpanded(True) only "
    "on rows that match the text themselves, never on the ancestor chain of a "
    "matching descendant. A match nested under a collapsed SQ/Item has its "
    "hidden flag cleared but stays unreachable, violating SRS-014 AC-014-8. "
    "Target after fix: every ancestor of a match is expanded.",
)
def test_TC_TREE_19_filter_matching_rows_auto_expand():
    ds = ds_min()
    it = Dataset()
    it.PatientComments = "needle"
    ds.add(DataElement(0x00081140, "SQ", Sequence([it])))
    tree = DicomTagTree()
    tree.populate(ds)
    tree.collapseAll()

    tree.filter("needle")
    sq = _row_by_desc(tree, "ReferencedImageSequence")
    assert sq.isExpanded() is True
    assert sq.child(0).isExpanded() is True


# ── TC-TREE-20 ───────────────────────────────────────────────────────────────

def test_TC_TREE_20_clearing_filter_restores_rows_without_undoing_expansion():
    ds = ds_min()
    it = Dataset()
    it.PatientComments = "xyz"
    ds.add(DataElement(0x00081140, "SQ", Sequence([it])))
    tree = DicomTagTree()
    tree.populate(ds)
    tree.collapseAll()

    tree.filter("xyz")           # step 3: auto-expands the matching row(s)
    after_filter = {id(r): r.isExpanded() for r in _all_rows(tree)}

    tree.filter("")             # step 4: clear
    assert all(not r.isHidden() for r in _all_rows(tree))   # AC-014-10: all restored
    # AC-014-12: clearing does not restore the pre-filter collapse state — the
    # expansion left by step 3 is untouched.
    assert {id(r): r.isExpanded() for r in _all_rows(tree)} == after_filter


# ── TC-TREE-21 ───────────────────────────────────────────────────────────────

def test_TC_TREE_21_expand_all_collapse_all_wiring():
    ds = ds_nested_sq(depth=3)
    tree = DicomTagTree()
    tree.populate(ds)
    mid = _top_rows(tree)[-1].child(0).child(1)  # a mid-tree row
    tree.setCurrentItem(mid)

    tree.expandAll()
    total = sum(1 for _ in _all_rows(tree))
    assert sum(1 for r in _all_rows(tree) if _effectively_visible(r)) == total

    tree.collapseAll()
    top = _top_rows(tree)
    assert sum(1 for r in _all_rows(tree) if _effectively_visible(r)) == len(top)


# ── TC-TREE-22 (Integration) ─────────────────────────────────────────────────

def test_TC_TREE_22_filter_field_label_placeholder_clear_button(qtbot):
    app = DicomViewerApp()
    qtbot.addWidget(app)
    assert isinstance(app.filter_box, QLineEdit)
    assert any(l.text() == " Filter: " for l in app.findChildren(QLabel))
    assert app.filter_box.placeholderText() == "Tag, name, or value…"
    assert app.filter_box.isClearButtonEnabled() is True


# ── TC-TREE-23 (Integration) ─────────────────────────────────────────────────

def test_TC_TREE_23_load_file_clears_filter_without_rerunning_filter(qtbot, tmp_path):
    app = DicomViewerApp()
    qtbot.addWidget(app)

    a = tmp_path / "a.dcm"
    b = tmp_path / "b.dcm"
    ds_min().save_as(str(a), enforce_file_format=False)
    ds_min().save_as(str(b), enforce_file_format=False)

    calls = []
    orig = app.tag_tree.filter
    app.tag_tree.filter = lambda text, *a, **k: (calls.append(text), orig(text))[1]

    app.load_file(str(a))
    app.filter_box.setText("PatientName")   # user keystroke -> filter runs
    assert calls and calls[-1] == "PatientName"

    calls.clear()
    app.load_file(str(b))
    assert app.filter_box.text() == ""      # AC-014-11: field cleared
    assert calls == []                      # clear did not re-run filter()

    app.filter_box.setText("z")             # control: a real keystroke still filters
    assert calls == ["z"]


# ── TC-TREE-24 ───────────────────────────────────────────────────────────────

def test_TC_TREE_24_filter_matching_nothing_hides_every_row_no_raise():
    ds = ds_flat_multivr()
    tree = DicomTagTree()
    tree.populate(ds)
    n_before = tree.invisibleRootItem().childCount()

    tree.filter("zznomatch_qqq")
    assert all(r.isHidden() for r in _all_rows(tree))
    assert tree.invisibleRootItem().childCount() == n_before  # no placeholder injected

    tree.filter("")
    assert all(not r.isHidden() for r in _all_rows(tree))
