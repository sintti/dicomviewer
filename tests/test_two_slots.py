"""SRS-056 — two slots side by side (Widget / Integration).

TC-TWO-01 .. TC-TWO-08. Isolated QSettings scope (``iso_settings``).
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from dicomviewer.app import file_io
from dicomviewer.app.window import DicomViewerApp, LAYOUT_SETTING
from dicomviewer.ui import theme as themes
from dicomviewer.ui.tag_tree import element_rows
from dicomviewer.ui.tags_panel import HIDDEN, OPEN, RAIL, TAGS_STATE_SETTING
from factory import ds_monochrome2

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")


def _app(qtbot, layout=None):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1400, 800)
    a.show()
    qtbot.waitExposed(a)
    if layout:
        a.set_slot_layout(layout)
    return a


def _folder(tmp_path, count=3):
    folder = tmp_path / "study"
    folder.mkdir(exist_ok=True)
    paths = []
    for i in range(count):
        ds = ds_monochrome2()
        ds.PatientID = f"P{i}"
        ds.SeriesDescription = f"Series {i}"
        path = folder / f"s{i}.dcm"
        ds.save_as(str(path), enforce_file_format=False)
        paths.append(str(path))
    return paths


def _load(a, qtbot, path):
    a.load_file(path)
    qtbot.waitUntil(lambda: not a._loading, timeout=5000)


def _settle(qtbot):
    qtbot.wait(30)
    QApplication.processEvents()


def _patient_ids(slot):
    return [r.text(3) for r in element_rows(slot.tag_tree) if r.text(2) == "PatientID"]


# ── TC-TWO-01 ────────────────────────────────────────────────────────────────

def test_TC_TWO_01_layout_switcher_offers_one_and_two(qtbot):
    """AC-056-1: in the title bar and the View menu, one pressed, remembered."""
    a = _app(qtbot)
    one, two = a.layout_actions[1], a.layout_actions[2]
    view = next(m.menu() for m in a.menuBar().actions() if m.text() == "&View")
    layout_menu = next(m.menu() for m in view.actions() if m.text() == "&Layout")
    for action in (one, two):
        assert action in a.title_bar.actions()
        assert action in layout_menu.actions()
        assert action.isCheckable() and not action.icon().isNull()
    assert one.isChecked() and not two.isChecked()
    a_slot, b_slot = a.slots[:2]
    assert a_slot.isVisible() and not b_slot.isVisible()
    assert not a_slot.header.isVisible()

    two.trigger()
    _settle(qtbot)
    assert two.isChecked() and not one.isChecked()
    assert a_slot.isVisible() and b_slot.isVisible()
    assert a_slot.header.isVisible() and b_slot.header.isVisible()
    # Side by side, sharing the width, B to the right of A.
    assert b_slot.x() > a_slot.x()
    assert abs(a_slot.width() - b_slot.width()) <= 2
    a.close()

    again = _app(qtbot)
    assert again.slot_layout == 2 and again.layout_actions[2].isChecked()
    assert again.slots[1].isVisible()
    with pytest.raises(ValueError):
        again.set_slot_layout(5)


def test_TC_TWO_01b_unknown_saved_layout_is_ignored(qtbot):
    """AC-056-1."""
    first = _app(qtbot)
    first.settings.setValue(LAYOUT_SETTING, "lots")
    first.settings.sync()
    a = _app(qtbot)
    assert a.slot_layout == 1


# ── TC-TWO-02 ────────────────────────────────────────────────────────────────

def test_TC_TWO_02_header_click_makes_a_slot_active(qtbot):
    """AC-056-2: the active slot's header carries the accent line."""
    a = _app(qtbot, layout=2)
    _settle(qtbot)
    a_slot, b_slot = a.slots[:2]
    assert a.active_slot is a_slot

    def accent_on_top(slot):
        image = slot.header.grab().toImage()
        return image.pixelColor(image.width() // 2, 0).name() == themes.color("accent").name()

    assert accent_on_top(a_slot) and not accent_on_top(b_slot)
    qtbot.mouseClick(b_slot.header, Qt.MouseButton.LeftButton)
    _settle(qtbot)
    assert a.active_slot is b_slot
    assert accent_on_top(b_slot) and not accent_on_top(a_slot)
    assert "active" in b_slot.header.accessibleName()
    assert "active" not in a_slot.header.accessibleName()

    # A click anywhere in a slot, not only on its header, makes it active.
    viewport = a_slot.tag_tree.viewport()
    qtbot.mousePress(viewport, Qt.MouseButton.LeftButton, pos=QPoint(10, 10))
    qtbot.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=QPoint(10, 10))
    assert a.active_slot is a_slot

    # Watching for those clicks costs every event a call, so only while
    # there are slots to choose between, and never after the window closes.
    seen = []
    a.eventFilter = lambda watched, event: seen.append(event.type()) or False
    a.set_slot_layout(1)
    QApplication.instance().sendEvent(a_slot, QEvent(QEvent.Type.User))
    assert QEvent.Type.User not in seen
    a.set_slot_layout(2)
    QApplication.instance().sendEvent(a_slot, QEvent(QEvent.Type.User))
    assert QEvent.Type.User in seen
    del a.eventFilter

    # The keyboard reaches the header too.
    b_slot.header.setFocus()
    qtbot.keyClick(b_slot.header, Qt.Key.Key_Space)
    assert a.active_slot is b_slot


# ── TC-TWO-03 ────────────────────────────────────────────────────────────────

def test_TC_TWO_03_strip_loads_into_the_active_slot(qtbot, tmp_path):
    """AC-056-3: each slot shows its own file; the window describes the active one."""
    paths = _folder(tmp_path)
    a = _app(qtbot, layout=2)
    a_slot, b_slot = a.slots[:2]
    _load(a, qtbot, paths[0])
    assert a_slot.document.path == paths[0] and b_slot.document.path is None
    assert b_slot.header.name == ""

    a.activate_slot(b_slot)
    # An empty slot keeps the strip to choose from, with nothing current.
    assert len(a._folder_files) == 3
    assert a.nav_label.text() == ""
    a.file_strip.file_requested.emit(paths[2])
    qtbot.waitUntil(lambda: not a._loading, timeout=5000)

    assert b_slot.document.path == paths[2]
    assert a_slot.document.path == paths[0]
    assert _patient_ids(a_slot) == ["P0"] and _patient_ids(b_slot) == ["P2"]
    assert a_slot.header.name == "s0.dcm" and a_slot.header.series == "Series 0"
    assert b_slot.header.name == "s2.dcm" and b_slot.header.series == "Series 2"
    assert a.nav_label.text() == "3 / 3"
    assert "s2.dcm" in a.windowTitle()

    a.activate_slot(a_slot)
    assert a.nav_label.text() == "1 / 3"
    assert "s0.dcm" in a.windowTitle()
    assert a.current_file == paths[0]
    assert paths[0] in a.status_label.text()


# ── TC-TWO-04 ────────────────────────────────────────────────────────────────

def test_TC_TWO_04_each_slot_keeps_its_own_tags_state(qtbot):
    """AC-056-4: folded in one slot, open in the other, and so after a restart."""
    a = _app(qtbot, layout=2)
    a_slot, b_slot = a.slots[:2]
    a.activate_slot(b_slot)
    a.tags_toggle_action.trigger()          # acts on the active slot
    assert b_slot.tags_dock.state == HIDDEN and a_slot.tags_dock.state == OPEN
    assert not a.tags_toggle_action.isChecked()
    a.activate_slot(a_slot)
    assert a.tags_toggle_action.isChecked()  # follows the active slot's tags
    b_slot.tags_dock.set_state(RAIL)        # a signal from the inactive slot
    assert a.tags_toggle_action.isChecked()
    assert a.settings.value(TAGS_STATE_SETTING) in (None, OPEN)
    assert a.settings.value(b_slot.setting(TAGS_STATE_SETTING)) == RAIL
    a.close()

    again = _app(qtbot)
    assert again.slots[0].tags_dock.state == OPEN
    assert again.slots[1].tags_dock.state == RAIL


# ── TC-TWO-05 ────────────────────────────────────────────────────────────────

def test_TC_TWO_05_an_edit_belongs_to_the_slot_it_was_made_in(qtbot, tmp_path, monkeypatch):
    """AC-056-5: wired slots: edits, the modified mark and tags requests per slot."""
    paths = _folder(tmp_path)
    a = _app(qtbot, layout=2)
    if not a.editing_enabled:
        assert a.set_editing_enabled(True)
    a_slot, b_slot = a.slots[:2]
    _load(a, qtbot, paths[0])
    a.activate_slot(b_slot)
    _load(a, qtbot, paths[1])
    a.activate_slot(a_slot)

    # The sector panel of the inactive slot reports an edit.
    b_slot.sector_panel.data_modified.emit(None)
    assert a.active_slot is b_slot
    assert b_slot.document.modified and not a_slot.document.modified
    assert b_slot.header.name == "• s1.dcm" and a_slot.header.name == "s0.dcm"
    assert a.windowTitle().startswith("• s1.dcm")

    # An edit asked for in the other slot's tree is that slot's.
    asked = []

    class Refuse:
        def __init__(self, element, parent=None):
            asked.append(element)

        def exec(self):
            return QDialog.DialogCode.Rejected

    monkeypatch.setattr(file_io, "TagEditDialog", Refuse)
    row = next(r for r in element_rows(a_slot.tag_tree) if r.text(2) == "PatientID")
    element = a_slot.document.dataset["PatientID"]
    a_slot.tag_tree.edit_requested.emit(element, row)
    assert a.active_slot is a_slot and asked == [element]
    assert not a_slot.document.modified

    # A document edit in slot A refreshes slot A's views, not B's.
    a_slot.document.dataset.PatientID = "CHANGED"
    a_slot.document.mark_edited(None, a_slot.document.dataset["PatientID"])
    assert _patient_ids(a_slot) == ["CHANGED"] and _patient_ids(b_slot) == ["P1"]
    assert a_slot.document.modified and b_slot.document.modified


# ── TC-TWO-06 ────────────────────────────────────────────────────────────────

def test_TC_TWO_06_the_filter_follows_the_active_slot(qtbot, tmp_path):
    """AC-056-6: in the active slot's panel, applied to both."""
    paths = _folder(tmp_path)
    a = _app(qtbot, layout=2)
    a_slot, b_slot = a.slots[:2]
    _load(a, qtbot, paths[0])
    a.activate_slot(b_slot)
    _load(a, qtbot, paths[1])
    a.activate_slot(a_slot)
    _settle(qtbot)
    assert a_slot.tags_panel.isAncestorOf(a.filter_box)
    assert a_slot.tags_panel.filter_bar.isVisible()
    assert not b_slot.tags_panel.filter_bar.isVisible()

    a.filter_box.setText("PatientID")
    a._apply_filter()
    assert a_slot.tag_tree.match_count == 1 and b_slot.tag_tree.match_count == 1
    a._next_match()
    assert a.match_label.text() == "1 / 1"

    qtbot.mouseClick(b_slot.header, Qt.MouseButton.LeftButton)
    _settle(qtbot)
    assert b_slot.tags_panel.isAncestorOf(a.filter_box)
    assert b_slot.tags_panel.filter_bar.isVisible()
    assert not a_slot.tags_panel.filter_bar.isVisible()
    assert a.match_label.text() == "1 match"     # B's matches, not yet stepped into

    a.filter_box.setText("no such thing anywhere")
    a._apply_filter()
    assert b_slot.tags_panel.no_match.isVisible()
    assert a_slot.tags_panel.no_match.isVisible()


# ── TC-TWO-07 ────────────────────────────────────────────────────────────────

def test_TC_TWO_07_closing_asks_about_edits_in_every_slot(qtbot, tmp_path, monkeypatch):
    """AC-056-7: a hidden slot's edits are shown and asked about too."""
    paths = _folder(tmp_path)
    a = _app(qtbot, layout=2)
    if not a.editing_enabled:
        assert a.set_editing_enabled(True)
    a_slot, b_slot = a.slots[:2]
    _load(a, qtbot, paths[0])
    a.activate_slot(b_slot)
    _load(a, qtbot, paths[1])
    b_slot.document.mark_edited()
    a.set_slot_layout(1)
    assert a.active_slot is a_slot and not b_slot.isVisible()

    questions = []

    def cancel(*args, **kwargs):
        questions.append(a.active_slot)
        return QMessageBox.StandardButton.Cancel

    monkeypatch.setattr(QMessageBox, "question", cancel)
    a.close()
    assert a.isVisible()
    assert questions == [b_slot]
    assert a.slot_layout == 2 and b_slot.isVisible() and a.active_slot is b_slot
    assert b_slot.document.modified
    # Cancelled, the slot asked about stays shown, and so the next session.
    assert int(a.settings.value(LAYOUT_SETTING)) == 2


def test_TC_TWO_07b_asking_does_not_change_the_saved_layout(qtbot, tmp_path, monkeypatch):
    """AC-056-7: answered, the layout goes back to the one the user chose."""
    paths = _folder(tmp_path)
    a = _app(qtbot, layout=2)
    if not a.editing_enabled:
        assert a.set_editing_enabled(True)
    a_slot, b_slot = a.slots[:2]
    _load(a, qtbot, paths[0])
    a.activate_slot(b_slot)
    _load(a, qtbot, paths[1])
    b_slot.document.mark_edited()
    a.set_slot_layout(1)

    asked = []

    def discard(*args, **kwargs):
        asked.append((a.active_slot, a.slot_layout))
        return QMessageBox.StandardButton.Discard

    monkeypatch.setattr(QMessageBox, "question", discard)
    a.close()
    assert asked == [(b_slot, 2)]
    assert int(a.settings.value(LAYOUT_SETTING)) == 1
    assert a.slot_layout == 1 and a.active_slot is a_slot


# ── TC-TWO-08 ────────────────────────────────────────────────────────────────

def test_TC_TWO_08_one_slot_again_keeps_the_second_file(qtbot, tmp_path):
    """AC-056-8: back to one slot, A is active and B keeps its file."""
    paths = _folder(tmp_path)
    a = _app(qtbot, layout=2)
    a_slot, b_slot = a.slots[:2]
    _load(a, qtbot, paths[0])
    a.activate_slot(b_slot)
    _load(a, qtbot, paths[2])

    a.set_slot_layout(1)
    _settle(qtbot)
    assert a.active_slot is a_slot and a.current_file == paths[0]
    assert not a_slot.header.isVisible()
    assert a_slot.tabs.mapTo(a_slot, a_slot.tabs.rect().topLeft()).y() == 0
    # Drawn as before: no border colour from the grid behind the slots
    # showing through the tab bar's row or the splitter's handle.
    _settle(qtbot)
    image = a.grab().toImage()       # the window's, so what is behind shows
    chrome = themes.color("chrome-bg").name()
    tab_bar = a_slot.tabs.tabBar()
    row = tab_bar.mapTo(a, tab_bar.rect().center())
    right = a_slot.tabs.mapTo(a, a_slot.tabs.rect().topRight())
    assert image.pixelColor(right.x() - 4, row.y()).name() == chrome
    handle = a_slot.splitter.handle(1)
    middle = handle.mapTo(a, handle.rect().center())
    # The handle is wider than the 1px line drawn down its middle.
    assert image.pixelColor(middle.x() - 2, middle.y()).name() == chrome
    assert image.pixelColor(middle.x() + 2, middle.y()).name() == chrome

    a.set_slot_layout(2)
    assert b_slot.document.path == paths[2] and _patient_ids(b_slot) == ["P2"]
