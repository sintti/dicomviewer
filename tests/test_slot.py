"""SRS-055 — the slot model (Unit / Integration).

TC-SLOT-01 .. TC-SLOT-05. Isolated QSettings scope (``iso_settings``).
"""

from __future__ import annotations

import pytest

from dicomviewer.app.slot import SLOT_LETTERS, Slot
from dicomviewer.app.window import DicomViewerApp
from dicomviewer.ui.tag_tree import element_rows
from dicomviewer.ui.tags_panel import RAIL
from factory import ds_monochrome2

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")


def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1400, 800)
    a.show()
    qtbot.waitExposed(a)
    return a


def _open(a, qtbot, tmp_path, name="a.dcm", **tags):
    ds = ds_monochrome2()
    for key, value in tags.items():
        setattr(ds, key, value)
    path = tmp_path / name
    ds.save_as(str(path), enforce_file_format=False)
    a.load_file(str(path))
    qtbot.waitUntil(lambda: not a._loading, timeout=5000)
    return str(path)


# ── TC-SLOT-01 ───────────────────────────────────────────────────────────────

def test_TC_SLOT_01_one_slot_holds_the_file_and_its_views(qtbot):
    """AC-055-1: the document, image, sectors and tags belong to the slot."""
    a = _app(qtbot)
    # One slot shows in the one-slot layout (step 11 adds a second).
    assert [s for s in a.slots if s.isVisible()] == [a.slots[0]]
    slot = a.active_slot
    assert slot is a.slots[0] and isinstance(slot, Slot)
    assert slot.letter == SLOT_LETTERS[0] == "A"
    assert slot.accessibleName() == "Slot A"
    for widget in (slot.tabs, slot.image_panel, slot.sector_panel, slot.tag_tree,
                   slot.tags_panel, slot.tags_rail, slot.splitter):
        assert slot.isAncestorOf(widget)
    assert slot.document.parent() is slot
    assert slot.tags_dock.parent() is slot


# ── TC-SLOT-02 ───────────────────────────────────────────────────────────────

def test_TC_SLOT_02_window_names_are_views_of_the_active_slot(qtbot, tmp_path):
    """AC-055-2: what the window's code and tests have always used still works."""
    a = _app(qtbot)
    slot = a.active_slot
    assert a.document is slot.document
    assert a.image_panel is slot.image_panel
    assert a._sector_panel is slot.sector_panel
    assert a._right_tabs is slot.tabs
    assert a._splitter is slot.splitter
    assert a.tag_tree is slot.tag_tree
    assert a.tags_panel is slot.tags_panel
    assert a.tags_rail is slot.tags_rail
    assert a.tags_dock is slot.tags_dock

    path = _open(a, qtbot, tmp_path)
    assert slot.document.path == a.current_file == path
    assert slot.document.dataset is a._dataset
    assert slot.image_panel.frame_count() == 1
    assert element_rows(slot.tag_tree)


# ── TC-SLOT-03 ───────────────────────────────────────────────────────────────

def test_TC_SLOT_03_nothing_looks_different(qtbot):
    """AC-055-3: the same regions, in the same places, as before the change."""
    a = _app(qtbot)
    slot = a.active_slot
    # Directly under the header strip, from the activity rail to the window's edge.
    top_left = slot.mapTo(a, slot.rect().topLeft())
    assert top_left.x() == a.activity_rail.width()
    # (Measured in the window: since step 18 the viewer is a page of its own.)
    header = a.header_strip
    assert top_left.y() == header.mapTo(a, header.rect().bottomLeft()).y() + 1
    # Up to the tool rail (step 14), which has the window's edge.
    assert slot.mapTo(a, slot.rect().topRight()).x() == \
        a.tool_rail.mapTo(a, a.tool_rail.rect().topLeft()).x() - 1
    assert slot.mapTo(a, slot.rect().bottomLeft()).y() < a.status_bar.y()
    # Image on the left, tags on the right, the rail hidden.
    assert slot.splitter.widget(0) is slot.tabs
    assert slot.splitter.widget(1) is slot.tags_panel
    assert not slot.tags_rail.isVisible()
    # No slot header yet: that comes with a second slot.
    assert slot.tabs.y() == 0


# ── TC-SLOT-04 ───────────────────────────────────────────────────────────────

def test_TC_SLOT_04_a_second_slot_keeps_its_own_state(qtbot, tmp_path):
    """AC-055-4: two slots share nothing a file brings."""
    a = _app(qtbot)
    _open(a, qtbot, tmp_path, PatientID="IN-A")
    other = Slot("B", editable=False)
    qtbot.addWidget(other)
    ds = ds_monochrome2()
    ds.PatientID = "IN-B"
    other.document.open(ds, str(tmp_path / "b.dcm"), {})
    other.tag_tree.populate(ds)
    other.tags_dock.set_state(RAIL)

    assert a.document.dataset.PatientID == "IN-A"
    assert other.document.dataset.PatientID == "IN-B"
    assert other.document is not a.document
    assert a.tags_dock.state == "open"
    ids = [r.text(3) for r in element_rows(a.tag_tree) if r.text(2) == "PatientID"]
    assert ids == ["IN-A"]
    other.document.mark_edited()
    assert other.document.modified and not a.document.modified


# ── TC-SLOT-05 ───────────────────────────────────────────────────────────────

def test_TC_SLOT_05_editing_mode_reaches_every_slot(qtbot, monkeypatch):
    """AC-055-5: switching the mode changes the slot's tree and sector panel."""
    a = _app(qtbot)
    calls = []
    slot = a.active_slot
    monkeypatch.setattr(slot.tag_tree, "set_editable", lambda on: calls.append(("tree", on)))
    monkeypatch.setattr(slot.sector_panel, "set_editable",
                        lambda on: calls.append(("sectors", on)))
    target = not a.editing_enabled
    assert a.set_editing_enabled(target)
    assert calls == [("tree", target), ("sectors", target)]
    a.set_editing_enabled(not target)
