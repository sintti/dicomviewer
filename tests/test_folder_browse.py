"""TEST_CASES §3.10 — DicomViewerApp folder browsing (Integration).

Headless QApplication; full main window; isolated QSettings. The sibling list is
``app._folder_files`` (resolved absolute paths); position is ``app._folder_index``;
the toolbar indicator is ``app.nav_label``.

TC-FOLDER-01 .. TC-FOLDER-19.
"""

from __future__ import annotations

import os

import pytest
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence
from PySide6.QtWidgets import QMessageBox
from PySide6.QtCore import QEvent

from dicomviewer.app import folder_nav as navmod
from dicomviewer.app.application import DicomApplication
from dicomviewer.app.window import DicomViewerApp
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

    def boom(*a, **k):
        raise PermissionError("nope")

    monkeypatch.setattr(navmod.os, "scandir", boom)
    app = _app(qtbot)
    app.load_file(path)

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


# ── TC-FOLDER-09 ──────────────────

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

@pytest.mark.parametrize("path_id", [
    "open_dialog",
    "recent",
    "drag_drop",
    "file_open_event",
    "folder_nav",
    "close_event",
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
        from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
        from PySide6.QtGui import QDropEvent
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


# ── TC-FOLDER-17 ─────────────────────────────────────────────────────────────

def test_TC_FOLDER_17_unreadable_file_costs_no_edits(qtbot, tmp_path, qmb, monkeypatch):
    """A file that cannot be read is reported without asking to give up the
    edits: the guard runs once the new file has been read (audit P1 item 6)."""
    app = _loaded_modified(qtbot, tmp_path)
    original = app._dataset
    calls = qmb(SB.Discard)

    def unreadable(*_a, **_k):
        raise OSError("unreadable")

    monkeypatch.setattr("dicomviewer.app.file_io.pydicom.dcmread", unreadable)
    app.load_file(_dcm(tmp_path / "other.dcm"))

    assert [c for c in calls if c[0] == "question"] == []
    assert [c[1][1] for c in calls if c[0] == "critical"] == ["Error Reading File"]
    assert app._dataset is original
    assert app._modified is True


# ── TC-FOLDER-18 .. 19 : the listing is reused while the folder is unchanged
#    (audit P2 item 17)

def _count_scandir(monkeypatch):
    calls = []
    real = navmod.os.scandir
    monkeypatch.setattr(navmod.os, "scandir",
                        lambda folder: (calls.append(folder), real(folder))[1])
    return calls


def _study(tmp_path):
    """A folder of its own: the isolated settings file is written to tmp_path,
    and each write would change that folder's modified time."""
    folder = tmp_path / "study"
    folder.mkdir()
    return folder


def test_TC_FOLDER_18_stepping_through_a_folder_lists_it_once(qtbot, tmp_path, monkeypatch):
    tmp_path = _study(tmp_path)
    for n in ("s1.dcm", "s2.dcm", "s3.dcm", "s4.dcm"):
        _dcm(tmp_path / n)
    isfile_calls = []
    real_isfile = navmod.os.path.isfile
    monkeypatch.setattr(navmod.os.path, "isfile",
                        lambda p: (isfile_calls.append(p), real_isfile(p))[1])
    listed = _count_scandir(monkeypatch)
    app = _app(qtbot)
    app.load_file(str(tmp_path / "s1.dcm"))
    for _ in range(3):
        app._navigate(+1)
    assert app.nav_label.text() == "4 / 4"
    assert listed == [str(tmp_path)]
    # Only load_file's own check of each file it opens: the listing brings each
    # entry's type with it, so no sibling is stat-ed.
    assert isfile_calls == [str(tmp_path / f"s{i}.dcm") for i in range(1, 5)]


def test_TC_FOLDER_19_a_changed_or_old_listing_is_read_again(qtbot, tmp_path, monkeypatch):
    tmp_path = _study(tmp_path)
    _dcm(tmp_path / "s1.dcm")
    _dcm(tmp_path / "s2.dcm")
    listed = _count_scandir(monkeypatch)
    app = _app(qtbot)
    app.load_file(str(tmp_path / "s1.dcm"))
    assert _names(app) == ["s1.dcm", "s2.dcm"]

    _dcm(tmp_path / "s3.dcm")             # changes the folder's modified time
    app._navigate(+1)
    assert _names(app) == ["s1.dcm", "s2.dcm", "s3.dcm"]
    assert len(listed) == 2

    # A modified time that does not move (coarse network or FAT clocks) is
    # outlasted by the age limit.
    folder_scan = app._folder_scan
    app._folder_scan = (folder_scan[0], folder_scan[1],
                        folder_scan[2] - app.FOLDER_SCAN_MAX_AGE_S)
    app._navigate(+1)
    assert len(listed) == 3


def test_TC_FOLDER_20_a_big_folder_is_listed_without_reading_its_files(qtbot, tmp_path):
    """AC-008-14: hundreds of files list with one directory read, none opened."""
    import time

    folder = _study(tmp_path)
    for i in range(2000):
        (folder / f"s{i:04d}.dcm").write_bytes(b"")
    (folder / "notes.txt").write_text("not a scan")
    app = _app(qtbot)
    app.file_strip.set_files = lambda *a, **k: None     # listing only: no previews
    app.load_file = lambda path: None
    started = time.monotonic()
    app._scan_folder(str(folder / "s0000.dcm"))
    elapsed = time.monotonic() - started
    assert len(app._folder_files) == 2000
    assert app.nav_label.text() == "1 / 2000"
    assert elapsed < 2.0
