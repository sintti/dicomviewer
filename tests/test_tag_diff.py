"""SRS-078 — tag differences between slots.

TC-DIFF-01 .. TC-DIFF-14. Unit cases drive :mod:`dicomviewer.core.tag_diff`;
the window cases drive the bottom panel's Differences tab over a real main
window. The design is ``aidocs/design/improvements/D5-tag-diff.md``.
"""

from __future__ import annotations

import csv
import io

import pytest
from pydicom.dataelem import DataElement
from pydicom.dataset import Dataset
from pydicom.sequence import Sequence
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from dicomviewer.app import settings_store as ss
from dicomviewer.app.window import DicomViewerApp
from dicomviewer.core.tag_diff import (
    A_ONLY, B_ONLY, CHANGED, DEFAULT_CATEGORIES, KIND_TEXT, PIXELS, PRIVATE, SAME,
    UIDS, IgnoreList, compare, diff_csv, parse_tag, summarise,
)
from dicomviewer.ui.diff_view import NOT_TWO
from dicomviewer.ui.tags_panel import OPEN, RAIL
from factory import ds_monochrome2

pytestmark = pytest.mark.usefixtures("qapp")

NOTHING = IgnoreList(frozenset())


def _kinds(rows):
    return {r.location: r.kind for r in rows}


def _pair():
    a, b = ds_monochrome2(), ds_monochrome2()
    a.PatientName, b.PatientName = "Doe^Jane", "Doe^John"
    a.StudyDescription = "only in A"
    b.SeriesDescription = "only in B"
    return a, b


# ── TC-DIFF-01 ───────────────────────────────────────────────────────────────

def test_TC_DIFF_01_changed_a_only_b_only_in_order():
    """AC-078-1: elements match by tag; each is Changed, A only, B only or
    Same, in A's order with B's own placed where they fall in tag order."""
    a, b = _pair()
    rows = compare(a, b)
    kinds = _kinds(rows)
    assert kinds["(0010,0010)"] == CHANGED
    assert kinds["(0008,1030)"] == A_ONLY
    assert kinds["(0008,103E)"] == B_ONLY
    assert kinds["(0008,0060)"] == SAME
    tags = [r.tag for r in rows if len(r.path) == 1 and r.tag >> 16 != 2]
    assert tags == sorted(tags)
    name = next(r for r in rows if r.location == "(0010,0010)")
    assert (name.name, name.a, name.b) == ("Patient's Name", "Doe^Jane", "Doe^John")
    only_b = next(r for r in rows if r.kind == B_ONLY)
    assert only_b.a is None and only_b.b == "only in B"
    # Each file has its own UIDs: left out by default, Changed without.
    counts = summarise(rows, IgnoreList()).counts
    assert (counts[CHANGED], counts[A_ONLY], counts[B_ONLY]) == (1, 1, 1)
    assert summarise(rows, NOTHING).counts[CHANGED] > 1


# ── TC-DIFF-02 ───────────────────────────────────────────────────────────────

def _code(value):
    item = Dataset()
    item.CodeValue = value
    return item


def test_TC_DIFF_02_sequences_by_index():
    """AC-078-2: items match by index; a different item count is one Changed
    row; the common items' differences carry their path."""
    a, b = ds_monochrome2(), ds_monochrome2()
    a.ProcedureCodeSequence = Sequence([_code("1"), _code("2")])
    b.ProcedureCodeSequence = Sequence([_code("1"), _code("9"), _code("3")])
    rows = compare(a, b)
    seq = next(r for r in rows if r.location == "(0008,1032)")
    assert (seq.kind, seq.a, seq.b) == (CHANGED, "2 items", "3 items")
    inner = [r for r in rows if r.location.startswith("(0008,1032)[")]
    assert [(r.location, r.kind) for r in inner] == [
        ("(0008,1032)[0] › (0008,0100)", SAME), ("(0008,1032)[1] › (0008,0100)", CHANGED)]
    assert inner[1].path == ((0x00081032, 1), 0x00080100)
    # Equal counts: the sequence is Same, its items' differences listed.
    b.ProcedureCodeSequence = Sequence([_code("1"), _code("9")])
    rows = compare(a, b)
    assert _kinds(rows)["(0008,1032)"] == SAME
    assert _kinds(rows)["(0008,1032)[1] › (0008,0100)"] == CHANGED
    # A sequence one file lacks: it and everything in it are that side's.
    del b.ProcedureCodeSequence
    only = [r for r in compare(a, b) if r.location.startswith("(0008,1032)")]
    assert {r.kind for r in only} == {A_ONLY} and len(only) == 3


# ── TC-DIFF-03 ───────────────────────────────────────────────────────────────

def test_TC_DIFF_03_pixel_data_by_length_and_content_never_decoded(monkeypatch):
    """AC-078-3: Pixel Data by length, then a hash of its bytes; not decoded."""
    a, b = ds_monochrome2(), ds_monochrome2()

    def refuse(self):
        raise AssertionError("Pixel Data was decoded")

    monkeypatch.setattr(type(a), "pixel_array", property(refuse))
    pixel = lambda rows: next(r for r in rows if r.location == "(7FE0,0010)")  # noqa: E731
    assert pixel(compare(a, b)).kind == SAME
    b.PixelData = bytes(len(a.PixelData))
    row = pixel(compare(a, b))
    assert row.kind == CHANGED and row.b == f"{len(a.PixelData):,} bytes, other content"
    b.PixelData = a.PixelData + b"\0\0"
    assert pixel(compare(a, b)).b.endswith("other length")


# ── TC-DIFF-04 ───────────────────────────────────────────────────────────────

def test_TC_DIFF_04_values_compared_as_stored_value_by_value():
    """AC-078-1: values are compared as pydicom holds them, not as text;
    a multi-valued element value by value."""
    a, b = ds_monochrome2(), ds_monochrome2()
    a.SliceThickness, b.SliceThickness = "1.0", "1"
    a.PixelSpacing, b.PixelSpacing = ["0.5", "0.5"], ["0.50", "0.5"]
    a.ImageType, b.ImageType = ["ORIGINAL", "PRIMARY"], ["ORIGINAL", "SECONDARY"]
    kinds = _kinds(compare(a, b))
    assert kinds["(0018,0050)"] == SAME             # 1.0 and 1 are one number
    assert kinds["(0028,0030)"] == SAME
    assert kinds["(0008,0008)"] == CHANGED


# ── TC-DIFF-05 ───────────────────────────────────────────────────────────────

def test_TC_DIFF_05_ignore_list():
    """AC-078-4: by default UIDs, dates and times and file meta are left out
    and counted; categories and single elements change what is left out."""
    a, b = _pair()
    b.SOPInstanceUID = "1.2.3.4"
    b.file_meta.MediaStorageSOPInstanceUID = "1.2.3.4"
    a.StudyDate, b.StudyDate = "20240101", "20250101"
    rows = compare(a, b)
    default = summarise(rows, IgnoreList())
    assert IgnoreList().categories == DEFAULT_CATEGORIES
    left = {r.location for r in default.rows}
    assert "(0008,0018)" not in left and "(0008,0020)" not in left
    assert not any(loc.startswith("(0002,") for loc in left)
    assert default.ignored == sum(1 for r in rows if IgnoreList().ignores(r))
    assert default.by_category[UIDS] >= 2
    nothing = summarise(rows, NOTHING)
    ignored_changes = [r for r in rows if r.kind == CHANGED and IgnoreList().ignores(r)]
    assert {"(0008,0018)", "(0008,0020)", "(0002,0003)"} <= {r.location for r in ignored_changes}
    assert nothing.counts[CHANGED] == default.counts[CHANGED] + len(ignored_changes)
    by_tag = summarise(rows, IgnoreList(frozenset(), (0x00100010,)))
    assert "(0010,0010)" not in {r.location for r in by_tag.rows}
    assert by_tag.by_category["tags"] == 1
    # Kept as JSON; tags by (gggg,eeee) or keyword.
    kept = IgnoreList(frozenset({PRIVATE, PIXELS}), (0x00100010, 0x00080020))
    assert IgnoreList.from_json(kept.to_json()) == kept
    assert IgnoreList.from_json("{broken") == IgnoreList()
    assert [parse_tag(t) for t in ("(0010,0010)", "0010,0020", "00100030", "StudyDate",
                                   "nonsense")] == [0x00100010, 0x00100020, 0x00100030,
                                                    0x00080020, None]


# ── TC-DIFF-06 ───────────────────────────────────────────────────────────────

def test_TC_DIFF_06_private_elements_by_tag_with_their_creator():
    """Private elements match by tag; their creator is compared too."""
    a, b = ds_monochrome2(), ds_monochrome2()
    for ds, creator, value in ((a, "ACME 1.0", "x"), (b, "OTHER", "x")):
        ds.add(DataElement(0x00090010, "LO", creator))
        ds.add(DataElement(0x00091001, "LO", value))
    kinds = _kinds(compare(a, b))
    assert kinds["(0009,0010)"] == CHANGED and kinds["(0009,1001)"] == SAME
    rows = summarise(compare(a, b), IgnoreList(frozenset({PRIVATE})))
    assert not any(r.location.startswith("(0009,") for r in rows.rows)


# ── TC-DIFF-07 ───────────────────────────────────────────────────────────────

def test_TC_DIFF_07_csv_names_both_files():
    """AC-078-8: the rows given, under a line naming both files; the kind
    in words, so that a spreadsheet does not take + or − for a formula."""
    a, b = _pair()
    rows = [r for r in compare(a, b) if r.kind != SAME]
    data = diff_csv(rows, "A · /x/a.dcm", "B · /x/b.dcm")
    lines = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
    assert lines[0] == ["Compared", "A: A · /x/a.dcm", "B: B · /x/b.dcm"]
    assert lines[1] == ["Difference", "Tag path", "Name", "A value", "B value"]
    assert ["B only", "(0008,103E)", "Series Description", "", "only in B"] in lines
    assert len(lines) == 2 + len(rows)


# ── window helpers ───────────────────────────────────────────────────────────

def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1400, 900)
    a.show()
    qtbot.waitExposed(a)
    return a


def _open(a, qtbot, tmp_path, ds, name, slot):
    a.activate_slot(a.slots[slot])
    path = tmp_path / name
    ds.save_as(str(path), enforce_file_format=False)
    a.load_file(str(path))
    qtbot.waitUntil(lambda: not a._loading, timeout=5000)
    QApplication.processEvents()
    return str(path)


def _two(a, qtbot, tmp_path):
    a.set_slot_layout(2)
    first, second = _pair()
    _open(a, qtbot, tmp_path, first, "vendor_a.dcm", 0)
    _open(a, qtbot, tmp_path, second, "vendor_b.dcm", 1)
    a.activate_slot(a.slots[0])
    a.show_differences()
    QApplication.processEvents()


def _table_rows(a):
    table = a.diff_view.table
    return [[table.topLevelItem(i).text(c) for c in range(5)]
            for i in range(table.topLevelItemCount())]


# ── TC-DIFF-08 ───────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
def test_TC_DIFF_08_tab_lists_the_pair(qtbot, tmp_path):
    """AC-078-1, AC-078-7: with two DICOM files in slots the tab compares the
    active slot's with the other's; toggles with counts; columns headed with
    the letters and names; kinds by symbol and word; the tab's badge."""
    a = _app(qtbot)
    a.show_differences()
    assert a.bottom_panel.current == "differences"
    assert a.diff_view.empty.text() == NOT_TWO
    _two(a, qtbot, tmp_path)
    view = a.diff_view
    header = view.table.headerItem()
    assert [header.text(i) for i in range(5)] == [
        "Difference", "Element", "Name", "A · vendor_a.dcm", "B · vendor_b.dcm"]
    rows = _table_rows(a)
    assert ["≠ Changed", "(0010,0010)", "Patient's Name", "Doe^Jane", "Doe^John"] in rows
    assert ["− A only", "(0008,1030)", "Study Description", "only in A", "—"] in rows
    assert ["+ B only", "(0008,103E)", "Series Description", "—", "only in B"] in rows
    assert all(r[0] != KIND_TEXT[SAME] for r in rows)       # Same off at first
    assert view.toggles[CHANGED].text().startswith("≠ Changed ")
    assert view.toggles[A_ONLY].text() == "A only 1"
    assert view.toggles[B_ONLY].text() == "B only 1"
    assert not view.toggles[SAME].isChecked()
    assert a.bottom_panel.badge("differences") == str(len(rows))
    assert view.ignore_label.text().startswith("Ignoring UIDs, dates and times, file meta · ")
    view.toggles[SAME].setChecked(True)
    assert len(_table_rows(a)) > len(rows)
    assert view.other_combo.itemText(0) == "B · vendor_b.dcm"
    # Slot B active: B is on the left.
    a.activate_slot(a.slots[1])
    QApplication.processEvents()
    header = view.table.headerItem()
    assert (header.text(3), header.text(4)) == ("B · vendor_b.dcm", "A · vendor_a.dcm")
    assert ["+ B only", "(0008,1030)", "Study Description", "—", "only in A"] in _table_rows(a)
    # The shortcut.
    assert a.compare_action.shortcut().toString() == "Ctrl+Shift+D"


# ── TC-DIFF-09 ───────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
def test_TC_DIFF_09_choosing_the_other_slot(qtbot, tmp_path):
    """The combo lists the other slots with a DICOM file; the choice is
    kept for the pair while both keep their files."""
    a = _app(qtbot)
    a.set_slot_layout(4)
    first, second = _pair()
    _open(a, qtbot, tmp_path, first, "a.dcm", 0)
    _open(a, qtbot, tmp_path, second, "b.dcm", 1)
    third = ds_monochrome2()
    third.PatientName = "Third^One"
    _open(a, qtbot, tmp_path, third, "c.dcm", 2)
    a.activate_slot(a.slots[0])
    a.show_differences()
    combo = a.diff_view.other_combo
    assert [combo.itemText(i) for i in range(combo.count())] == ["B · b.dcm", "C · c.dcm"]
    combo.activated.emit(1)
    assert a.diff_pair()[1].letter == "C"
    assert ["≠ Changed", "(0010,0010)", "Patient's Name", "Doe^Jane", "Third^One"] in _table_rows(a)
    a.activate_slot(a.slots[1])
    a.activate_slot(a.slots[0])
    assert a.diff_pair()[1].letter == "C"                    # kept
    _open(a, qtbot, tmp_path, ds_monochrome2(), "c2.dcm", 2)
    a.activate_slot(a.slots[0])
    assert a.diff_pair()[1].letter == "B"                    # C's file changed


# ── TC-DIFF-10 ───────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
def test_TC_DIFF_10_selecting_a_row_selects_in_both_tags_panels(qtbot, tmp_path):
    """AC-078-5: a row selects its element in both slots' tags panels; a
    folded panel stays folded, and Enter opens it; a side without the
    element selects nothing."""
    a = _app(qtbot)
    _two(a, qtbot, tmp_path)
    a.slots[1].tags_dock.set_state(RAIL)
    table = a.diff_view.table
    name_row = next(i for i in range(table.topLevelItemCount())
                    if table.topLevelItem(i).text(1) == "(0010,0010)")
    table.setCurrentItem(table.topLevelItem(name_row))
    for slot in a.slots[:2]:
        current = slot.tag_tree.currentItem()
        assert current is not None and current.text(0) == "(0010,0010)"
    assert a.slots[1].tags_dock.state == RAIL
    table.setFocus()
    QTest.keyClick(table, Qt.Key.Key_Return)
    assert a.slots[1].tags_dock.state == OPEN
    only_a = next(i for i in range(table.topLevelItemCount())
                  if table.topLevelItem(i).text(1) == "(0008,1030)")
    table.setCurrentItem(table.topLevelItem(only_a))
    assert a.slots[0].tag_tree.currentItem().text(0) == "(0008,1030)"
    assert not a.slots[1].tag_tree.selectedItems()


# ── TC-DIFF-11 ───────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
def test_TC_DIFF_11_live(qtbot, tmp_path):
    """AC-078-6: an edit in either file, or another file in either slot,
    updates the list; closed, the panel is compared when it opens."""
    a = _app(qtbot)
    _two(a, qtbot, tmp_path)
    a.activate_slot(a.slots[1])
    a._dataset.PatientName = "Doe^Jane"
    a._mark_modified(a.tag_tree, a._dataset["PatientName"])
    a.activate_slot(a.slots[0])
    assert "(0010,0010)" not in [r[1] for r in _table_rows(a)]
    a.set_bottom_panel_shown(False)
    other = ds_monochrome2()
    other.PatientName = "Someone^Else"
    _open(a, qtbot, tmp_path, other, "b2.dcm", 1)
    a.activate_slot(a.slots[0])
    a.show_differences()
    assert ["≠ Changed", "(0010,0010)", "Patient's Name", "Doe^Jane", "Someone^Else"] in \
        _table_rows(a)


# ── TC-DIFF-12 ───────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
def test_TC_DIFF_12_ignore_list_dialog(qtbot, tmp_path, monkeypatch):
    """AC-078-4: the ignore list's categories and elements are changed in its
    dialog, kept as a setting and offered in Settings › Viewing; with only
    ignored elements differing, the tab says so."""
    a = _app(qtbot)
    _two(a, qtbot, tmp_path)

    def edit(dialog):
        assert "(" in dialog.boxes[UIDS].text()             # its count in this pair
        dialog.boxes[UIDS].setChecked(False)
        dialog.tag_edit.setText("PatientName")
        dialog.add_from_edit()
        dialog.tag_edit.setText("(0008,1030)")
        dialog.add_from_edit()
        dialog.tag_edit.setText("(0008,103E)")
        dialog.add_from_edit()
        dialog.tag_edit.setText("not a tag")
        dialog.add_from_edit()
        assert "not a tag" in dialog.error.text()
        assert [c.text() for c in dialog.chip_buttons()] == [
            "(0010,0010)  ×", "(0008,1030)  ×", "(0008,103E)  ×"]
        dialog.chip_buttons()[2].click()
        return True

    monkeypatch.setattr(a, "_run_dialog", edit)
    assert a.edit_diff_ignore()
    ignore = a.diff_ignore()
    assert UIDS not in ignore.categories and ignore.tags == (0x00100010, 0x00081030)
    assert a.store.get(ss.DIFF_IGNORE) == ignore.to_json()
    locations = [r[1] for r in _table_rows(a)]
    assert "(0010,0010)" not in locations and "(0008,103E)" in locations
    assert "2 elements" in a.diff_view.ignore_label.text()
    # Only ignored elements differ: said so, with how many.
    a.store.set(ss.DIFF_IGNORE, IgnoreList(DEFAULT_CATEGORIES,
                                           (0x00100010, 0x00081030, 0x0008103E)).to_json())
    assert a.diff_view.empty.text().startswith("No differences outside the ignored elements. ")
    assert a.diff_view.empty.isVisible()
    rows = {row.key: row for c in a._settings_categories() if c.name == "Viewing"
            for row in c.rows}
    assert rows["diff_ignore"].action == a.edit_diff_ignore


# ── TC-DIFF-13 ───────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
def test_TC_DIFF_13_export_csv(qtbot, tmp_path, monkeypatch):
    """AC-078-8: Export CSV writes the rows shown and names both files."""
    a = _app(qtbot)
    _two(a, qtbot, tmp_path)
    target = tmp_path / "out.csv"
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a_, **k: (str(target), "")))
    a.diff_view.toggles[A_ONLY].setChecked(False)
    a.diff_view.export_button.click()
    lines = list(csv.reader(io.StringIO(target.read_bytes().decode("utf-8-sig"))))
    assert lines[0][1].endswith("vendor_a.dcm") and lines[0][2].endswith("vendor_b.dcm")
    kinds = {line[0] for line in lines[2:]}
    assert "A only" not in kinds and "B only" in kinds
    assert len(lines) - 2 == len(a.diff_view.shown_rows())


# ── TC-DIFF-14 ───────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
def test_TC_DIFF_14_badge_pill_empty_tabs_and_one_file(qtbot, tmp_path):
    """A tab with nothing to count shows no badge; one DICOM file only says
    that a second is needed, and the combo is not offered."""
    a = _app(qtbot)
    a.set_bottom_panel_shown(True)
    tabs = a.bottom_panel.tabs
    for index in range(tabs.count()):
        badge = tabs.tabButton(index, tabs.ButtonPosition.RightSide)
        assert badge is None or badge.isHidden()
    _open(a, qtbot, tmp_path, ds_monochrome2(), "one.dcm", 0)
    a.show_differences()
    assert a.diff_view.empty.text() == NOT_TWO
    assert a.diff_view.controls.isHidden()
    assert a.bottom_panel.badge("differences") == ""


# ── TC-DIFF-15 ───────────────────────────────────────────────────────────────

def test_TC_DIFF_15_nan_in_both_files_is_the_same():
    """AC-078-1: an FD or FL that is NaN in both files is the same value, one
    value at a time; NaN against a number is a change."""
    a, b = ds_monochrome2(), ds_monochrome2()
    for ds in (a, b):
        ds.add_new(0x00189087, "FD", float("nan"))           # Diffusion b-value
        ds.add_new(0x00189089, "FD", [1.0, float("nan"), 0.0])
    a.add_new(0x00181318, "DS", "1")
    b.add_new(0x00181318, "DS", "1.0")
    kinds = _kinds(compare(a, b))
    assert kinds["(0018,9087)"] == SAME and kinds["(0018,9089)"] == SAME
    b[0x00189087].value = 2.0
    b[0x00189089].value = [1.0, 2.0, 0.0]
    kinds = _kinds(compare(a, b))
    assert kinds["(0018,9087)"] == CHANGED and kinds["(0018,9089)"] == CHANGED


# ── TC-DIFF-16 ───────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
def test_TC_DIFF_16_pixel_data_hashed_once_per_file(qtbot, tmp_path, monkeypatch):
    """AC-078-3, AC-078-6: stepping files in one slot hashes only the file
    opened, not the other slot's again; an edit hashes that file afresh, and
    the badge stays live on another tab."""
    import dicomviewer.app.differences as diffmod
    hashed = []
    real = diffmod.pixel_digest

    def counting(element):
        hashed.append(len(element.value))
        return real(element)

    monkeypatch.setattr(diffmod, "pixel_digest", counting)
    a = _app(qtbot)
    a.set_slot_layout(2)
    a.set_bottom_panel_shown(True)
    a.bottom_panel.set_current("problems")
    _open(a, qtbot, tmp_path, ds_monochrome2(), "b.dcm", 1)
    first, second = ds_monochrome2(), ds_monochrome2()
    first.PatientName = "First^Name"
    second.PatientName, second.StudyDescription = "Second^Name", "only in A"
    _open(a, qtbot, tmp_path, first, "a1.dcm", 0)
    assert len(hashed) == 2
    badge = a.bottom_panel.badge("differences")
    assert badge
    _open(a, qtbot, tmp_path, second, "a2.dcm", 0)
    assert len(hashed) == 3                 # B's digest was kept
    assert a.bottom_panel.badge("differences") != badge
    a.activate_slot(a.slots[1])
    a._differences_changed(a.slots[1])      # an edit in B
    assert len(hashed) == 4
