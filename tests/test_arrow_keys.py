"""SRS-050 — Left and Right switch files (Integration).

TC-ARROW-01 .. TC-ARROW-07. Isolated QSettings scope (``iso_settings``).
"""

from __future__ import annotations

import os

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from dicomviewer.app.window import DicomViewerApp
from factory import ds_monochrome2

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")


def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1300, 760)
    a.show()
    a.activateWindow()
    return a


def _folder(tmp_path, n=3):
    folder = tmp_path / "study"
    folder.mkdir()
    for i in range(1, n + 1):
        ds_monochrome2().save_as(str(folder / f"s{i}.dcm"), enforce_file_format=False)
    return folder


def _open(app, qtbot, path):
    app.load_file(str(path))
    qtbot.waitUntil(lambda: not app._loading, timeout=5000)


def _name(app):
    return os.path.basename(app.current_file or "")


def _press(key, widget=None, modifier=Qt.KeyboardModifier.NoModifier):
    QTest.keyClick(widget or QApplication.focusWidget(), key, modifier)


# ── TC-ARROW-01 ──────────────────────────────────────────────────────────────

def test_TC_ARROW_01_right_and_left_switch_files(qtbot, tmp_path):
    """AC-050-1, AC-050-2."""
    a = _app(qtbot)
    folder = _folder(tmp_path)
    _open(a, qtbot, folder / "s1.dcm")
    _press(Qt.Key.Key_Right)
    assert _name(a) == "s2.dcm"
    _press(Qt.Key.Key_Right)
    assert _name(a) == "s3.dcm"
    _press(Qt.Key.Key_Left)
    assert _name(a) == "s2.dcm"
    # The ring and the focus follow, so the next press works too.
    assert a.file_strip.current_index == 1
    assert QApplication.focusWidget() is a.file_strip.previews[1]


# ── TC-ARROW-02 ──────────────────────────────────────────────────────────────

def test_TC_ARROW_02_first_and_last_stop(qtbot, tmp_path):
    """AC-050-3: no wrap."""
    a = _app(qtbot)
    folder = _folder(tmp_path)
    _open(a, qtbot, folder / "s1.dcm")
    _press(Qt.Key.Key_Left)
    assert _name(a) == "s1.dcm"
    _open(a, qtbot, folder / "s3.dcm")
    _press(Qt.Key.Key_Right)
    assert _name(a) == "s3.dcm"


# ── TC-ARROW-03 ──────────────────────────────────────────────────────────────

def test_TC_ARROW_03_typing_keeps_the_arrows(qtbot, tmp_path):
    """AC-050-4: in the filter field the arrows move the cursor only."""
    a = _app(qtbot)
    folder = _folder(tmp_path)
    _open(a, qtbot, folder / "s2.dcm")
    a.filter_box.setFocus()
    a.filter_box.setText("abc")
    a.filter_box.setCursorPosition(1)
    _press(Qt.Key.Key_Right, a.filter_box)
    assert a.filter_box.cursorPosition() == 2
    _press(Qt.Key.Key_Left, a.filter_box)
    _press(Qt.Key.Key_Left, a.filter_box)
    assert a.filter_box.cursorPosition() == 0
    _press(Qt.Key.Key_Left, a.filter_box)      # at the start: still not a switch
    assert _name(a) == "s2.dcm"
    assert QApplication.focusWidget() is a.filter_box


# ── TC-ARROW-04 ──────────────────────────────────────────────────────────────

def test_TC_ARROW_04_tree_and_slider_keep_the_arrows(qtbot, tmp_path):
    """AC-050-5."""
    a = _app(qtbot)
    folder = _folder(tmp_path)
    _open(a, qtbot, folder / "s2.dcm")
    a.tag_tree.setFocus()
    a.tag_tree.setCurrentItem(a.tag_tree.topLevelItem(0))
    _press(Qt.Key.Key_Right, a.tag_tree)
    _press(Qt.Key.Key_Left, a.tag_tree)
    assert _name(a) == "s2.dcm"

    slider = a.image_panel._wc_slider
    slider.setFocus()
    before = slider.value()
    _press(Qt.Key.Key_Right, slider)
    assert slider.value() != before
    assert _name(a) == "s2.dcm"


# ── TC-ARROW-05 ──────────────────────────────────────────────────────────────

def test_TC_ARROW_05_open_puts_focus_on_the_preview(qtbot, tmp_path):
    """AC-050-6: after any open the arrows work at once; not while typing."""
    a = _app(qtbot)
    folder = _folder(tmp_path)
    _open(a, qtbot, folder / "s1.dcm")
    assert QApplication.focusWidget() is a.file_strip.previews[0]

    a.filter_box.setFocus()
    _open(a, qtbot, folder / "s3.dcm")
    assert QApplication.focusWidget() is a.filter_box


# ── TC-ARROW-06 ──────────────────────────────────────────────────────────────

def test_TC_ARROW_06_modified_arrows_are_not_this(qtbot, tmp_path):
    """AC-050-7: Alt+arrows stay SRS-008's; Ctrl/Shift+arrows are not a switch."""
    a = _app(qtbot)
    folder = _folder(tmp_path)
    _open(a, qtbot, folder / "s2.dcm")
    a.file_strip.focus_current()
    _press(Qt.Key.Key_Right, modifier=Qt.KeyboardModifier.ShiftModifier)
    assert _name(a) == "s2.dcm"
    a.next_action.trigger()                 # Alt+Right's action
    assert _name(a) == "s3.dcm"


# ── TC-ARROW-07 ──────────────────────────────────────────────────────────────

def test_TC_ARROW_07_unsaved_edits_guarded(qtbot, tmp_path, qmb):
    """AC-050-8: an arrow switch goes through the same guard."""
    from PySide6.QtWidgets import QMessageBox
    a = _app(qtbot)
    folder = _folder(tmp_path)
    _open(a, qtbot, folder / "s1.dcm")
    calls = qmb(QMessageBox.StandardButton.Cancel)
    a._modified = True
    a.file_strip.focus_current()
    _press(Qt.Key.Key_Right)
    assert _name(a) == "s1.dcm"
    assert calls
    a._modified = False
