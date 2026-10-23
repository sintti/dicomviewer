"""SRS-053 — fold the tags panel sideways (Widget / Integration).

TC-FOLD-01 .. TC-FOLD-07. Isolated QSettings scope (``iso_settings``).
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from dicomviewer.app.window import DicomViewerApp
from dicomviewer.ui import tags_panel as panelmod
from dicomviewer.ui import theme as themes
from dicomviewer.ui.tags_panel import HIDDEN, OPEN, RAIL
from factory import ds_monochrome2

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")


def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1400, 800)
    a.show()
    qtbot.waitExposed(a)
    return a


def _open_folder(a, qtbot, tmp_path, count=3):
    folder = tmp_path / "study"
    folder.mkdir(exist_ok=True)
    for i in range(count):
        ds_monochrome2().save_as(str(folder / f"s{i}.dcm"), enforce_file_format=False)
    a.load_file(str(folder / "s1.dcm"))
    qtbot.waitUntil(lambda: not a._loading, timeout=5000)
    return folder


def _settle(qtbot):
    qtbot.wait(30)
    QApplication.processEvents()


# ── TC-FOLD-01 ───────────────────────────────────────────────────────────────

def test_TC_FOLD_01_open_rail_hidden(qtbot):
    """AC-053-1, AC-053-2."""
    a = _app(qtbot)
    dock, panel, rail = a.tags_dock, a.tags_panel, a.tags_rail
    assert dock.state == OPEN and panel.isVisible() and not rail.isVisible()

    qtbot.mouseClick(panel.fold_button, Qt.MouseButton.LeftButton)
    _settle(qtbot)
    assert dock.state == RAIL
    assert not panel.isVisible() and rail.isVisible()
    assert rail.width() == panelmod.TAGS_RAIL_WIDTH
    # At the right edge of the viewer, beside the image: against the tool
    # rail, which has the window's edge since step 14.
    right = rail.mapTo(a, rail.rect().topRight()).x()
    assert a.tool_rail.mapTo(a, a.tool_rail.rect().topLeft()).x() - right <= 2
    assert rail.accessibleName() == "Open tags"
    # The full height of the viewer, and nothing above it pushed about.
    assert rail.height() == a._splitter.height()
    assert a.title_bar.y() == 0 and a.title_bar.height() == 36
    assert a.file_strip.mapTo(a, a.file_strip.rect().topLeft()).y() == a.title_bar.height()

    qtbot.mouseClick(rail, Qt.MouseButton.LeftButton)
    _settle(qtbot)
    assert dock.state == OPEN and panel.isVisible() and not rail.isVisible()

    a.tags_toggle_action.trigger()
    _settle(qtbot)
    assert dock.state == HIDDEN and not panel.isVisible() and not rail.isVisible()
    a.tags_toggle_action.trigger()
    assert dock.state == OPEN


# ── TC-FOLD-02 ───────────────────────────────────────────────────────────────

def test_TC_FOLD_02_toggle_brings_back_the_state_it_hid(qtbot):
    """AC-053-3: in the title bar and the View menu, checked while shown."""
    a = _app(qtbot)
    action = a.tags_toggle_action
    assert action in a.title_bar.actions()
    view = next(m.menu() for m in a.menuBar().actions() if m.text() == "&View")
    assert action in view.actions()
    assert action.isCheckable() and action.isChecked()
    assert not action.icon().isNull()

    a.tags_dock.set_state(RAIL)
    action.trigger()
    assert a.tags_dock.state == HIDDEN and not action.isChecked()
    action.trigger()
    assert a.tags_dock.state == RAIL and action.isChecked()


# ── TC-FOLD-03 ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("states, expect, then", [
    ([RAIL], RAIL, HIDDEN),
    ([HIDDEN], HIDDEN, OPEN),
    ([RAIL, HIDDEN], HIDDEN, RAIL),
    ([], OPEN, HIDDEN),
])
def test_TC_FOLD_03_state_remembered(qtbot, states, expect, then):
    """AC-053-4: the state, and what the toggle brings back, outlive the window."""
    first = _app(qtbot)
    for state in states:
        first.tags_dock.set_state(state)
    first.close()

    a = _app(qtbot)
    assert a.tags_dock.state == expect
    assert a.tags_panel.isVisible() == (expect == OPEN)
    assert a.tags_rail.isVisible() == (expect == RAIL)
    assert a.tags_toggle_action.isChecked() == (expect != HIDDEN)
    a.tags_dock.toggle()
    assert a.tags_dock.state == then


def test_TC_FOLD_03b_unknown_saved_state_is_ignored(qtbot):
    """AC-053-4."""
    first = _app(qtbot)
    first.settings.setValue(panelmod.TAGS_STATE_SETTING, "sideways")
    first.settings.sync()
    a = _app(qtbot)
    assert a.tags_dock.state == OPEN


# ── TC-FOLD-04 ───────────────────────────────────────────────────────────────

def test_TC_FOLD_04_image_takes_the_room_and_gives_it_back(qtbot):
    """AC-053-5: folded, the image widens; opened, the panel has its width again."""
    a = _app(qtbot)
    a._splitter.setSizes([a._splitter.width() - 360, 360])
    _settle(qtbot)
    image_open = a._right_tabs.width()
    panel_width = a.tags_panel.width()

    a.tags_dock.set_state(RAIL)
    _settle(qtbot)
    assert a._right_tabs.width() >= image_open + panel_width - panelmod.TAGS_RAIL_WIDTH - 2
    a.tags_dock.set_state(HIDDEN)
    _settle(qtbot)
    assert a._right_tabs.width() >= image_open + panel_width - 2

    a.tags_dock.set_state(OPEN)
    _settle(qtbot)
    assert abs(a.tags_panel.width() - panel_width) <= 1
    assert abs(a._right_tabs.width() - image_open) <= 1


# ── TC-FOLD-05 ───────────────────────────────────────────────────────────────

def test_TC_FOLD_05_focus_goes_somewhere_useful(qtbot, tmp_path):
    """AC-053-6: folding keeps focus on the tags; hiding hands it to the strip."""
    a = _app(qtbot)
    _open_folder(a, qtbot, tmp_path)
    a.activateWindow()
    a.tag_tree.setFocus()
    _settle(qtbot)

    a.tags_dock.set_state(RAIL)
    _settle(qtbot)
    assert QApplication.focusWidget() is a.tags_rail

    # The rail passes Left and Right on, so they still switch files.
    QTest.keyClick(a.tags_rail, Qt.Key.Key_Right)
    qtbot.waitUntil(lambda: not a._loading, timeout=5000)
    assert a.current_file.endswith("s2.dcm")

    # Opening a file put focus on its preview; back to the rail, and open it.
    a.tags_rail.setFocus()
    QTest.keyClick(a.tags_rail, Qt.Key.Key_Space)
    _settle(qtbot)
    assert a.tags_dock.state == OPEN
    assert a.tag_tree.hasFocus()

    a.tags_dock.set_state(HIDDEN)
    _settle(qtbot)
    assert QApplication.focusWidget() is a.file_strip.previews[2]
    assert QApplication.focusWidget() is not a.filter_box


# ── TC-FOLD-06 ───────────────────────────────────────────────────────────────

def test_TC_FOLD_06_searching_opens_the_panel(qtbot, tmp_path):
    """AC-053-7: Find, and stepping to a match, open a folded or hidden panel."""
    a = _app(qtbot)
    _open_folder(a, qtbot, tmp_path)
    a.tags_dock.set_state(HIDDEN)
    a._focus_filter()
    assert a.tags_dock.state == OPEN

    a.tags_dock.set_state(RAIL)
    a.filter_box.setText("Modality")
    a._apply_filter()
    assert a.tags_dock.state == RAIL           # typing alone leaves it be
    a._next_match()
    assert a.tags_dock.state == OPEN

    a.tags_dock.set_state(RAIL)
    a.filter_box.setText("no such thing anywhere")
    a._apply_filter()
    a._next_match()
    assert a.tags_dock.state == RAIL           # nothing to show: nothing opens


# ── TC-FOLD-07 ───────────────────────────────────────────────────────────────

def test_TC_FOLD_07_rail_and_fold_button_follow_the_theme(qtbot):
    """AC-053-8: drawn from the theme's tokens, redrawn when it changes."""
    a = _app(qtbot)
    a.tags_dock.set_state(RAIL)
    _settle(qtbot)
    for theme_id in ("dark", "light"):
        a.set_theme(theme_id)
        _settle(qtbot)
        image = a.tags_rail.grab().toImage()
        background = image.pixelColor(image.width() // 2, image.height() - 4)
        assert background.name() == themes.color("chrome-bg").name()
    with pytest.raises(ValueError):
        a.tags_dock.set_state("sideways")


# ── TC-FOLD-08 ───────────────────────────────────────────────────────────────

def test_TC_FOLD_08_open_width_survives_a_restart_while_folded(qtbot):
    """AC-053-5: a panel folded at 420 wide opens 420 wide in the next session."""
    first = _app(qtbot)
    first._splitter.setSizes([first._splitter.width() - 420, 420])
    _settle(qtbot)
    assert first.tags_panel.width() == 420
    first.tags_dock.set_state(RAIL)
    _settle(qtbot)
    first.close()

    a = _app(qtbot)
    assert a.tags_dock.state == RAIL
    a.tags_dock.set_state(OPEN)
    _settle(qtbot)
    assert abs(a.tags_panel.width() - 420) <= 1
