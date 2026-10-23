"""TEST_CASES §3.13 — DicomViewerApp application shell (Integration / E2E).

Isolated QSettings scope (``iso_settings``). Geometry pixel round-trip is not
reliable under ``QT_QPA_PLATFORM=offscreen``; the splitter state round-trips
exactly and is asserted directly, geometry only that it was written / changed.

TC-SHELL-01 .. TC-SHELL-22.
"""

from __future__ import annotations
from dicomviewer.app.session import SPLITTER_KEY
from dicomviewer.ui.tag_tree import element_rows
from dicomviewer.ui.tags_panel import TAGS_PANEL_WIDTH

import re
import sys

import pydicom
import pytest
from PySide6.QtCore import QSize
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from dicomviewer.app.application import DicomApplication
from dicomviewer.app.window import DicomViewerApp
from factory import ds_min, ds_nested_sq, ds_topcon

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")

SK = QKeySequence.StandardKey


def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    return a


def _action(app, text):
    for a in app.findChildren(QAction):
        if a.text() == text:
            return a
    raise AssertionError(f"no action {text!r}")


def _save_ds(ds, path):
    ds.save_as(str(path), enforce_file_format=False)
    return str(path)


# ── TC-SHELL-01 ──────────────────────────────────────────────────────────────

def test_TC_SHELL_01_geometry_splitter_settings_round_trip(qtbot):
    app1 = _app(qtbot)
    app1.resize(1234, 760)
    app1._splitter.setSizes([300, 900])
    sizes = app1._splitter.sizes()
    app1.closeEvent(QCloseEvent())

    assert app1.settings.value("geometry") is not None
    assert app1.settings.value(SPLITTER_KEY) is not None

    app2 = _app(qtbot)
    assert app2._splitter.sizes() == sizes
    assert app2.size() != QSize(1400, 800)          # geometry was restored, not default


# ── TC-SHELL-02 ──────────────────────────────────────────────────────────────

def test_TC_SHELL_02_defaults_when_no_settings(qtbot):
    app = _app(qtbot)
    assert app.size() == QSize(1400, 800)
    app.show()
    qtbot.waitExposed(app)
    s = app._splitter.sizes()
    # The image takes the room; the tags panel starts at its design width.
    assert abs(s[1] - TAGS_PANEL_WIDTH) <= 12
    assert s[0] > 2 * s[1]


# ── TC-SHELL-03 ──────────────────────────────────────────────────────────────

def test_TC_SHELL_03_minimum_window_size(qtbot):
    app = _app(qtbot)
    assert app.minimumSize() == QSize(1100, 650)
    app.resize(200, 200)
    assert app.width() >= 1100 and app.height() >= 650


# ── TC-SHELL-04 ──────────────────────────────────────────────────────────────

def test_TC_SHELL_04_settings_scope_is_dicomviewer():
    src = open("dicomviewer/app/window.py", encoding="utf-8").read()
    assert re.search(r'QSettings\(\s*["\']DicomViewer["\']\s*,\s*["\']DicomViewer["\']\s*\)', src)


# ── TC-SHELL-05 ──────────────────

def test_TC_SHELL_05_quit_does_not_persist_geometry(qtbot):
    app = _app(qtbot)
    app.resize(1300, 720)
    assert app.settings.value("geometry") is None
    _action(app, "&Quit").trigger()
    assert app.settings.value("geometry") is not None    # target: Quit saved it


# ── TC-SHELL-06 ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text,key", [
    ("&Open…", SK.Open),
    ("&Save", SK.Save),
    ("Save &As…", SK.SaveAs),
    ("&Close Window", SK.Close),
    ("&Quit", SK.Quit),
])
def test_TC_SHELL_06_file_command_shortcuts_are_standard(qtbot, text, key):
    app = _app(qtbot)
    assert _action(app, text).shortcut() == QKeySequence(key)


# ── TC-SHELL-07 ──────────────────────────────────────────────────────────────

def test_TC_SHELL_07_view_shortcuts_are_portable(qtbot):
    app = _app(qtbot)
    assert _action(app, "Expand All").shortcut() == QKeySequence("Ctrl+Right")
    assert _action(app, "Collapse All").shortcut() == QKeySequence("Ctrl+Left")


# ── TC-SHELL-08 ──────────────────────────────────────────────────────────────

def test_TC_SHELL_08_folder_nav_shortcuts(qtbot):
    app = _app(qtbot)
    assert app.prev_action.shortcut() == QKeySequence("Alt+Left")
    assert app.next_action.shortcut() == QKeySequence("Alt+Right")


# ── TC-SHELL-09 ──────────────────────────────────────────────────────────────

@pytest.mark.skipif(sys.platform == "darwin", reason="Quit has a standard sequence on macOS")
def test_TC_SHELL_09_quit_has_no_accelerator_on_windows(qtbot):
    assert QKeySequence(SK.Quit).isEmpty()
    app = _app(qtbot)
    assert _action(app, "&Quit").shortcut().isEmpty()


# ── TC-SHELL-10 ──────────────────────────────────────────────────────────────

def test_TC_SHELL_10_shortcut_on_disabled_command_no_effect(qtbot, monkeypatch):
    calls = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (calls.append(1), ("", ""))[1]))
    app = _app(qtbot)
    assert app.save_action.isEnabled() is False
    monkeypatch.setattr(app, "_write_dataset", lambda p: calls.append(p))
    app.save_action.trigger()
    assert calls == []


# ── TC-SHELL-11 ────────────────────────────────────────

def test_TC_SHELL_11_toolbar_tooltips_use_native_key_text(qtbot):
    app = _app(qtbot)
    tips = [app.prev_action.toolTip(), app.next_action.toolTip()]
    tb_open = next(a for a in app.findChildren(QAction) if a.text() == "Open…")
    tips.append(tb_open.toolTip())
    # Each hint is the platform's own rendering of the shortcut: "⌘O" is
    # correct on macOS and exactly what Q3 removed everywhere else.
    native = QKeySequence.SequenceFormat.NativeText
    expected = [QKeySequence("Alt+Left").toString(native),
                QKeySequence("Alt+Right").toString(native),
                QKeySequence(QKeySequence.StandardKey.Open).toString(native)]
    for tip, keys in zip(tips, expected):
        assert keys and f"({keys})" in tip, (tip, keys)
    if sys.platform != "darwin":
        joined = " ".join(tips)
        assert "⌘" not in joined and "⌥" not in joined


# ── TC-SHELL-12 ──────────────────────────────────────────────────────────────

def test_TC_SHELL_12_tab_auto_selection_follows_content_every_load(qtbot, tmp_path):
    app = _app(qtbot)
    both = _save_ds(ds_topcon("both"), tmp_path / "both.dcm")
    rnfl = _save_ds(ds_topcon("rnfl"), tmp_path / "rnfl.dcm")
    plain = _save_ds(ds_min(), tmp_path / "plain.dcm")

    app.load_file(both)
    assert app._right_tabs.currentIndex() == 1
    app.load_file(plain)
    assert app._right_tabs.currentIndex() == 0
    app.load_file(rnfl)
    assert app._right_tabs.currentIndex() == 1

    app._right_tabs.setCurrentIndex(0)              # manual override
    app.load_file(rnfl)                             # re-load the SAME path
    assert app._right_tabs.currentIndex() == 1      # pure function of content


# ── TC-SHELL-13 ──────────────────────────────────────────────────────────────

def test_TC_SHELL_13_right_panel_two_tabs_always_present(qtbot, tmp_path):
    """AC-033-1; AC-033-6 as SRS-082 amends it: Sector Analysis is shown only
    for a file with Topcon sector data."""
    app = _app(qtbot)
    assert app._right_tabs.count() == 2
    assert app._right_tabs.tabText(0) == "Image"
    assert app._right_tabs.tabText(1) == "Sector Analysis"
    assert not app._right_tabs.isTabVisible(1)          # no file yet

    app.load_file(_save_ds(ds_topcon("rnfl"), tmp_path / "s.dcm"))
    assert app._right_tabs.isTabVisible(1)
    app._right_tabs.setCurrentIndex(0)
    app._right_tabs.setCurrentIndex(1)
    assert app._right_tabs.currentIndex() == 1          # selectable while shown
    app.load_file(_save_ds(ds_min(), tmp_path / "p.dcm"))
    assert app._right_tabs.count() == 2
    assert not app._right_tabs.isTabVisible(1)
    assert app._right_tabs.currentIndex() == 0


# ── TC-SHELL-14 ──────────────────────────────────────────────────────────────

def test_TC_SHELL_14_expand_collapse_menu_wiring(qtbot, tmp_path):
    app = _app(qtbot)
    view_menu = next(m for m in app.menuBar().findChildren(type(app.menuBar().addMenu("")))
                     if m.title() == "&View")
    titles = [a.text() for a in view_menu.actions()]
    assert "Expand All" in titles and "Collapse All" in titles

    app.load_file(_save_ds(ds_nested_sq(depth=3), tmp_path / "n.dcm"))
    sq = next(row for row in element_rows(app.tag_tree) if row.text(1) == "SQ")
    app.tag_tree.collapseAll()
    app.tag_tree.setCurrentItem(sq.child(0))        # mid-tree selection
    _action(app, "Expand All").trigger()
    assert sq.isExpanded() and sq.child(0).isExpanded()
    _action(app, "Collapse All").trigger()
    assert not sq.isExpanded()


# ── TC-SHELL-15 ──────────────────────────────────────────────────────────────

def test_TC_SHELL_15_application_activate_shows_raises_focuses(qtbot):
    win = _app(qtbot)
    seen = []
    win.show_ = win.show
    win.show = lambda: seen.append("show")
    win.raise_ = lambda: seen.append("raise")
    win.activateWindow = lambda: seen.append("activate")
    win.isVisible = lambda: False

    from PySide6.QtCore import QEvent

    class _Evt:
        def type(self):
            return QEvent.Type.ApplicationActivate

    class _Self:
        _window = win

    try:
        DicomApplication.event(_Self(), _Evt())
    except TypeError:
        pass                                       # super().event on a fake self — Qt plumbing
    assert seen == ["show", "raise", "activate"]


# ── TC-SHELL-16 ──────────────────────────────────────────────────────────────

@pytest.mark.skipif(sys.platform == "darwin", reason="darwin sets quitOnLastWindowClosed False")
def test_TC_SHELL_16_non_macos_closing_last_window_quits():
    assert QApplication.instance().quitOnLastWindowClosed() is True


# ── TC-SHELL-17 ──────────────────────────────────────────────────────────────

def test_TC_SHELL_17_file_quit_ends_event_loop_not_window(qtbot, monkeypatch):
    quit_calls = []
    monkeypatch.setattr(QApplication, "quit", lambda *a: quit_calls.append(1))
    app = _app(qtbot)
    close_calls = []
    monkeypatch.setattr(app, "close", lambda: close_calls.append(1))

    _action(app, "&Quit").trigger()
    assert quit_calls == [1]
    assert close_calls == []


# ── TC-SHELL-18 ──────────────────────────────────────────────────────────────

def test_TC_SHELL_18_close_window_action_shortcut_and_closes(qtbot, monkeypatch):
    calls = []
    monkeypatch.setattr(DicomViewerApp, "close", lambda self: calls.append(1))
    app = _app(qtbot)
    assert _action(app, "&Close Window").shortcut() == QKeySequence(SK.Close)
    _action(app, "&Close Window").trigger()
    assert calls == [1]


# ── TC-SHELL-19 ──────────────────────────────────────────────────────────────

def test_TC_SHELL_19_status_bar_empty_before_load(qtbot):
    app = _app(qtbot)
    assert app.status_label.text() == ""


# ── TC-SHELL-20 ──────────────────────────────────────────────────────────────

def test_TC_SHELL_20_tag_tree_placeholder_before_load(qtbot):
    app = _app(qtbot)
    root = app.tag_tree.invisibleRootItem()
    assert root.childCount() == 1
    assert root.child(0).text(0) == "Open a DICOM file to view its tags"


# ── TC-SHELL-21 ──────────────────────────────────────────────────────────────

def test_TC_SHELL_21_quit_after_discard_asks_once(qtbot, monkeypatch, qmb, tmp_path):
    """File → Quit → Discard asks once, and the quit it confirmed goes ahead.

    Qt 6 closes the window as part of quit(), so the close guard runs a second
    time. Before audit P1 item 6 Discard left the edits marked unsaved, the
    second guard asked again, and Cancel there stopped a confirmed quit.
    """
    app = _app(qtbot)
    app.load_file(_save_ds(ds_min(), tmp_path / "study.dcm"))
    app._mark_modified()
    calls = qmb(QMessageBox.StandardButton.Discard)
    closes = []

    def qt6_quit(*_):
        event = QCloseEvent()
        app.closeEvent(event)
        closes.append(event.isAccepted())

    monkeypatch.setattr(QApplication, "quit", qt6_quit)
    _action(app, "&Quit").trigger()

    assert len([c for c in calls if c[0] == "question"]) == 1
    assert closes == [True]


# ── TC-SHELL-22 ──────────────────────────────────────────────────────────────

def test_TC_SHELL_22_closing_with_discard_leaves_nothing_to_save(qtbot, qmb, tmp_path):
    """Close Window → Discard drops the edits, not only the window.

    On macOS the closed window is hidden and opened again from the Dock; before
    audit P1 item 6 the discarded edits were still there and Save wrote them.
    """
    path = _save_ds(ds_min(), tmp_path / "study.dcm")
    app = _app(qtbot)
    app.load_file(path)
    app._dataset.PatientName = "Edited^Name"
    app._mark_modified()
    qmb(QMessageBox.StandardButton.Discard)

    event = QCloseEvent()
    app.closeEvent(event)

    assert event.isAccepted()
    assert app._modified is False
    assert app._dataset is None and app.current_file is None
    assert not app.save_action.isEnabled()
    app.save_file()                                   # Cmd+S once reopened
    assert str(pydicom.dcmread(path, force=True).PatientName) == "Synthetic^Test"
