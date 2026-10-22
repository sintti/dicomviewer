"""SRS-054 — filter the tags from the panel (Widget / Integration).

TC-FILT-01 .. TC-FILT-06. Isolated QSettings scope (``iso_settings``).
"""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication, QLineEdit, QToolButton

from dicomviewer.app.window import DicomViewerApp
from dicomviewer.ui.tag_tree import element_rows
from dicomviewer.ui.tags_panel import HIDDEN, RAIL
from factory import ds_monochrome2

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")


def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1400, 800)
    a.show()
    qtbot.waitExposed(a)
    return a


def _folder(tmp_path, names=("a.dcm", "b.dcm", "c.dcm")):
    folder = tmp_path / "study"
    folder.mkdir(exist_ok=True)
    for i, name in enumerate(names):
        ds = ds_monochrome2()
        ds.PatientID = f"PID-{i}"
        ds.Manufacturer = f"Maker {i}"
        ds.save_as(str(folder / name), enforce_file_format=False)
    return folder


def _open(a, qtbot, path):
    a.load_file(str(path))
    qtbot.waitUntil(lambda: not a._loading, timeout=5000)


def _shown(a):
    return [r.text(2) for r in element_rows(a.tag_tree) if not r.isHidden()]


def _groups_shown(a):
    tree = a.tag_tree
    return [tree.topLevelItem(i).text(0) for i in range(tree.topLevelItemCount())
            if not tree.topLevelItem(i).isHidden()]


# ── TC-FILT-01 ───────────────────────────────────────────────────────────────

def test_TC_FILT_01_filter_sits_in_the_panel(qtbot):
    """AC-054-1."""
    a = _app(qtbot)
    panel = a.tags_panel
    bar = panel.filter_bar
    assert a.filter_box.parentWidget() is bar
    assert bar.y() == panel.head.y() + panel.head.height()
    assert bar.y() + bar.height() <= a.tag_tree.y()
    buttons = [b.defaultAction() for b in bar.findChildren(QToolButton)
               if b.parentWidget() is bar]      # not the field's own clear button
    assert buttons == [a.prev_match_action, a.next_match_action]
    assert a.match_label.parentWidget() is bar
    # Gone from the title bar.
    assert not a.title_bar.findChildren(QLineEdit)
    assert a.prev_match_action not in a.title_bar.actions()
    assert a.filter_box.placeholderText() == "Filter tags"


# ── TC-FILT-02 ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text, expect", [
    ("patient's name", ["PatientName"]),          # the name the panel shows
    ("PatientName", ["PatientName"]),             # the keyword
    ("0010,0020", ["PatientID"]),                 # the number
    ("maker 0", ["Manufacturer"]),                # the value
])
def test_TC_FILT_02_matches_name_number_or_value(qtbot, tmp_path, text, expect):
    """AC-054-2."""
    a = _app(qtbot)
    _open(a, qtbot, _folder(tmp_path) / "a.dcm")
    a.filter_box.setText(text)
    a._apply_filter()
    assert _shown(a) == expect


# ── TC-FILT-03 ───────────────────────────────────────────────────────────────

def test_TC_FILT_03_filter_kept_as_the_file_changes(qtbot, tmp_path):
    """AC-054-3: follow one tag across the folder."""
    a = _app(qtbot)
    folder = _folder(tmp_path)
    _open(a, qtbot, folder / "a.dcm")
    a.filter_box.setText("PatientID")
    a._apply_filter()
    values = [next(r for r in element_rows(a.tag_tree) if not r.isHidden()).text(3)]
    for _ in range(2):
        a._navigate(+1)
        qtbot.waitUntil(lambda: not a._loading, timeout=5000)
        assert a.filter_box.text() == "PatientID"
        assert _shown(a) == ["PatientID"]
        values.append(next(r for r in element_rows(a.tag_tree) if not r.isHidden()).text(3))
    assert values == ["PID-0", "PID-1", "PID-2"]
    assert a.match_label.text() == "1 match"


# ── TC-FILT-04 ───────────────────────────────────────────────────────────────

def test_TC_FILT_04_empty_groups_hidden_and_nothing_said_once(qtbot, tmp_path):
    """AC-054-4, AC-054-5."""
    a = _app(qtbot)
    _open(a, qtbot, _folder(tmp_path) / "a.dcm")
    all_groups = _groups_shown(a)
    assert len(all_groups) > 2

    a.filter_box.setText("maker")
    a._apply_filter()
    assert _groups_shown(a) == ["Equipment"]
    # The heading counts the rows the filter leaves it.
    heading = next(a.tag_tree.topLevelItem(i) for i in range(a.tag_tree.topLevelItemCount())
                   if a.tag_tree.topLevelItem(i).text(0) == "Equipment")
    drawn = []
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtWidgets import QStyleOptionViewItem
    image = QImage(300, 30, QImage.Format.Format_RGB32)
    painter = QPainter(image)
    real = QPainter.drawText
    QPainter.drawText = lambda self, *args: (drawn.append(args[-1]), real(self, *args))[1]
    try:
        option = QStyleOptionViewItem()
        option.rect = image.rect()
        a.tag_tree.itemDelegate().paint(painter, option, a.tag_tree.indexFromItem(heading))
    finally:
        QPainter.drawText = real
        painter.end()
    assert drawn[0] == "1"
    assert a.tags_panel.no_match.isHidden()

    a.filter_box.setText("nothing has this")
    a._apply_filter()
    assert _groups_shown(a) == []
    assert not a.tags_panel.no_match.isHidden()
    assert a.tags_panel.no_match.text() == "No tags match"
    assert a.match_label.text() == ""

    a.filter_box.clear()
    assert _groups_shown(a) == all_groups
    assert a.tags_panel.no_match.isHidden()
    assert all(not r.isHidden() for r in element_rows(a.tag_tree))


# ── TC-FILT-05 ───────────────────────────────────────────────────────────────

def test_TC_FILT_05_pending_filter_goes_to_the_new_file(qtbot, tmp_path, monkeypatch):
    """AC-054-3: a filter still waiting for a pause is applied to the new tree."""
    import dicomviewer.app.window as winmod
    monkeypatch.setattr(winmod, "FILTER_DEBOUNCE_ROWS", 0)    # every tree waits
    a = _app(qtbot)
    folder = _folder(tmp_path)
    _open(a, qtbot, folder / "a.dcm")
    a.filter_box.setText("PatientID")
    assert a._filter_timer.isActive()
    _open(a, qtbot, folder / "b.dcm")
    assert not a._filter_timer.isActive()
    assert _shown(a) == ["PatientID"]


# ── TC-FILT-06 ───────────────────────────────────────────────────────────────

def test_TC_FILT_06_stepping_keys_work_while_folded(qtbot, tmp_path):
    """AC-054-6: F3 steps (and opens the panel) even with the filter out of sight."""
    a = _app(qtbot)
    _open(a, qtbot, _folder(tmp_path) / "a.dcm")
    a.filter_box.setText("Patient")
    a._apply_filter()
    for state in (RAIL, HIDDEN):
        a.tags_dock.set_state(state)
        assert a.prev_match_action in a.actions() and a.next_match_action in a.actions()
        a.next_match_action.trigger()
        assert a.tags_dock.state == "open"
        assert a.tag_tree.currentItem() is not None
    QApplication.processEvents()
    assert a.filter_box.text() == "Patient"
