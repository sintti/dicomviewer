"""SRS-060 — the tool rail docks left or right, or hides (Widget / Integration).

TC-DOCK-01 .. TC-DOCK-05. Isolated QSettings scope (``iso_settings``).
"""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

from dicomviewer.app.window import (
    LEFT, RIGHT, TOOLS_SHOWN_SETTING, TOOLS_SIDE_SETTING, DicomViewerApp,
)
from dicomviewer.ui import image_panel as panelmod
from dicomviewer.ui import theme as themes
from dicomviewer.ui import tool_rail as railmod

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")


def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1400, 800)
    a.show()
    qtbot.waitExposed(a)
    return a


def _settle(qtbot):
    qtbot.wait(20)
    QApplication.processEvents()


def _left(widget, a):
    return widget.mapTo(a, widget.rect().topLeft()).x()


# ── TC-DOCK-01 ───────────────────────────────────────────────────────────────

def test_TC_DOCK_01_setting_switches_the_rail_between_sides(qtbot):
    """AC-060-1: View -> Tool Rail Side moves the rail; the slots take the rest."""
    a = _app(qtbot)
    assert a.tools_side == RIGHT and a.tools_side_actions[RIGHT].isChecked()
    right_edge = a.slot_grid.mapTo(a, a.slot_grid.rect().topRight()).x()
    assert right_edge == _left(a.tool_rail, a) - 1

    a.tools_side_actions[LEFT].trigger()
    _settle(qtbot)
    assert a.tools_side == LEFT and a.tools_side_actions[LEFT].isChecked()
    assert _left(a.slot_grid, a) == _left(a.tool_rail, a) + railmod.TOOL_RAIL_WIDTH
    assert _left(a.tool_rail, a) == _left(a.activity_rail, a) + a.activity_rail.width()
    assert a.slot_grid.mapTo(a, a.slot_grid.rect().topRight()).x() == a.width() - 1
    assert a.tool_rail.height() == a.slot_grid.height()

    a.tools_side_actions[RIGHT].trigger()
    _settle(qtbot)
    assert a.slot_grid.mapTo(a, a.slot_grid.rect().topRight()).x() == right_edge
    with pytest.raises(ValueError):
        a.set_tools_side("top")


# ── TC-DOCK-02 ───────────────────────────────────────────────────────────────

def test_TC_DOCK_02_lines_mirror_with_the_side(qtbot):
    """AC-060-2: the edge line faces the slots, the accent line the outside."""
    a = _app(qtbot)
    a.tool_rail.set_tool(panelmod.WINDOW)
    for side in (RIGHT, LEFT):
        a.set_tools_side(side)
        _settle(qtbot)
        rail = a.tool_rail.grab().toImage()
        pressed = a.tool_rail.buttons[0]
        button = pressed.grab().toImage()
        mid = rail.height() // 2
        inner, outer = (0, rail.width() - 1) if side == RIGHT else (rail.width() - 1, 0)
        assert rail.pixelColor(inner, mid).name() == themes.color("border").name()
        assert rail.pixelColor(outer, mid).name() == themes.color("chrome-bg").name()
        b_outer = button.width() - 1 if side == RIGHT else 0
        b_inner = 0 if side == RIGHT else button.width() - 1
        row = button.height() // 2
        assert button.pixelColor(b_outer, row).name() == themes.color("accent").name()
        assert button.pixelColor(b_inner, row).name() != themes.color("accent").name()


# ── TC-DOCK-03 ───────────────────────────────────────────────────────────────

def test_TC_DOCK_03_side_and_shown_are_remembered(qtbot):
    """AC-060-3: a new window docks and shows the rail as the last one left it."""
    first = _app(qtbot)
    first.set_tools_side(LEFT)
    first.tools_toggle_action.trigger()             # hide
    assert first.settings.value(TOOLS_SIDE_SETTING) == LEFT
    first.close()

    again = _app(qtbot)
    assert again.tools_side == LEFT and again.tools_side_actions[LEFT].isChecked()
    assert not again.tools_shown and not again.tool_rail.isVisible()
    assert not again.tools_toggle_action.isChecked()
    again.close()

    again.settings.setValue(TOOLS_SIDE_SETTING, "middle")   # not a side
    again.settings.setValue(TOOLS_SHOWN_SETTING, True)
    third = _app(qtbot)
    assert third.tools_side == RIGHT and third.tools_shown


# ── TC-DOCK-04 ───────────────────────────────────────────────────────────────

def test_TC_DOCK_04_title_bar_toggle_hides_the_rail(qtbot):
    """AC-060-4: the toggle hides the rail, the slots widen, the tool stays."""
    a = _app(qtbot)
    toggle = a.tools_toggle_action
    assert toggle in a.title_bar.actions() and toggle.isChecked()
    assert toggle.toolTip() and not toggle.icon().isNull()
    a.tool_rail.set_tool(panelmod.ZOOM)
    width = a.slot_grid.width()
    toggle.trigger()
    _settle(qtbot)
    assert not a.tool_rail.isVisible() and not toggle.isChecked()
    assert a.slot_grid.width() == width + railmod.TOOL_RAIL_WIDTH
    assert all(s.image_panel.tool == panelmod.ZOOM for s in a.slots)
    toggle.trigger()
    _settle(qtbot)
    assert a.tool_rail.isVisible() and a.slot_grid.width() == width


# ── TC-DOCK-05 ───────────────────────────────────────────────────────────────

def test_TC_DOCK_05_toggle_icon_shows_the_side(qtbot):
    """AC-060-5: the toggle's icon draws the rail where it docks, in the theme."""
    a = _app(qtbot)

    def ink_columns():
        image = a.tools_toggle_action.icon().pixmap(16, 16).toImage()
        return {x for x in range(16) for y in range(5, 11)
                if image.pixelColor(x, y).alpha() > 200}

    right = ink_columns()
    a.set_tools_side(LEFT)
    left = ink_columns()
    assert max(c for c in right if 3 < c < 13) > 8
    assert min(c for c in left if 3 < c < 13) < 7
    a.set_theme("light")
    image = a.tools_toggle_action.icon().pixmap(16, 16).toImage()
    inks = {image.pixelColor(x, y).name() for x in range(16) for y in range(16)
            if image.pixelColor(x, y).alpha() > 250}
    assert themes.THEMES["light"]["fg"].lower() in inks
