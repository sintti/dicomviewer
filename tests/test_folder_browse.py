"""TEST_CASES §3.10 — DicomViewerApp folder browsing (Integration).

Headless QApplication; full main window; isolated QSettings. The sibling list is
``app._folder_files`` (resolved absolute paths); position is ``app._folder_index``;
the toolbar indicator is ``app.nav_label``.

TC-FOLDER-01 .. TC-FOLDER-16.
"""

from __future__ import annotations

import os

import pytest
from PyQt6.QtGui import QAction, QCloseEvent, QKeySequence
from PyQt6.QtWidgets import QMessageBox
from PyQt6.QtCore import QEvent

import main
from main import DicomApplication, DicomViewerApp
from factory import ds_min

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")

SB = QMessageBox.StandardButton


# ── helpers ──────────────────────────────────────────────────────────────────

def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    return a


def _dcm(path):
    ds_min().save_as(str(path), enforce_file_format=False)
    return str(path)


def _names(app):
    return sorted(os.path.basename(p) for p in app._folder_files)


# ── TC-FOLDER-01 ─────────────────────────────────────────────────────────────

def test_TC_FOLDER_01_scan_inclusion_exclusion(qtbot, tmp_path):
    a = _dcm(tmp_path / "a.dcm")
    _dcm(tmp_path / "b.DICOM")
    _dcm(tmp_path / "c")
    _dcm(tmp_path / ".hidden.dcm")
    (tmp_path / "notes.txt").write_text("x")
    (tmp_path / "sub").mkdir()

    app = _app(qtbot)
    app.load_file(a)

    assert set(_names(app)) == {"a.dcm", "b.DICOM", "c"}


# ── TC-FOLDER-02 ─────────────────────────────────────────────────────────────

def test_TC_FOLDER_02_natural_sort_order(qtbot, tmp_path):
    for n in ("file1.dcm", "file2.dcm", "file10.dcm", "file20.dcm"):
        _dcm(tmp_path / n)
    app = _app(qtbot)
    app.load_file(str(tmp_path / "file1.dcm"))
    assert [os.path.basename(p) for p in app._folder_files] == \
        ["file1.dcm", "file2.dcm", "file10.dcm", "file20.dcm"]


# ── TC-FOLDER-03 ─────────────────────────────────────────────────────────────

def test_TC_FOLDER_03_open_file_always_in_list(qtbot, tmp_path):
    ref = _dcm(tmp_path / "report.pdf.dcmref")
    _dcm(tmp_path / "x.dcm")
    _dcm(tmp_path / "y.dcm")
    app = _app(qtbot)
    app.load_file(ref)
    assert set(_names(app)) == {"report.pdf.dcmref", "x.dcm", "y.dcm"}


# ── TC-FOLDER-04 ─────────────────────────────────────────────────────────────

def test_TC_FOLDER_04_unlistable_folder_single_file_nav_disabled(qtbot, tmp_path, monkeypatch):
    path = _dcm(tmp_path / "a.dcm")
    _dcm(tmp_path / "b.dcm")
    app = _app(qtbot)
    app.load_file(path)

    def boom(*a, **k):
        raise PermissionError("nope")

    monkeypatch.setattr(main.os, "listdir", boom)
    app._scan_folder(app.current_file)

    assert app._folder_files == [app.current_file]
    assert app.prev_action.isEnabled() is False
    assert app.next_action.isEnabled() is False


# ── TC-FOLDER-05 ─────────────────────────────────────────────────────────────

def test_TC_FOLDER_05_position_indicator_1_based(qtbot, tmp_path):
    for n in ("s1.dcm", "s2.dcm", "s3.dcm"):
        _dcm(tmp_path / n)
    app = _app(qtbot)
    app.load_file(str(tmp_path / "s2.dcm"))
    assert app.nav_label.text() == "2 / 3"


# ── TC-FOLDER-06 ─────────────────────────────────────────────────────────────

def test_TC_FOLDER_06_prev_next_enable_at_ends(qtbot, tmp_path):
    for n in ("s1.dcm", "s2.dcm", "s3.dcm"):
        _dcm(tmp_path / n)
    app = _app(qtbot)

    app.load_file(str(tmp_path / "s1.dcm"))
    assert app.prev_action.isEnabled() is False
    assert app.next_action.isEnabled() is True

    app.load_file(str(tmp_path / "s3.dcm"))
    assert app.prev_action.isEnabled() is True
    assert app.next_action.isEnabled() is False


# ── TC-FOLDER-07 ─────────────────────────────────────────────────────────────

def test_TC_FOLDER_07_navigate_loads_adjacent_updates_indicator(qtbot, tmp_path):
    for n in ("s1.dcm", "s2.dcm", "s3.dcm"):
        _dcm(tmp_path / n)
    app = _app(qtbot)
    app.load_file(str(tmp_path / "s2.dcm"))

    app._navigate(1)
    assert os.path.basename(app.current_file) == "s3.dcm"
    assert app.nav_label.text() == "3 / 3"

    app._navigate(-1)
    app._navigate(-1)
    assert os.path.basename(app.current_file) == "s1.dcm"
    assert app.nav_label.text() == "1 / 3"


# ── TC-FOLDER-08 ─────────────────────────────────────────────────────────────

def test_TC_FOLDER_08_alt_arrows_bound_to_prev_next(qtbot):
    app = _app(qtbot)
    assert app.prev_action.shortcut() == QKeySequence("Alt+Left")
    assert app.next_action.shortcut() == QKeySequence("Alt+Right")


# ── TC-FOLDER-09 (EXPECTED-FAIL — SRS-008 known deviation) ──────────────────

@pytest.mark.xfail(
    strict=True,
    reason="SRS-008 Limitation: the sibling list / position indicator / prev-next "
    "targets are rebuilt only in load_file, never after Save As. After Save As to "
    "a different directory current_file points into the new folder while "
    "_folder_files still lists the old one. Target after fix: Save As rescans the "
    "new containing folder (or invalidates the indicator/targets).",
)
def test_TC_FOLDER_09_folder_list_stale_after_save_as_elsewhere(qtbot, tmp_path, qfd):
    dir_a = tmp_path / "dirA"
    dir_a.mkdir()
    for n in ("s1.dcm", "s2.dcm", "s3.dcm"):
        _dcm(dir_a / n)
    dir_b = tmp_path / "dirB"
    dir_b.mkdir()

    app = _app(qtbot)
    app.load_file(str(dir_a / "s2.dcm"))
    app._modified = True

    qfd(dir_b / "renamed.dcm")
    app.save_file_as()

    cur_dir = os.path.dirname(app.current_file)
    assert all(os.path.dirname(p) == cur_dir for p in app._folder_files)


# ── _confirm_discard_if_modified ────────────────────────────────────────────

def _loaded_modified(qtbot, tmp_path):
    app = _app(qtbot)
    app.load_file(_dcm(tmp_path / "cur.dcm"))
    app._modified = True
    return app


# ── TC-FOLDER-10 ─────────────────────────────────────────────────────────────

def test_TC_FOLDER_10_confirm_save_branch(qtbot, tmp_path, qmb):
    qmb(SB.Save)
    app = _loaded_modified(qtbot, tmp_path)
    calls = []

    def fake_save():
        calls.append(1)
        app._modified = False

    app.save_file = fake_save
    assert app._confirm_discard_if_modified() is True
    assert calls == [1]


# ── TC-FOLDER-11 ─────────────────────────────────────────────────────────────

def test_TC_FOLDER_11_confirm_discard_branch(qtbot, tmp_path, qmb):
    qmb(SB.Discard)
    app = _loaded_modified(qtbot, tmp_path)
    calls = []
    app.save_file = lambda: calls.append(1)
    assert app._confirm_discard_if_modified() is True
    assert calls == []


# ── TC-FOLDER-12 ─────────────────────────────────────────────────────────────

def test_TC_FOLDER_12_confirm_cancel_branch(qtbot, tmp_path, qmb):
    qmb(SB.Cancel)
    app = _loaded_modified(qtbot, tmp_path)
    cur = app.current_file
    assert app._confirm_discard_if_modified() is False
    assert app._modified is True
    assert app.current_file == cur


# ── TC-FOLDER-13 ─────────────────────────────────────────────────────────────

def test_TC_FOLDER_13_no_modifications_proceeds_no_prompt(qtbot, tmp_path, qmb):
    calls = qmb(SB.Discard)
    app = _app(qtbot)
    app.load_file(_dcm(tmp_path / "cur.dcm"))
    assert app._modified is False
    assert app._confirm_discard_if_modified() is True
    assert [c for c in calls if c[0] == "question"] == []


# ── TC-FOLDER-14 ─────────────────────────────────────────────────────────────

def test_TC_FOLDER_14_save_chosen_but_write_fails_switch_abandoned(qtbot, tmp_path, qmb):
    qmb(SB.Save)
    app = _loaded_modified(qtbot, tmp_path)
    cur = app.current_file
    app.save_file = lambda: None            # save "fails" — _modified stays set
    assert app._confirm_discard_if_modified() is False
    assert app._modified is True
    assert app.current_file == cur


# ── TC-FOLDER-15 ─────────────────────────────────────────────────────────────

def test_TC_FOLDER_15_unsaved_changes_dialog_contents(qtbot, tmp_path, qmb):
    calls = qmb(SB.Discard)
    app = _loaded_modified(qtbot, tmp_path)
    app._confirm_discard_if_modified()

    q = [c for c in calls if c[0] == "question"][-1]
    args = q[1]
    assert args[1] == "Unsaved Changes"
    buttons = args[3]
    assert buttons & SB.Save and buttons & SB.Discard and buttons & SB.Cancel
    assert args[4] == SB.Save


# ── TC-FOLDER-16 ─────────────────────────────────────────────────────────────

_XF = pytest.mark.xfail(
    strict=True,
    reason="SRS-009 Known deviation / finding D1: the unsaved-edit guard is only "
    "enforced on the folder prev/next path. File->Open, Open Recent, drag-and-drop "
    "and the macOS FileOpen event all call load_file directly with no prompt, and "
    "closeEvent never checks _modified. Target after fix: the guard runs at the "
    "load_file entry point and in a closeEvent override that calls event.ignore() "
    "when the guard aborts.",
)


@pytest.mark.parametrize("path_id", [
    pytest.param("open_dialog", marks=_XF),
    pytest.param("recent", marks=_XF),
    pytest.param("drag_drop", marks=_XF),
    pytest.param("file_open_event", marks=_XF),
    "folder_nav",
    pytest.param("close_event", marks=_XF),
])
def test_TC_FOLDER_16_unsaved_guard_across_switch_paths(qtbot, tmp_path, qfd, path_id):
    app = _app(qtbot)
    cur = _dcm(tmp_path / "cur.dcm")
    other = _dcm(tmp_path / "other.dcm")     # exists before the scan so folder_nav has a target
    app.load_file(cur)
    app._modified = True
    original_ds = app._dataset

    consulted = []
    app._confirm_discard_if_modified = lambda: (consulted.append(1), False)[1]

    if path_id == "open_dialog":
        qfd(other)
        app.open_file_dialog()
    elif path_id == "recent":
        app.settings.setValue("recent_files", [other])
        app._update_recent_menu()
        app.recent_menu.actions()[0].trigger()
    elif path_id == "drag_drop":
        from PyQt6.QtCore import QMimeData, QPointF, Qt, QUrl
        from PyQt6.QtGui import QDropEvent
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(other)])
        app.dropEvent(QDropEvent(QPointF(1, 1), Qt.DropAction.CopyAction, mime,
                                 Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    elif path_id == "file_open_event":
        class _Evt:
            def type(self):
                return QEvent.Type.FileOpen

            def file(self):
                return other

        class _Self:
            _window = app

        DicomApplication.event(_Self(), _Evt())
    elif path_id == "folder_nav":
        app._navigate(1)
    elif path_id == "close_event":
        ev = QCloseEvent()
        app.closeEvent(ev)
        assert ev.isAccepted() is False        # target: window stays open
        assert consulted == [1]
        return

    assert consulted == [1], "the unsaved-edit guard was not consulted"
    assert app._dataset is original_ds, "the dataset was replaced despite the abort"
