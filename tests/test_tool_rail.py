"""SRS-059 — the tool rail (Widget / Integration).

TC-TOOL-01 .. TC-TOOL-09. Isolated QSettings scope (``iso_settings``).
"""

from __future__ import annotations

import numpy as np
import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent, QWheelEvent
from PySide6.QtWidgets import QApplication

from dicomviewer.app.window import DicomViewerApp
from dicomviewer.ui import image_panel as panelmod
from dicomviewer.ui import theme as themes
from dicomviewer.ui import tool_rail as railmod
from factory import ds_monochrome2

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


def _open(a, qtbot, tmp_path, name="a.dcm", frames=1):
    path = tmp_path / name
    ds_monochrome2(frames=frames).save_as(str(path), enforce_file_format=False)
    a.load_file(str(path))
    qtbot.waitUntil(lambda: not a._loading, timeout=5000)
    _settle(qtbot)


def _send(widget, kind, pos, buttons=Qt.MouseButton.LeftButton):
    button = Qt.MouseButton.LeftButton if kind != QEvent.Type.MouseMove else Qt.MouseButton.NoButton
    event = QMouseEvent(kind, QPointF(pos), QPointF(widget.mapToGlobal(pos)),
                        button, buttons, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(widget, event)


def _drag(panel, dx, dy, steps=4):
    viewport = panel._scroll.viewport()
    start = viewport.rect().center()
    _send(viewport, QEvent.Type.MouseButtonPress, start)
    for i in range(1, steps + 1):
        _send(viewport, QEvent.Type.MouseMove,
              start + QPoint(round(dx * i / steps), round(dy * i / steps)))
    _send(viewport, QEvent.Type.MouseButtonRelease, start + QPoint(dx, dy),
          Qt.MouseButton.NoButton)


def _wheel(panel, notches, delta=120, across=0):
    viewport = panel._scroll.viewport()
    pos = QPointF(viewport.rect().center())
    event = QWheelEvent(pos, QPointF(viewport.mapToGlobal(pos.toPoint())), QPoint(),
                        QPoint(round(across), round(delta * notches)), Qt.MouseButton.NoButton,
                        Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(viewport, event)


def _shown(panel):
    return panel._image_label.pixmap().toImage()


# ── TC-TOOL-01 ───────────────────────────────────────────────────────────────

def test_TC_TOOL_01_rail_sits_beside_the_slots(qtbot):
    """AC-059-1: 44 px wide at the viewer's right edge; two groups of four."""
    a = _app(qtbot)
    rail = a.tool_rail
    assert rail.width() == railmod.TOOL_RAIL_WIDTH
    assert rail.mapTo(a, rail.rect().topRight()).x() == a.width() - 1
    # In the window's coordinates: the slots share a splitter with the
    # bottom panel (SRS-074), which is closed here.
    top = lambda w: w.mapTo(a, w.rect().topLeft()).y()
    assert top(rail) == top(a.slot_grid) and rail.height() == a.slot_grid.height()
    tools = [b.defaultAction().text() for b in rail.buttons][:4]
    commands = [b.defaultAction().text() for b in rail.buttons][4:]
    assert tools == ["Window/Level", "Zoom", "Pan", "Scroll"]
    assert commands == ["Rotate", "Flip", "Invert", "Reset"]
    # The separator between the groups.
    first_command = rail.buttons[4]
    assert rail.buttons[3].y() < rail.separator.y() < first_command.y()


def test_TC_TOOL_01b_every_button_names_itself(qtbot):
    """AC-059-4: a tooltip and a name for screen readers on each button."""
    a = _app(qtbot)
    for button in a.tool_rail.buttons:
        assert button.accessibleName() == button.defaultAction().text()
        assert button.toolTip().startswith(button.accessibleName() + ": ")
        assert not button.icon().isNull()


# ── TC-TOOL-02 ───────────────────────────────────────────────────────────────

def test_TC_TOOL_02_one_mouse_tool_at_a_time(qtbot):
    """AC-059-2: chosen, it is pressed, the others not, in every slot."""
    a = _app(qtbot)
    rail = a.tool_rail
    assert rail.tool == panelmod.WINDOW
    pressed = lambda: [t for t, act in rail.tool_actions.items() if act.isChecked()]
    assert pressed() == [panelmod.WINDOW]
    rail.buttons[1].click()
    assert pressed() == [panelmod.ZOOM]
    assert all(s.image_panel.tool == panelmod.ZOOM for s in a.slots)
    a.set_slot_layout(4)                    # slots built later get it too
    assert all(s.image_panel.tool == panelmod.ZOOM for s in a.slots)
    rail.set_tool(panelmod.PAN)
    assert pressed() == [panelmod.PAN]
    assert all(s.image_panel.tool == panelmod.PAN for s in a.slots)
    for action in rail.command_actions.values():
        assert not action.isCheckable()
    with pytest.raises(ValueError):
        a.image_panel.set_tool("lasso")

    # Pressed is drawn: the selection colour behind the button.
    button = rail.buttons[2]
    image = button.grab().toImage()
    assert image.pixelColor(4, 4).name() == themes.color("selection").name()
    assert rail.buttons[0].grab().toImage().pixelColor(4, 4).name() != \
        themes.color("selection").name()


# ── TC-TOOL-03 ───────────────────────────────────────────────────────────────

def test_TC_TOOL_03_window_level_drag(qtbot, tmp_path):
    """AC-059-3: right widens the window, down raises the level."""
    a = _app(qtbot)
    _open(a, qtbot, tmp_path)
    panel = a.image_panel
    wc, ww = panel.window_level()
    _drag(panel, 100, 0)
    assert panel.window_level()[1] > ww
    assert panel.window_level()[0] == pytest.approx(wc, abs=1)
    wc, ww = panel.window_level()
    _drag(panel, 0, 60)
    assert panel.window_level()[0] > wc
    assert panel._wc_slider.value() == round(panel.window_level()[0])


# ── TC-TOOL-04 ───────────────────────────────────────────────────────────────

def test_TC_TOOL_04_zoom_and_pan(qtbot, tmp_path):
    """AC-059-3: zoom by drag or wheel, within limits; pan a zoomed image."""
    a = _app(qtbot)
    _open(a, qtbot, tmp_path)
    panel = a.image_panel
    fitted = panel._image_label.size()
    a.tool_rail.set_tool(panelmod.ZOOM)
    _drag(panel, 0, -80)                    # up zooms in
    assert panel.zoom > 1.5
    assert panel._image_label.width() > fitted.width()
    _wheel(panel, 20)
    assert panel.zoom == panelmod.MAX_ZOOM
    _wheel(panel, -40)
    assert panel.zoom == panelmod.MIN_ZOOM
    assert panel._image_label.size() == fitted

    panel.set_zoom(4)
    a.tool_rail.set_tool(panelmod.PAN)
    before = _shown(panel)
    x, y = panel.centre
    drawn = panel._drawn_size.width()
    _drag(panel, 60, 0)                     # the image follows the hand
    assert panel.centre[0] == pytest.approx(x - 60 / drawn)
    assert panel.centre[1] == y
    assert _shown(panel) != before
    assert not panel._scroll.horizontalScrollBar().isVisible()
    _drag(panel, 100000, 100000)            # to the image's corner, no further
    assert panel.centre[0] == pytest.approx(
        panel._scroll.viewport().width() / 2 / drawn)


# ── TC-TOOL-04b ──────────────────────────────────────────────────────────────

def test_TC_TOOL_04b_zoomed_in_draws_only_what_is_in_view(qtbot, tmp_path):
    """AC-059-3: at the most zoom, the drawn picture is the viewport's size."""
    a = _app(qtbot)
    _open(a, qtbot, tmp_path)
    panel = a.image_panel
    viewport = panel._scroll.viewport().size()
    a.tool_rail.set_tool(panelmod.ZOOM)
    _drag(panel, 0, -400, steps=40)         # every move redraws
    assert panel.zoom == panelmod.MAX_ZOOM
    for _ in range(2):
        shown = panel._image_label.pixmap()
        assert shown.width() <= viewport.width()
        assert shown.height() <= viewport.height()
        assert panel._drawn_size.width() > 8 * viewport.width() // 2
        panel.rotate()


# ── TC-TOOL-05 ───────────────────────────────────────────────────────────────

def test_TC_TOOL_05_scroll_through_frames(qtbot, tmp_path):
    """AC-059-3: the scroll tool steps a frame per 12 px; the wheel steps too."""
    a = _app(qtbot)
    _open(a, qtbot, tmp_path, frames=8)
    panel = a.image_panel
    assert panel.frame_count() == 8 and panel.current_frame() == 0
    a.tool_rail.set_tool(panelmod.SCROLL)
    _drag(panel, 0, 3 * panelmod.SCROLL_STEP_PX + 5)
    assert panel.current_frame() == 3
    _drag(panel, 0, -100)
    assert panel.current_frame() == 0       # stops at the first
    a.tool_rail.set_tool(panelmod.WINDOW)
    _wheel(panel, -2)                       # towards the user: onwards
    assert panel.current_frame() == 2


# ── TC-TOOL-05b ──────────────────────────────────────────────────────────────

def test_TC_TOOL_05b_trackpad_steps_a_frame_a_whole_notch(qtbot, tmp_path):
    """AC-059-3: small wheel deltas add up; each 120 of them steps a frame."""
    a = _app(qtbot)
    _open(a, qtbot, tmp_path, frames=8)
    panel = a.image_panel
    for _ in range(10):
        _wheel(panel, -1, delta=8)          # 80 in all: not yet a notch
    assert panel.current_frame() == 0
    for _ in range(20):
        _wheel(panel, -1, delta=8)          # 240 in all: two notches
    assert panel.current_frame() == 2
    for _ in range(15):
        _wheel(panel, 1, delta=8)           # back one notch
    assert panel.current_frame() == 1
    a.tool_rail.set_tool(panelmod.ZOOM)
    for _ in range(15):
        _wheel(panel, 1, delta=8)           # zoom follows part notches
    assert panel.zoom == pytest.approx(1.25)


# ── TC-TOOL-05c ──────────────────────────────────────────────────────────────

def test_TC_TOOL_05c_sideways_scroll_and_drag_step_frames(qtbot, tmp_path):
    """AC-059-3: a sideways swipe steps frames with any tool; the scroll tool
    steps them on a drag across as well as up and down."""
    a = _app(qtbot)
    _open(a, qtbot, tmp_path, frames=8)
    panel = a.image_panel
    for _ in range(30):
        _wheel(panel, 0, across=-8)         # scrolled to the right: onwards
    assert panel.current_frame() == 2
    _wheel(panel, 0, across=120)            # to the left: back
    assert panel.current_frame() == 1
    a.tool_rail.set_tool(panelmod.ZOOM)
    _wheel(panel, 0, across=-240)           # sideways is frames, not zoom
    assert panel.current_frame() == 3 and panel.zoom == pytest.approx(1.0)
    a.tool_rail.set_tool(panelmod.SCROLL)
    _drag(panel, 2 * panelmod.SCROLL_STEP_PX + 5, 0)
    assert panel.current_frame() == 5
    _drag(panel, -100, 0)
    assert panel.current_frame() == 0       # stops at the first
    a.tool_rail.set_tool(panelmod.WINDOW)
    wl = panel.window_level()
    _drag(panel, 50, 0)                     # still widens the window
    assert panel.current_frame() == 0 and panel.window_level() != wl


# ── TC-TOOL-06 ───────────────────────────────────────────────────────────────

def test_TC_TOOL_06_commands_act_on_the_active_slot(qtbot, tmp_path):
    """AC-059-5: rotate, flip, invert and reset change only the active image."""
    a = _app(qtbot)
    a.set_slot_layout(2)
    a_slot, b_slot = a.slots[:2]
    _open(a, qtbot, tmp_path, "a.dcm")
    a.activate_slot(b_slot)
    _open(a, qtbot, tmp_path, "b.dcm")
    panel, other = b_slot.image_panel, a_slot.image_panel
    plain = _shown(panel)
    commands = a.tool_rail.command_actions

    commands["rotate"].trigger()
    assert panel.rotation == 90 and other.rotation == 0
    turned = _shown(panel)
    assert turned != plain
    commands["rotate"].trigger()
    commands["rotate"].trigger()
    commands["rotate"].trigger()
    assert panel.rotation == 0 and _shown(panel) == plain

    commands["flip"].trigger()
    assert panel.flipped and not other.flipped
    mirrored = _shown(panel)
    row = mirrored.height() // 2
    assert mirrored.pixelColor(2, row) == plain.pixelColor(plain.width() - 3, row)

    commands["invert"].trigger()
    assert panel.inverted and not other.inverted
    centre = _shown(panel).pixelColor(5, 5)
    flipped_plain = mirrored.pixelColor(5, 5)
    assert centre.red() == 255 - flipped_plain.red()

    panel.set_zoom(3)
    wl = panel.window_level()
    _drag(panel, 80, 40)
    assert panel.window_level() != wl
    commands["reset"].trigger()
    assert (panel.zoom, panel.rotation, panel.flipped, panel.inverted) == (1.0, 0, False, False)
    assert panel.window_level() == pytest.approx(wl, abs=0.5)
    assert _shown(panel) == plain


# ── TC-TOOL-07 ───────────────────────────────────────────────────────────────

def test_TC_TOOL_07_a_new_file_opens_as_it_is(qtbot, tmp_path):
    """AC-059-6: the view is reset for each file; exports ignore it."""
    a = _app(qtbot)
    _open(a, qtbot, tmp_path, "a.dcm")
    panel = a.image_panel
    exported = panel.frame_image(0)
    for command in ("rotate", "flip", "invert"):
        a.tool_rail.command_actions[command].trigger()
    panel.set_zoom(2)
    assert panel.frame_image(0) == exported       # the frame, not the view
    _open(a, qtbot, tmp_path, "b.dcm")
    assert (panel.zoom, panel.rotation, panel.flipped, panel.inverted) == (1.0, 0, False, False)


# ── TC-TOOL-08 ───────────────────────────────────────────────────────────────

def test_TC_TOOL_08_icons_follow_the_theme(qtbot):
    """AC-059-7: muted ink, strong for the pressed tool, in each theme."""
    a = _app(qtbot)
    seen = {}
    for theme_id in ("dark", "light"):
        a.set_theme(theme_id)
        _settle(qtbot)
        image = a.tool_rail.buttons[4].icon().pixmap(16, 16).toImage()
        inks = {image.pixelColor(x, y).name() for x in range(16) for y in range(16)
                if image.pixelColor(x, y).alpha() > 250}
        seen[theme_id] = inks
        assert themes.THEMES[theme_id]["fg-muted"].lower() in inks
    assert seen["dark"] != seen["light"]


# ── TC-TOOL-09 ───────────────────────────────────────────────────────────────

def test_TC_TOOL_09_click_activation_does_not_scroll(qtbot):
    """AC-059-8: a slot clicked in a stacked column stays where it was."""
    a = _app(qtbot)
    a.set_slot_layout(4)
    a.resize(a.minimumWidth(), 800)
    _settle(qtbot)
    assert a.slot_grid.stacked
    bar = a.slot_grid.verticalScrollBar()
    bar.setValue(200)                       # slot B partly in view
    b_slot = a.slots[1]
    viewport = b_slot.image_panel._scroll.viewport()
    pos = QPoint(10, 10)
    _send(viewport, QEvent.Type.MouseButtonPress, pos)
    _send(viewport, QEvent.Type.MouseButtonRelease, pos, Qt.MouseButton.NoButton)
    assert a.active_slot is b_slot and bar.value() == 200
    a.activate_slot(a.slots[3])             # by any other way: scrolled to
    assert bar.value() > 200
