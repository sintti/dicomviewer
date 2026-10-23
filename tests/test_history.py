"""SRS-080 — undo, redo and the Changes tab (design D7).

TC-HIST-01 .. TC-HIST-13. A unit case drives :mod:`dicomviewer.core.history`;
the window cases edit through the real tags panel (``TagEditDialog`` faked,
as ``tests/test_edit_integration.py`` does) and the real sector wheels
(``QInputDialog`` faked), on files written to a temporary folder. The design
is ``aidocs/design/improvements/D7-undo-redo-changes.md``.
"""

from __future__ import annotations

import json

import pydicom
import pytest
from pydicom import Dataset, Sequence
from pydicom.dataelem import DataElement
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from dicomviewer.app import file_io as fileiomod
from dicomviewer.app.settings_store import CHANGES_TAB
from dicomviewer.app.window import DicomViewerApp
from dicomviewer.core.history import (
    SECTOR_WHEEL, SEQUENCE_EDITOR, TAGS, apply, change_for, edited_paths, path_of,
    snapshot, unsaved_text,
)
from dicomviewer.ui.changes_view import DONE, EDITING_OFF, HOLLOW
from dicomviewer.ui.tag_tree import EDITED_ROLE, element_rows
from factory import ds_flat_multivr, ds_topcon

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")

THICKNESS = 0x00180050


def _ds():
    ds = ds_flat_multivr()
    ds.add(DataElement(THICKNESS, "DS", "5.0"))
    ds.add(DataElement(0x00081032, "SQ", Sequence([_item("A"), _item("B")])))
    return ds


def _item(code):
    item = Dataset()
    item.CodeValue = code
    return item


def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1400, 900)
    a.show()
    qtbot.waitExposed(a)
    return a


def _open(a, qtbot, tmp_path, ds=None, name="a.dcm"):
    path = tmp_path / name
    (ds or _ds()).save_as(str(path), enforce_file_format=False)
    a.load_file(str(path))
    qtbot.waitUntil(lambda: not a._loading, timeout=5000)
    QApplication.processEvents()
    return str(path)


def _row(a, tag_text, tree=None):
    for row in element_rows(tree or a.tag_tree):
        if row.text(0) == tag_text:
            return row
    raise AssertionError(f"no row {tag_text}")


def _edit(a, monkeypatch, tag_text, value):
    class _Dialog:
        def __init__(self, element, parent=None):
            pass

        def exec(self):
            return QDialog.DialogCode.Accepted

        def get_result_value(self):
            return value

    monkeypatch.setattr(fileiomod, "TagEditDialog", _Dialog)
    a.tag_tree.itemDoubleClicked.emit(_row(a, tag_text), 0)
    QApplication.processEvents()


def _thickness(a):
    return str(a._dataset[THICKNESS].value)


# ── TC-HIST-01 ───────────────────────────────────────────────────────────────

def test_TC_HIST_01_a_change_finds_its_element_by_path():
    """AC-1: a change keeps copies of the value before and after, finds its
    element by path inside sequences, and undoes and redoes there even after
    the sequence around it was replaced; the edited paths follow the marker."""
    ds = _ds()
    inner = ds[0x00081032].value[1][0x00080100]
    assert path_of(ds, inner) == ((0x00081032, 1), 0x00080100)
    before = snapshot(inner)
    inner.value = "Z"
    change = change_for(ds, inner, before)
    assert change.before == "B" and change.after == "Z" and change.origin == TAGS
    assert change.location == "(0008,1032)[1] › (0008,0100)"
    assert change.before_text == "B" and change.after_text == "Z"
    assert change_for(ds, inner, snapshot(inner)) is None       # nothing changed
    # The sequence replaced by another step: the change still finds its element.
    ds[0x00081032].value = Sequence([_item("A"), _item("Z")])
    assert apply(ds, change, undo=True).value == "B"
    assert ds[0x00081032].value[1].CodeValue == "B"
    assert apply(ds, change, undo=False).value == "Z"
    assert edited_paths(ds, [change], 0, 1) == {change.path}
    assert edited_paths(ds, [change], 1, 1) == set()
    apply(ds, change, undo=True)
    assert edited_paths(ds, [change], 1, 0) == {change.path}
    assert unsaved_text("rnfl_od.dcm", 3) == "rnfl_od.dcm has 3 unsaved changes."
    assert unsaved_text("a.dcm", 1) == "a.dcm has 1 unsaved change."


# ── TC-HIST-02 ───────────────────────────────────────────────────────────────

def test_TC_HIST_02_undo_and_redo_a_tag_edit(qtbot, tmp_path, monkeypatch):
    """AC-1, AC-2, AC-3: a tag edit is one step; Undo names it and puts the
    value back in the dataset and every view, the row current; Redo makes it
    again; the bullet follows the saved marker."""
    a = _app(qtbot)
    _open(a, qtbot, tmp_path)
    assert not a.undo_action.isEnabled() and a.undo_action.text() == "&Undo"
    _edit(a, monkeypatch, "(0018,0050)", 2.5)
    history = a.document.history
    assert history.count() == 1 and history.command(0).change.origin == TAGS
    assert a.undo_action.text() == "&Undo Slice Thickness"
    assert a.undo_action.shortcut() == QKeySequence(QKeySequence.StandardKey.Undo)
    assert QKeySequence("Ctrl+Shift+Z") in a.redo_action.shortcuts()
    assert a.windowTitle().startswith("• ")
    a.tag_tree.setCurrentItem(_row(a, "(0010,0010)"))

    a.undo_action.trigger()
    assert _thickness(a) == "5.0" and _row(a, "(0018,0050)").text(3) == "5.0"
    assert a.tag_tree.currentItem() is _row(a, "(0018,0050)")
    assert not a._modified and not a.windowTitle().startswith("• ")
    assert a.redo_action.text() == "&Redo Slice Thickness"
    a.redo_action.trigger()
    assert _thickness(a) == "2.5" and _row(a, "(0018,0050)").text(3) == "2.5"
    assert a._modified and a.windowTitle().startswith("• ")


# ── TC-HIST-03 ───────────────────────────────────────────────────────────────

def test_TC_HIST_03_a_sector_wheel_edit_is_a_step(qtbot, tmp_path, qid):
    """AC-1, AC-2: a wheel's edit is a step named for its sector; undone, the
    payload and the wheel show the value before."""
    a = _app(qtbot)
    _open(a, qtbot, tmp_path, ds_topcon("rnfl"), "rnfl.dcm")
    panel = a._sector_panel
    wheel = panel._rnfl_widget
    before = wheel.value(3)
    label = wheel.sector_label(3)
    qid("88", True)
    panel._on_rnfl_sector_clicked(3)
    change = a.document.history.command(0).change
    assert change.origin == SECTOR_WHEEL and change.name == label
    assert change.location == f"(3F93,101F)[1] › {label}"
    assert change.after_text == "88.0" or change.after_text.startswith("88")
    assert a.undo_action.text() == f"&Undo {label}"
    a.undo_edit()
    payload = json.loads(a._dataset[0x3F93101F].value[1][0x3F931023].value)
    assert float(payload["12_N"]) == pytest.approx(float(before))
    assert panel._rnfl_widget.value(3) == pytest.approx(before)
    a.redo_edit()
    assert panel._rnfl_widget.value(3) == pytest.approx(88.0)


# ── TC-HIST-04 ───────────────────────────────────────────────────────────────

def test_TC_HIST_04_a_sequence_edit_is_a_step(qtbot, tmp_path, monkeypatch):
    """AC-1: a sequence edited as DICOM JSON is one step from the sequence
    editor; undone, its items and their rows come back."""
    a = _app(qtbot)
    _open(a, qtbot, tmp_path)
    _edit(a, monkeypatch, "(0008,1032)", Sequence([_item("Q")]))
    change = a.document.history.command(0).change
    assert change.origin == SEQUENCE_EDITOR
    assert change.before_text == "[Sequence: 2 items]"
    assert change.after_text == "[Sequence: 1 item]"
    assert _row(a, "(0008,1032)").childCount() == 1
    a.undo_edit()
    assert [i.CodeValue for i in a._dataset[0x00081032].value] == ["A", "B"]
    assert _row(a, "(0008,1032)").childCount() == 2
    assert a.tag_tree.currentItem() is _row(a, "(0008,1032)")


# ── TC-HIST-05 ───────────────────────────────────────────────────────────────

def test_TC_HIST_05_save_moves_the_marker_and_keeps_the_history(qtbot, tmp_path, monkeypatch):
    """AC-3: saving moves the saved marker and keeps the steps; undoing past
    it is unsaved again, redoing back to it is not."""
    a = _app(qtbot)
    path = _open(a, qtbot, tmp_path)
    _edit(a, monkeypatch, "(0018,0050)", 2.5)
    _edit(a, monkeypatch, "(0018,0050)", 3.5)
    a.save_file()
    assert not a._modified and a.document.history.count() == 2
    assert str(pydicom.dcmread(path, force=True)[THICKNESS].value) == "3.5"
    a.undo_edit()
    assert a._modified and a.document.unsaved_steps == 1
    assert a.windowTitle().startswith("• ")
    a.redo_edit()
    assert not a._modified


# ── TC-HIST-06 ───────────────────────────────────────────────────────────────

def test_TC_HIST_06_unsaved_signals(qtbot, tmp_path, monkeypatch):
    """AC-4: the slot header has the bullet and the count, said to a screen
    reader too; an edited row says so, until its value is the saved one."""
    a = _app(qtbot)
    a.set_slot_layout(2)
    _open(a, qtbot, tmp_path)
    header = a.active_slot.header
    _edit(a, monkeypatch, "(0018,0050)", 2.5)
    _edit(a, monkeypatch, "(0010,0010)", "Edited^Name")
    assert header.name.startswith("• ") and header.changes_text == "2 unsaved changes"
    assert "2 unsaved changes" in header.accessibleName()
    row = _row(a, "(0018,0050)")
    assert row.data(0, EDITED_ROLE)
    assert row.data(2, Qt.ItemDataRole.AccessibleTextRole).endswith(", edited")
    assert not _row(a, "(0008,0060)").data(0, EDITED_ROLE)
    _edit(a, monkeypatch, "(0018,0050)", "5.0")          # back to the saved value
    assert not _row(a, "(0018,0050)").data(0, EDITED_ROLE)
    assert header.changes_text == "3 unsaved changes"    # the steps are still steps
    a.document.history.setIndex(0)
    assert not _row(a, "(0010,0010)").data(0, EDITED_ROLE)
    assert header.changes_text == "" and not header.name.startswith("• ")


# ── TC-HIST-07 ───────────────────────────────────────────────────────────────

def test_TC_HIST_07_changes_tab(qtbot, tmp_path, monkeypatch):
    """AC-5: Changes lists the saved state and each step with its time,
    element, name, before → after and origin; choosing a row moves the
    history to it; undone steps stay, muted, until a new edit replaces them."""
    a = _app(qtbot)
    _open(a, qtbot, tmp_path)
    a.show_changes()
    view = a.changes_view
    assert view.empty.text() == "No changes since the file was opened."
    _edit(a, monkeypatch, "(0018,0050)", 2.5)
    _edit(a, monkeypatch, "(0010,0010)", "Edited^Name")
    rows = view.rows()
    assert rows[0][0] == HOLLOW and rows[0][2] == "Opened from disk"
    assert rows[1][0] == DONE and rows[1][2:] == [
        "(0018,0050)", "Slice Thickness", "5.0 → 2.5", "Tags"]
    assert len(rows[1][1]) == 5 and rows[1][1][2] == ":"     # HH:MM
    assert a.bottom_panel.badge("changes") == "2"
    assert view.table.currentItem() is view.table.topLevelItem(2)

    view.table.itemClicked.emit(view.table.topLevelItem(1), 0)
    assert a.document.history.index() == 1 and _thickness(a) == "2.5"
    assert str(a._dataset.PatientName) != "Edited^Name"
    undone = view.table.topLevelItem(2)
    assert view.rows()[2][0] == HOLLOW and undone.font(2).italic()
    assert a.bottom_panel.badge("changes") == "1"
    view.table.itemClicked.emit(view.table.topLevelItem(0), 0)   # everything undone
    assert a.document.history.index() == 0 and not a._modified
    view.table.setCurrentItem(view.table.topLevelItem(2))
    QTest.keyClick(view.table, Qt.Key.Key_Return)
    assert a.document.history.index() == 2
    a.undo_edit()
    _edit(a, monkeypatch, "(0018,0050)", 9.5)            # replaces the undone step
    assert [r[3] for r in view.rows()[1:]] == ["Slice Thickness", "Slice Thickness"]
    a.save_file()
    assert view.rows()[2][5].startswith("Tags · saved ")
    a.document.history.clear()
    a._history_changed(a.active_slot)
    assert view.empty.text().startswith("No changes since it was saved at ")


# ── TC-HIST-08 ───────────────────────────────────────────────────────────────

def test_TC_HIST_08_revert_file(qtbot, tmp_path, monkeypatch):
    """AC-6: Revert File asks once, naming the file and the count, then reads
    the file again and clears the history; Cancel changes nothing."""
    a = _app(qtbot)
    _open(a, qtbot, tmp_path, name="rnfl_od.dcm")
    assert not a.revert_action.isEnabled()
    for value in (2.5, 3.5, 4.5):
        _edit(a, monkeypatch, "(0018,0050)", value)
    assert a.revert_action.isEnabled()
    asked = []
    monkeypatch.setattr(a, "_confirm_revert", lambda name, n: asked.append((name, n)) or False)
    assert not a.revert_file() and _thickness(a) == "4.5"
    monkeypatch.setattr(a, "_confirm_revert", lambda name, n: asked.append((name, n)) or True)
    a.changes_view.revert_button.click()
    qtbot.waitUntil(lambda: not a._loading, timeout=5000)
    assert asked == [("rnfl_od.dcm", 3), ("rnfl_od.dcm", 3)]
    assert _thickness(a) == "5.0" and not a._modified
    assert a.document.history.count() == 0 and not a.revert_action.isEnabled()


def test_TC_HIST_08b_revert_confirmation_wording(qtbot, tmp_path, monkeypatch):
    """AC-6: the confirmation's words, and Cancel as its default."""
    a = _app(qtbot)
    seen = {}

    def fake_exec(box):
        seen["text"], seen["more"] = box.text(), box.informativeText()
        seen["default"] = box.defaultButton().text()
        seen["buttons"] = [b.text() for b in box.buttons()]
        return 0

    monkeypatch.setattr(QMessageBox, "exec", fake_exec)
    assert not a._confirm_revert("rnfl_od.dcm", 3)
    assert seen["text"] == "Revert rnfl_od.dcm?"
    assert seen["more"] == ("Your 3 unsaved changes are discarded and the file is read "
                            "again from disk. This cannot be undone.")
    assert "Revert" in seen["buttons"] and seen["default"] == "Cancel"


# ── TC-HIST-09 ───────────────────────────────────────────────────────────────

def test_TC_HIST_09_edit_menu_only_in_editing_sessions(qtbot, tmp_path, monkeypatch):
    """AC-7: the Edit menu sits between File and View in an editing session,
    and is absent, with its shortcuts, in a read-only one."""
    a = _app(qtbot)
    titles = [m.text() for m in a.menuBar().actions()]
    assert titles[:3] == ["&File", "&Edit", "&View"]
    assert [x.text() for x in a.edit_menu.actions() if x.text()] == [
        "&Undo", "&Redo", "Show &Changes", "Re&vert File…"]
    assert a.show_changes_action.shortcut() == QKeySequence("Ctrl+Shift+H")
    _open(a, qtbot, tmp_path)
    a.set_editing_enabled(False)
    assert "&Edit" not in [m.text() for m in a.menuBar().actions()]
    assert a.undo_action is None and a.edit_menu is None
    shortcuts = {s.toString() for action in a.findChildren(type(a.panel_toggle_action))
                 for s in action.shortcuts()}
    assert QKeySequence(QKeySequence.StandardKey.Undo).toString() not in shortcuts
    a.show_changes() if False else a.bottom_panel.set_current("changes")
    a.set_bottom_panel_shown(True)
    assert a.changes_view.empty.text() == EDITING_OFF
    a.set_editing_enabled(True)
    assert [m.text() for m in a.menuBar().actions()][:3] == ["&File", "&Edit", "&View"]


# ── TC-HIST-10 ───────────────────────────────────────────────────────────────

def test_TC_HIST_10_replacing_a_modified_file_names_the_count(qtbot, tmp_path, monkeypatch, qmb):
    """AC-8: opening another file in a slot with unsaved changes still asks,
    naming how many; a new file starts a new history."""
    a = _app(qtbot)
    _open(a, qtbot, tmp_path, name="rnfl_od.dcm")
    _edit(a, monkeypatch, "(0018,0050)", 2.5)
    _edit(a, monkeypatch, "(0018,0050)", 3.5)
    calls = qmb(QMessageBox.StandardButton.Discard)
    _open(a, qtbot, tmp_path, name="other.dcm")
    question = [c for c in calls if c[0] == "question"]
    assert len(question) == 1
    assert question[0][1][2].startswith("rnfl_od.dcm has 2 unsaved changes.")
    assert a.current_file.endswith("other.dcm") and a.document.history.count() == 0


# ── TC-HIST-11 ───────────────────────────────────────────────────────────────

def test_TC_HIST_11_active_slot_and_text_fields_keep_their_own_undo(qtbot, tmp_path, monkeypatch):
    """AC-2: Undo acts on the active slot's history alone; with focus in a
    text field, Ctrl+Z is the field's."""
    a = _app(qtbot)
    a.set_slot_layout(2)
    _open(a, qtbot, tmp_path, name="a.dcm")
    _edit(a, monkeypatch, "(0018,0050)", 2.5)
    a.activate_slot(a.slots[1])
    _open(a, qtbot, tmp_path, name="b.dcm")
    _edit(a, monkeypatch, "(0018,0050)", 7.5)
    a.activate_slot(a.slots[0])
    assert a.undo_action.isEnabled()
    a.undo_edit()
    assert str(a.slots[0].document.dataset[THICKNESS].value) == "5.0"
    assert str(a.slots[1].document.dataset[THICKNESS].value) == "7.5"
    assert not a.undo_action.isEnabled()
    a.activate_slot(a.slots[1])
    assert a.undo_action.text() == "&Undo Slice Thickness"

    box = a.filter_box
    box.setFocus()
    QApplication.processEvents()
    QTest.keyClicks(box, "patient")
    QTest.keySequence(box, QKeySequence(QKeySequence.StandardKey.Undo))
    QApplication.processEvents()
    assert box.text() == ""
    assert str(a.slots[1].document.dataset[THICKNESS].value) == "7.5"


# ── TC-HIST-12 ───────────────────────────────────────────────────────────────

def test_TC_HIST_12_an_edit_to_the_same_value_is_no_step(qtbot, tmp_path, monkeypatch, qid):
    """AC-3: a tag or wheel value OK'd as it was is no step and leaves the
    file unmodified, so undoing later edits still reaches the saved state."""
    a = _app(qtbot)
    _open(a, qtbot, tmp_path)
    _edit(a, monkeypatch, "(0018,0050)", "5.0")
    assert not a.document.modified and a.document.history.count() == 0
    assert not a.windowTitle().startswith("•")
    _edit(a, monkeypatch, "(0018,0050)", "6")
    _edit(a, monkeypatch, "(0018,0050)", "7")
    a.undo_edit()
    a.undo_edit()
    assert _thickness(a) == "5.0"
    assert not a.document.modified and not a.windowTitle().startswith("•")

    _open(a, qtbot, tmp_path, ds_topcon("rnfl"), "rnfl.dcm")
    panel = a._sector_panel
    qid(f"{panel._rnfl_widget.value(3):.2f}", True)
    panel._on_rnfl_sector_clicked(3)
    assert not a.document.modified and a.document.history.count() == 0


# ── TC-HIST-13 ───────────────────────────────────────────────────────────────

def test_TC_HIST_13_a_tab_with_no_count_keeps_no_room_for_one(qtbot):
    """AC-4 (the tab's count): a tab whose count went back to none is as wide
    as before it had one, with no gap left by the badge."""
    a = _app(qtbot)
    panel, tabs = a.bottom_panel, a.bottom_panel.tabs
    index = panel.keys.index(CHANGES_TAB)
    panel.set_badge(CHANGES_TAB, 0)
    QApplication.processEvents()
    bare = tabs.tabRect(index).width()
    panel.set_badge(CHANGES_TAB, 12)
    QApplication.processEvents()
    assert tabs.tabRect(index).width() > bare and panel.badge(CHANGES_TAB) == "12"
    panel.set_badge(CHANGES_TAB, 0)
    QApplication.processEvents()
    assert tabs.tabRect(index).width() == bare and panel.badge(CHANGES_TAB) == ""
    assert tabs.tabButton(index, tabs.ButtonPosition.RightSide) is None
