"""TEST_CASES §3.9 — DicomViewerApp file opening (Integration).

Headless QApplication; full main window; QFileDialog / QMessageBox / QInputDialog
static methods monkeypatched; isolated QSettings scope (``iso_settings``).

TC-OPEN-01 .. TC-OPEN-36. TC-OPEN-26 / TC-OPEN-27 are subprocess E2E cases that
require a ``main()`` self-test seam that does not exist in the source; they are
deferred to §3.14 and marked skip here.
"""

from __future__ import annotations

import os
import threading
import time

import pydicom
import pytest
from PyQt6.QtCore import QEvent, QMimeData, QPoint, QPointF, Qt, QUrl
from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QAction, QDragEnterEvent, QDropEvent
from PyQt6.QtWidgets import QProgressDialog

from dicomviewer.app import background as bgmod
from dicomviewer.app import file_io as fileiomod
from dicomviewer.app.application import DicomApplication
from dicomviewer.app.window import DicomViewerApp
from factory import ds_flat_multivr, ds_min, ds_monochrome2, ds_wl, write_malformed
from packaging_meta import bundle_plist

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")


# ── helpers ──────────────────────────────────────────────────────────────────

def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    return a


def _write(ds, path, enforce=False):
    ds.save_as(str(path), enforce_file_format=enforce)
    return str(path)


def _dicom(tmp_path, name="a.dcm", enforce=False):
    return _write(ds_min(), tmp_path / name, enforce)


# ── TC-OPEN-01 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_01_open_via_dialog_calls_load_file(qtbot, qfd, tmp_path, monkeypatch):
    p = _dicom(tmp_path)
    qfd(p)
    app = _app(qtbot)
    calls = []
    monkeypatch.setattr(app, "load_file", lambda path: calls.append(path))

    app.open_file_dialog()
    assert calls == [p]

    calls.clear()
    app.open_file_dialog()                       # same code path as the toolbar button
    assert calls == [p]


# ── TC-OPEN-02 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_02_open_dialog_cancelled_no_change(qtbot, qfd, tmp_path):
    app = _app(qtbot)
    app.load_file(_dicom(tmp_path))
    before = (app.current_file, app._dataset)

    qfd("")                                      # cancel
    calls = []
    app.load_file = lambda p: calls.append(p)
    app.open_file_dialog()

    assert calls == []
    assert (app.current_file, app._dataset) == before


# ── TC-OPEN-03 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_03_open_dialog_caption_and_filters(qtbot, monkeypatch):
    from PyQt6.QtWidgets import QFileDialog
    cap = {}
    monkeypatch.setattr(
        QFileDialog, "getOpenFileName",
        staticmethod(lambda *a, **k: (cap.update(args=a, kw=k), ("", ""))[1]),
    )
    app = _app(qtbot)
    app.open_file_dialog()

    positional = cap["args"]
    assert "Open DICOM File" in positional
    filt = next(x for x in positional if isinstance(x, str) and "DICOM Files" in x)
    assert "*.dcm *.DCM *.dicom *.DICOM" in filt
    assert "All Files (*)" in filt


# ── TC-OPEN-04 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_04_drop_first_file_loaded_extras_ignored(qtbot, tmp_path):
    a = _dicom(tmp_path, "a.dcm")
    b = _dicom(tmp_path, "b.dcm")
    app = _app(qtbot)
    loaded = []
    app.load_file = lambda p: loaded.append(p)

    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(a), QUrl.fromLocalFile(b)])
    ev = QDropEvent(QPointF(1, 1), Qt.DropAction.CopyAction, mime,
                    Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    app.dropEvent(ev)

    assert len(loaded) == 1
    from pathlib import Path
    assert Path(loaded[0]) == Path(a)


# ── TC-OPEN-05 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_05_drag_enter_acceptance_policy(qtbot, tmp_path):
    app = _app(qtbot)

    def enter(mime):
        ev = QDragEnterEvent(QPoint(1, 1), Qt.DropAction.CopyAction, mime,
                             Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        ev.setAccepted(False)
        app.dragEnterEvent(ev)
        return ev.isAccepted()

    local = QMimeData()
    local.setUrls([QUrl.fromLocalFile(_dicom(tmp_path))])
    assert enter(local) is True

    empty = QMimeData()
    assert enter(empty) is False

    remote = QMimeData()
    remote.setUrls([QUrl("http://example/x")])
    assert enter(remote) is False


# ── TC-OPEN-06 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_06_load_missing_path_warns_state_intact(qtbot, qmb, tmp_path):
    calls = qmb()
    app = _app(qtbot)
    app.load_file(_dicom(tmp_path, "good.dcm"))
    good_ds, good_file, good_mod = app._dataset, app.current_file, app._modified
    recent_before = list(app._get_recent())

    missing = tmp_path / "missing.dcm"
    app.load_file(str(missing))

    warn = [c for c in calls if c[0] == "warning"][-1]
    assert warn[1][1] == "File Not Found"
    assert str(missing.resolve()) in warn[1][2]
    assert (app._dataset, app.current_file, app._modified) == (good_ds, good_file, good_mod)
    assert app._get_recent() == recent_before


# ── TC-OPEN-07 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_07_dcmread_raises_critical_state_intact(qtbot, qmb, tmp_path, monkeypatch):
    calls = qmb()
    app = _app(qtbot)
    app.load_file(_dicom(tmp_path, "good.dcm"))
    good = (app._dataset, app.current_file, app._modified)
    recent_before = list(app._get_recent())

    bad = tmp_path / "bad.dcm"
    bad.write_bytes(b"not dicom at all")
    monkeypatch.setattr(fileiomod.pydicom, "dcmread",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom parse")))
    app.load_file(str(bad))

    crit = [c for c in calls if c[0] == "critical"][-1]
    assert crit[1][1] == "Error Reading File"
    assert "boom parse" in crit[1][2]
    assert (app._dataset, app.current_file, app._modified) == good
    assert app._get_recent() == recent_before


# ── TC-OPEN-08 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_08_lenient_part10_with_preamble_loads(qtbot, tmp_path):
    path = _write(ds_min(), tmp_path / "p10.dcm", enforce=True)
    app = _app(qtbot)
    app.load_file(path)
    rows = app.tag_tree.invisibleRootItem().childCount()
    assert rows >= 3
    assert app.tag_tree.invisibleRootItem().child(0).text(0) != "Open a DICOM file to view its tags"


# ── TC-OPEN-09 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_09_lenient_raw_no_preamble_no_meta(qtbot, tmp_path):
    path = str(write_malformed(tmp_path / "raw.dcm", "no_preamble"))
    app = _app(qtbot)
    app.load_file(path)
    assert app._dataset is not None
    assert app.tag_tree.invisibleRootItem().childCount() >= 3


# ── TC-OPEN-10 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_10_lenient_incomplete_file_meta(qtbot, tmp_path):
    ds = ds_min()
    del ds.file_meta.TransferSyntaxUID
    path = _write(ds, tmp_path / "meta.dcm", enforce=False)
    app = _app(qtbot)
    app.load_file(path)
    assert app._dataset is not None
    assert app.tag_tree.invisibleRootItem().childCount() >= 3


# ── TC-OPEN-11 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_11_successful_load_updates_all_surfaces(qtbot, tmp_path):
    path = _write(ds_flat_multivr(), tmp_path / "study.dcm", enforce=False)
    K = len(fileiomod.pydicom.dcmread(path, force=True))
    S = os.path.getsize(path)
    app = _app(qtbot)
    app.load_file(path)

    assert app.windowTitle() == "study.dcm — DICOM Viewer"
    assert "•" not in app.windowTitle()
    status = app.status_label.text()
    assert str(app.current_file) in status
    assert f"{S:,} bytes" in status
    assert f"{K} top-level tags" in status
    assert app.tag_tree.invisibleRootItem().childCount() == K
    assert app._modified is False


# ── TC-OPEN-12 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_12_recent_prepends_abs_path_on_load(qtbot, tmp_path):
    path = _dicom(tmp_path)
    app = _app(qtbot)
    app.load_file(path)
    assert app._get_recent()[0] == str(tmp_path.resolve() / "a.dcm")


# ── TC-OPEN-13 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_13_recent_prepends_on_save_as(qtbot, qfd, tmp_path):
    app = _app(qtbot)
    app.load_file(_dicom(tmp_path, "in.dcm"))
    out = tmp_path / "out.dcm"
    qfd(out)
    app.save_file_as()
    assert os.path.basename(app._get_recent()[0]) == "out.dcm"


# ── TC-OPEN-14 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_14_recent_reopen_moves_to_front(qtbot, tmp_path):
    app = _app(qtbot)
    a = _dicom(tmp_path, "a.dcm")
    b = _dicom(tmp_path, "b.dcm")
    c = _dicom(tmp_path, "c.dcm")
    for p in (a, b, c, a):
        app.load_file(p)
    rec = app._get_recent()
    assert rec == [a, c, b]
    assert len(rec) == 3


# ── TC-OPEN-15 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_15_recent_capped_at_10(qtbot, tmp_path):
    app = _app(qtbot)
    paths = [_dicom(tmp_path, f"f{i:02d}.dcm") for i in range(11)]
    for p in paths:
        app.load_file(p)
    rec = app._get_recent()
    assert len(rec) == 10
    assert paths[0] not in rec
    assert rec[0] == paths[-1]


# ── TC-OPEN-16 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_16_recent_stale_entries_pruned(qtbot, qmb, tmp_path):
    calls = qmb()
    app = _app(qtbot)
    a = _dicom(tmp_path, "a.dcm")
    b = _dicom(tmp_path, "b.dcm")
    app.load_file(a)
    app.load_file(b)
    os.remove(a)

    # Opening another file does not check the list against the disk, so A
    # still appears in the menu; activating it warns and drops it.
    c = _dicom(tmp_path, "c.dcm")
    app.load_file(c)
    assert app._get_recent() == [c, b, a]
    texts = [act.text() for act in app.recent_menu.actions()]
    assert "a.dcm" in texts
    a_action = next(act for act in app.recent_menu.actions() if act.text() == "a.dcm")
    a_action.trigger()
    assert any(c[0] == "warning" and c[1][1] == "File Not Found" for c in calls)
    assert app._get_recent() == [c, b]
    assert "a.dcm" not in [act.text() for act in app.recent_menu.actions()]


# ── TC-OPEN-17 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_17_recent_menu_empty_placeholder(qtbot):
    app = _app(qtbot)
    app._update_recent_menu()
    acts = app.recent_menu.actions()
    assert len(acts) == 1
    assert acts[0].text() == "(No recent files)"
    assert acts[0].isEnabled() is False


# ── TC-OPEN-18 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_18_recent_menu_basename_and_tooltip(qtbot):
    app = _app(qtbot)
    full = os.path.join(os.sep, "some", "deep", "dir", "scan001.dcm")
    app.settings.setValue("recent_files", [full])
    app._update_recent_menu()
    act = app.recent_menu.actions()[0]
    assert act.text() == "scan001.dcm"
    assert act.toolTip() == full


# ── TC-OPEN-19 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_19_recent_menu_activation_loads(qtbot, tmp_path):
    path = _dicom(tmp_path)
    app = _app(qtbot)
    app.settings.setValue("recent_files", [path])
    app._update_recent_menu()
    loaded = []
    app.load_file = lambda p: loaded.append(p)
    app.recent_menu.actions()[0].trigger()
    assert loaded == [path]


# ── TC-OPEN-20 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_20_clear_recent_files_empties_and_persists(qtbot, tmp_path):
    app = _app(qtbot)
    for i in range(3):
        app.load_file(_dicom(tmp_path, f"f{i}.dcm"))
    assert len(app._get_recent()) == 3

    clear = next(a for a in app.findChildren(QAction)
                 if a.text() == "Clear Recent Files")
    clear.trigger()

    assert app._get_recent() == []
    assert app.settings.value("recent_files", [], type=list) == []
    app._update_recent_menu()
    assert app.recent_menu.actions()[0].text() == "(No recent files)"


# ── TC-OPEN-21 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_21_recent_restored_on_next_launch(qtbot, tmp_path):
    a = _dicom(tmp_path, "a.dcm")
    b = _dicom(tmp_path, "b.dcm")
    app1 = _app(qtbot)
    app1.load_file(a)
    app1.load_file(b)
    del app1

    app2 = _app(qtbot)
    assert app2._get_recent() == [b, a]


# ── TC-OPEN-22 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_22_fileopen_event_loads_into_existing_window(qtbot, tmp_path):
    # QFileOpenEvent cannot be instantiated in PyQt6; drive the handler with a
    # duck-typed event + self. The FileOpen branch returns before super().
    path = _dicom(tmp_path)
    win = _app(qtbot)
    loaded = []
    win.load_file = lambda p: loaded.append(p)

    class _Evt:
        def type(self):
            return QEvent.Type.FileOpen

        def file(self):
            return path

    class _Self:
        _window = win

    assert DicomApplication.event(_Self(), _Evt()) is True
    assert loaded == [path]


# ── TC-OPEN-23 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_23_fileopen_event_before_window_is_noop():
    class _Evt:
        def type(self):
            return QEvent.Type.FileOpen

        def file(self):
            return "/whatever.dcm"

    class _Self:
        _window = None

    assert DicomApplication.event(_Self(), _Evt()) is True   # no exception, nothing loaded


# ── TC-OPEN-24 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_24_non_file_event_does_not_fire_open_branch():
    fired = []

    class _Evt:
        def type(self):
            return QEvent.Type.Paint

        def file(self):
            fired.append("file")
            return ""

    class _Self:
        _window = type("W", (), {"load_file": lambda self, p: fired.append("load")})()

    # Reaches `return super().event(event)`; super() rejects the non-DicomApplication
    # self, which is Qt plumbing, not our branch. The open branch must not have run.
    with pytest.raises(TypeError):
        DicomApplication.event(_Self(), _Evt())
    assert fired == []


# ── TC-OPEN-25 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_25_macos_bundle_declares_document_types(monkeypatch):
    # The plist is no longer a pure literal -- its version is derived from
    # dicomviewer.version -- so it is read by running setup.py with
    # setuptools.setup stubbed rather than by ast.literal_eval.
    plist_dict = bundle_plist(monkeypatch)
    doctypes = plist_dict["CFBundleDocumentTypes"]
    exts = {e.lower() for d in doctypes for e in d.get("CFBundleTypeExtensions", [])}
    mimes = {m for d in doctypes for m in d.get("CFBundleTypeMIMETypes", [])}
    assert {"dcm", "dicom"} <= exts
    assert "application/dicom" in mimes


# ── TC-OPEN-26 / TC-OPEN-27 (subprocess via the DICOMVIEWER_SELFTEST seam) ──
# Intentional duplicates of TC-E2E-10 / TC-E2E-11 (spec: do not dedupe).

import subprocess as _sp
import sys as _sys

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _selftest(*args):
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["DICOMVIEWER_SELFTEST"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    p = _sp.run([_sys.executable, "main.py", *args], cwd=_REPO, env=env,
                capture_output=True, timeout=60)
    return p.returncode, p.stdout.decode("utf-8", "replace")


def test_TC_OPEN_26_command_line_first_argument(tmp_path):
    study = _dicom(tmp_path, "study.dcm")
    other = _dicom(tmp_path, "other.dcm")

    rc, out = _selftest(study)                         # valid path
    assert rc == 0 and "TITLE=study.dcm" in out and "DIALOG=" not in out

    rc, out = _selftest()                              # no arguments
    assert rc == 0 and "TREE_ROW0=Open a DICOM file to view its tags" in out

    rc, out = _selftest(str(tmp_path / "missing.dcm"))   # absent path
    assert rc == 0 and "DIALOG=File Not Found" in out
    assert "TREE_ROW0=Open a DICOM file to view its tags" in out

    rc, out = _selftest(study, other)                  # two paths -> 2nd ignored
    assert rc == 0 and "TITLE=study.dcm" in out


def test_TC_OPEN_27_command_line_non_path_token_pops_dialog():
    rc, out = _selftest("-psn_0_123")
    assert rc == 0
    assert "DIALOG=" not in out                        # target: token ignored


# ── TC-OPEN-28 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_28_load_directory_path_treated_as_not_found(qtbot, qmb, tmp_path):
    calls = qmb()
    app = _app(qtbot)
    app.load_file(_dicom(tmp_path, "good.dcm"))
    good = (app._dataset, app.current_file, app._modified)
    recent_before = list(app._get_recent())

    adir = tmp_path / "adir"
    adir.mkdir()
    app.load_file(str(adir))

    warn = [c for c in calls if c[0] == "warning"][-1]
    assert warn[1][1] == "File Not Found"
    assert (app._dataset, app.current_file, app._modified) == good
    assert app._get_recent() == recent_before


# ── TC-OPEN-29 .. 30 : a panel that fails does not half-switch (audit P1 item 12)

def _describes(app, path):
    """Every part of the window that names the open file names *path*."""
    name = os.path.basename(path)
    return (app.current_file == path
            and app.windowTitle().startswith(name)
            and app.status_label.text().startswith(path)
            and app._get_recent()[0] == path
            and app._folder_files[app._folder_index] == path)


def test_TC_OPEN_29_non_finite_window_opens_cleanly(qtbot, qmb, tmp_path, monkeypatch):
    """Read under pydicom's default validation, as the application reads files."""
    monkeypatch.setattr(pydicom.config.settings, "reading_validation_mode",
                        pydicom.config.WARN)
    qmb()
    app = _app(qtbot)
    app.load_file(_dicom(tmp_path, "a.dcm"))
    b = _write(ds_wl("nan", "100", as_str=True), tmp_path / "b.dcm")
    app.load_file(b)                                    # must not raise
    assert _describes(app, b)


@pytest.mark.parametrize("panel,method", [
    ("tag_tree", "populate"),
    ("header_strip", "load_dataset"),
    ("image_panel", "show_prepared"),
    ("_sector_panel", "load_dataset"),
])
def test_TC_OPEN_30_a_panel_that_raises_does_not_half_switch(
        qtbot, qmb, tmp_path, monkeypatch, panel, method):
    """One panel failing is shown in that panel; the rest of the switch happens."""
    qmb()
    app = _app(qtbot)
    app.load_file(_dicom(tmp_path, "a.dcm"))
    b = _dicom(tmp_path, "b.dcm")

    def broken(ds, *_a, **_k):
        if ds is not None:          # None is the no-file state a fallback shows
            raise RuntimeError("unusual data")

    monkeypatch.setattr(getattr(app, panel), method, broken)
    app.load_file(b)                                    # must not raise

    assert _describes(app, b)
    assert app._modified is False
    if panel == "tag_tree":
        root = app.tag_tree.invisibleRootItem()
        assert root.child(0).text(0) == "Tags could not be shown: unusual data"
    if panel == "image_panel":
        assert "unusual data" in app.image_panel._image_label.text()


# ── TC-OPEN-31 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_31_oversized_image_still_opens_its_tags(qtbot, qmb, tmp_path):
    """A file whose image is refused for size still opens: tags, header and
    status describe it, and the image panel says why there is no image."""
    qmb()
    ds = ds_monochrome2()
    ds.Rows = ds.Columns = 4096
    ds.NumberOfFrames = 1200
    app = _app(qtbot)
    app.load_file(_dicom(tmp_path, "a.dcm"))
    b = _write(ds, tmp_path / "huge.dcm")
    app.load_file(b)
    assert _describes(app, b)
    assert app.tag_tree.invisibleRootItem().childCount() == len(app._dataset)
    assert app.image_panel._image_label.text().startswith("This image declares")


# ── TC-OPEN-32 .. 36 : reading and decoding run off the UI thread (audit P2 item 16)

def _slow_dcmread(monkeypatch, seconds):
    real = pydicom.dcmread
    threads = []

    def slow(*a, **k):
        threads.append(threading.current_thread())
        time.sleep(seconds)
        return real(*a, **k)

    monkeypatch.setattr("dicomviewer.app.file_io.pydicom.dcmread", slow)
    return threads


def test_TC_OPEN_32_read_and_decode_run_off_the_ui_thread(qtbot, qmb, tmp_path, monkeypatch):
    qmb()
    read_on = _slow_dcmread(monkeypatch, 0)
    decoded_on = []
    real_prepare = fileiomod.prepare_image
    monkeypatch.setattr(fileiomod, "prepare_image",
                        lambda ds: (decoded_on.append(threading.current_thread()),
                                    real_prepare(ds))[1])
    app = _app(qtbot)
    path = _write(ds_monochrome2(), tmp_path / "a.dcm")
    app.load_file(path)
    assert read_on and decoded_on
    assert threading.main_thread() not in read_on + decoded_on
    assert _describes(app, path)
    assert len(app.image_panel._pixmaps) == 1


def test_TC_OPEN_33_window_keeps_processing_events_during_a_slow_read(
        qtbot, qmb, tmp_path, monkeypatch):
    """Paint and timer events run while the file is read: no "Not responding"."""
    qmb()
    _slow_dcmread(monkeypatch, 0.4)
    app = _app(qtbot)
    seen = []
    QTimer.singleShot(50, lambda: seen.append(app._loading))
    app.load_file(_dicom(tmp_path))
    assert seen == [True]


def test_TC_OPEN_34_an_open_requested_during_a_load_follows_it(
        qtbot, qmb, tmp_path, monkeypatch):
    """One file at a time: a second request (an OS open event, say) waits its turn."""
    qmb()
    _slow_dcmread(monkeypatch, 0.3)
    app = _app(qtbot)
    first, second = _dicom(tmp_path, "a.dcm"), _dicom(tmp_path, "b.dcm")
    QTimer.singleShot(50, lambda: app.load_file(second))
    app.load_file(first)
    assert app.current_file == first
    qtbot.waitUntil(lambda: app.current_file == second, timeout=5000)
    assert _describes(app, second)


def test_TC_OPEN_35_busy_dialog_shown_only_while_a_slow_read_runs(
        qtbot, qmb, tmp_path, monkeypatch):
    qmb()
    monkeypatch.setattr(bgmod, "BUSY_DIALOG_DELAY_MS", 50)
    _slow_dcmread(monkeypatch, 0.6)
    app = _app(qtbot)
    app.show()
    visible = []
    QTimer.singleShot(400, lambda: visible.extend(
        d.labelText() for d in app.findChildren(QProgressDialog) if d.isVisible()))
    app.load_file(_dicom(tmp_path, "slow.dcm"))
    assert visible == ["Opening slow.dcm…"]
    assert not [d for d in app.findChildren(QProgressDialog) if d.isVisible()]


def test_TC_OPEN_36_a_decode_that_raises_still_opens_the_tags(qtbot, qmb, tmp_path, monkeypatch):
    """A decode failure on the worker reaches the image panel's own guard."""
    qmb()

    def broken(_ds):
        raise RuntimeError("decoder crashed")

    monkeypatch.setattr(fileiomod, "prepare_image", broken)
    app = _app(qtbot)
    path = _dicom(tmp_path)
    app.load_file(path)
    assert _describes(app, path)
    assert "decoder crashed" in app.image_panel._image_label.text()


# ── TC-OPEN-37 .. 38 : fewer disk checks per open (audit P2 item 17) ────────

def test_TC_OPEN_37_every_disk_access_of_an_open_runs_off_the_ui_thread(
        qtbot, qmb, tmp_path, monkeypatch):
    """Resolving the path, checking it, reading it, sizing it and listing its
    folder all wait on a network share; none of them may block the window."""
    from dicomviewer.app import folder_nav as navmod
    qmb()
    seen = {}

    def spy(module, name):
        real = getattr(module, name)

        def wrapper(*a, **k):
            seen.setdefault(name, set()).add(threading.current_thread())
            return real(*a, **k)

        monkeypatch.setattr(module, name, wrapper)

    spy(fileiomod.os.path, "isfile")
    spy(fileiomod.os.path, "getsize")
    spy(navmod.os, "scandir")
    path = _dicom(tmp_path)
    app = _app(qtbot)
    app.load_file(path)
    assert _describes(app, path)
    assert set(seen) == {"isfile", "getsize", "scandir"}
    assert all(threading.main_thread() not in threads for threads in seen.values())


def test_TC_OPEN_38_opening_does_not_check_the_other_recent_entries(
        qtbot, qmb, tmp_path, monkeypatch):
    """An entry on a disconnected share could take seconds to fail a stat, on
    every open; the list is no longer pruned against the disk on an add."""
    from dicomviewer.app import recent as recentmod
    qmb()
    app = _app(qtbot)
    unreachable = [f"/net/gone/{n}.dcm" for n in range(3)]
    app.settings.setValue("recent_files", unreachable)
    real_isfile = recentmod.os.path.isfile
    checked = []
    monkeypatch.setattr(recentmod.os.path, "isfile",
                        lambda p: checked.append(p) or real_isfile(p))
    path = _dicom(tmp_path)
    app.load_file(path)
    assert not set(checked) & set(unreachable)
    assert app._get_recent() == [path] + unreachable
