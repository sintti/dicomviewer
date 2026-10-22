"""SRS-058 — four slots, and one large beside two small (Widget / Integration).

TC-GRID-01 .. TC-GRID-07. Isolated QSettings scope (``iso_settings``).
"""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from dicomviewer.app import slot as slotmod
from dicomviewer.app.window import DicomViewerApp, LAYOUT_SETTING, LAYOUTS
from dicomviewer.ui.tags_panel import RAIL, TAGS_STATE_SETTING
from factory import ds_monochrome2

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")


def _app(qtbot, width=1600, height=900):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(width, height)
    a.show()
    qtbot.waitExposed(a)
    return a


def _settle(qtbot):
    qtbot.wait(30)
    QApplication.processEvents()


def _folder(tmp_path, count=4):
    folder = tmp_path / "study"
    folder.mkdir(exist_ok=True)
    paths = []
    for i in range(count):
        path = folder / f"s{i}.dcm"
        ds_monochrome2().save_as(str(path), enforce_file_format=False)
        paths.append(str(path))
    return paths


def _fill(a, qtbot, paths):
    """Open paths[i] in slot i, for as many slots as the layout shows."""
    for slot, path in zip(a.slots[:a.slot_layout], paths):
        a.activate_slot(slot)
        a.load_file(path)
        qtbot.waitUntil(lambda: not a._loading, timeout=5000)


def _shown(a):
    return [s.letter for s in a.slots if s.isVisible()]


def _box(a, slot):
    top_left = slot.mapTo(a, slot.rect().topLeft())
    return top_left.x(), top_left.y(), slot.width(), slot.height()


# ── TC-GRID-01 ───────────────────────────────────────────────────────────────

def test_TC_GRID_01_switcher_offers_four_layouts(qtbot):
    """AC-058-1: one, two, four, and one large with two small, in that order."""
    a = _app(qtbot)
    assert LAYOUTS == (1, 2, 4, 3)
    buttons = [act for act in a.title_bar.actions() if act in a.layout_actions.values()]
    assert buttons == [a.layout_actions[c] for c in LAYOUTS]
    names = [act.text() for act in buttons]
    assert names == ["&One Slot", "&Two Slots", "&Four Slots", "One &Large, Two Small"]
    for action in buttons:
        assert not action.icon().isNull()

    a.layout_actions[4].trigger()
    _settle(qtbot)
    assert a.layout_actions[4].isChecked() and _shown(a) == ["A", "B", "C", "D"]
    (ax, ay, aw, ah), (bx, by, _, _), (cx, cy, _, _), (dx, dy, dw, dh) = (
        _box(a, s) for s in a.slots)
    assert ay == by < cy == dy and ax == cx < bx == dx
    assert abs(aw - dw) <= 2 and abs(ah - dh) <= 2
    assert all(s.header.isVisible() for s in a.slots)

    a.layout_actions[3].trigger()
    _settle(qtbot)
    assert _shown(a) == ["A", "B", "C"]
    (ax, ay, aw, ah), (bx, by, bw, bh), (cx, cy, cw, ch) = (
        _box(a, s) for s in a.slots[:3])
    assert ax < bx == cx and by < cy
    assert aw > bw * 1.3                                # the large one
    assert abs(ah - (bh + ch + 1)) <= 2                 # as tall as both small
    a.close()

    again = _app(qtbot)
    assert again.slot_layout == 3 and again.layout_actions[3].isChecked()


# ── TC-GRID-02 ───────────────────────────────────────────────────────────────

def test_TC_GRID_02_files_stay_in_their_slots(qtbot, tmp_path):
    """AC-058-2: changing the layout moves no file from its slot."""
    paths = _folder(tmp_path)
    a = _app(qtbot)
    a.set_slot_layout(4)
    _fill(a, qtbot, paths)
    for count in (2, 3, 1, 4, 3):
        a.set_slot_layout(count)
        assert [s.document.path for s in a.slots] == paths
        assert len(_shown(a)) == count
    letters = {p.path: p.letters for p in a.file_strip.previews if p.letters}
    assert letters == {paths[0]: ("A",), paths[1]: ("B",), paths[2]: ("C",)}


# ── TC-GRID-03 ───────────────────────────────────────────────────────────────

def test_TC_GRID_03_narrow_window_stacks_in_one_column(qtbot):
    """AC-058-3: too narrow for two columns, the slots stack in one."""
    a = _app(qtbot)
    a.set_slot_layout(2)
    _settle(qtbot)
    assert not a.slot_grid.stacked
    a.resize(a.minimumWidth(), 900)
    _settle(qtbot)
    assert a.slot_grid.width() < 2 * slotmod.SLOT_MIN_WIDTH
    assert a.slot_grid.stacked
    (ax, ay, aw, _), (bx, by, bw, _) = (_box(a, s) for s in a.slots[:2])
    assert ax == bx and ay < by and aw == bw
    assert a.width() == a.minimumWidth()                # nothing pushed it wider

    a.set_slot_layout(4)
    _settle(qtbot)
    ys = [_box(a, s)[1] for s in a.slots]
    assert ys == sorted(ys) and len(set(_box(a, s)[0] for s in a.slots)) == 1
    assert a.height() == 900                            # it scrolls instead
    # Each keeps a useful height; the column scrolls rather than squeeze them.
    assert all(s.height() >= slotmod.STACKED_MIN_HEIGHT for s in a.slots)
    bar = a.slot_grid.verticalScrollBar()
    assert bar.isVisible()

    # A slot made active below the fold is scrolled into view.
    a.activate_slot(a.slots[3])
    _settle(qtbot)
    viewport = a.slot_grid.viewport()
    d_top = a.slots[3].mapTo(viewport, a.slots[3].rect().topLeft()).y()
    assert bar.value() > 0
    assert 0 <= d_top and d_top + a.slots[3].height() <= viewport.height() + 1
    a.activate_slot(a.slots[0])
    _settle(qtbot)
    assert bar.value() == 0

    a.resize(1600, 900)
    _settle(qtbot)
    assert not a.slot_grid.stacked
    assert _box(a, a.slots[1])[0] > _box(a, a.slots[0])[0]
    assert not a.slot_grid.verticalScrollBar().isVisible()
    assert all(s.height() < slotmod.STACKED_MIN_HEIGHT for s in a.slots)

    # One slot is never stacked: there is nothing to stack.
    a.set_slot_layout(1)
    a.resize(a.minimumWidth(), 900)
    _settle(qtbot)
    assert not a.slot_grid.stacked


# ── TC-GRID-04 ───────────────────────────────────────────────────────────────

def test_TC_GRID_04_small_slots_keep_the_window_its_size(qtbot):
    """AC-058-4: four slots fit the window; the sector wheels scroll."""
    a = _app(qtbot, 1400, 800)
    a.set_slot_layout(4)
    _settle(qtbot)
    assert (a.width(), a.height()) == (1400, 800)
    assert not a.slot_grid.verticalScrollBar().isVisible()
    for slot in a.slots:
        assert slot.isVisible() and slot.height() < 400
    sectors = a.slots[0].tabs.widget(1)
    assert sectors.widget() is a.slots[0].sector_panel


# ── TC-GRID-05 ───────────────────────────────────────────────────────────────

def test_TC_GRID_05_third_and_fourth_slots_built_when_first_shown(qtbot):
    """AC-058-5: with their own tags state, kept between sessions."""
    first = _app(qtbot)
    assert [s.letter for s in first.slots] == ["A", "B"]
    # Every slot is the window's, shown or not, so it goes with the window.
    assert all(first.isAncestorOf(s) for s in first.slots)
    first.set_slot_layout(3)
    assert [s.letter for s in first.slots] == ["A", "B", "C"]
    c_slot = first.slots[2]
    assert not c_slot.tags_panel.filter_bar.isVisible()
    assert c_slot.tag_tree.topLevelItemCount() == 1          # the placeholder
    c_slot.tags_dock.set_state(RAIL)
    assert first.settings.value(c_slot.setting(TAGS_STATE_SETTING)) == RAIL
    first.set_slot_layout(4)
    assert [s.letter for s in first.slots] == ["A", "B", "C", "D"]
    first.set_slot_layout(1)
    assert all(first.isAncestorOf(s) for s in first.slots)
    first.set_slot_layout(4)
    first.close()

    a = _app(qtbot)
    assert int(a.settings.value(LAYOUT_SETTING)) == 4
    assert a.slots[2].tags_dock.state == RAIL
    assert a.slots[3].tags_dock.state == "open"


# ── TC-GRID-06 ───────────────────────────────────────────────────────────────

def test_TC_GRID_06_hidden_active_slot_hands_over_to_A(qtbot):
    """AC-058-6: a layout that hides the active slot makes slot A active."""
    a = _app(qtbot)
    a.set_slot_layout(4)
    a.activate_slot(a.slots[3])
    a.set_slot_layout(3)
    assert a.active_slot is a.slots[0]
    a.activate_slot(a.slots[2])
    a.set_slot_layout(4)
    assert a.active_slot is a.slots[2]          # still shown: still active


# ── TC-GRID-07 ───────────────────────────────────────────────────────────────

def test_TC_GRID_07_closing_shows_a_hidden_slot_in_the_smallest_layout(
        qtbot, tmp_path, monkeypatch):
    """AC-058-7: unsaved edits in slot C are asked about in the 1 + 2 layout."""
    paths = _folder(tmp_path)
    a = _app(qtbot)
    if not a.editing_enabled:
        assert a.set_editing_enabled(True)
    a.set_slot_layout(3)
    _fill(a, qtbot, paths)
    a.slots[2].document.mark_edited()
    a.set_slot_layout(1)

    asked = []

    def discard(*args, **kwargs):
        asked.append((a.active_slot.letter, a.slot_layout))
        return QMessageBox.StandardButton.Discard

    monkeypatch.setattr(QMessageBox, "question", discard)
    a.close()
    assert asked == [("C", 3)]
    assert int(a.settings.value(LAYOUT_SETTING)) == 1
