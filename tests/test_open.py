"""TEST_CASES §3.9 — DicomViewerApp file opening (Integration).

Headless QApplication; full main window; QFileDialog / QMessageBox / QInputDialog
static methods monkeypatched; isolated QSettings scope (``iso_settings``).

TC-OPEN-01 .. TC-OPEN-31. TC-OPEN-26 / TC-OPEN-27 are subprocess E2E cases that
require a ``main()`` self-test seam that does not exist in the source; they are
deferred to §3.14 and marked skip here.
"""

from __future__ import annotations

import os

import pytest
from PyQt6.QtCore import QEvent, QMimeData, QPoint, QPointF, Qt, QUrl
from PyQt6.QtGui import QAction, QDragEnterEvent, QDropEvent

from dicomviewer.app import file_io as fileiomod
from dicomviewer.app.application import DicomApplication
from dicomviewer.app.window import DicomViewerApp
from dicomviewer.diagnostics import path_for_log
from factory import ds_flat_multivr, ds_min, write_malformed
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

    # Before the prune: A still appears in the menu and activating it warns.
    app._update_recent_menu()
    texts = [act.text() for act in app.recent_menu.actions()]
    assert "a.dcm" in texts
    a_action = next(act for act in app.recent_menu.actions() if act.text() == "a.dcm")
    a_action.trigger()
    assert any(c[0] == "warning" and c[1][1] == "File Not Found" for c in calls)

    # Loading C prunes the now-missing A.
    c = _dicom(tmp_path, "c.dcm")
    app.load_file(c)
    assert app._get_recent() == [c, b]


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


# ── TC-OPEN-29 ───────────────────────────────────────────────────────────────

def _strip_values(app):
    return [value.text() for _caption, value in app.header_strip._cells]


# Each view is filled and then made to raise, so the case also checks that
# what it had built for the new file is taken down, not left half-shown.
_EMPTIED = {
    "tag tree": lambda app: app.tag_tree.topLevelItemCount() == 0,
    "header strip": lambda app: set(_strip_values(app)) == {"—"},
    "image panel": lambda app: (
        app.image_panel._image_label.text() == "Cannot show this image."
        and app.image_panel._raw_frames == []),
    "sector panel": lambda app: (
        app._sector_panel._dataset is None
        and app._right_tabs.currentIndex() == 0),
}


@pytest.mark.parametrize("view,attr,method", [
    ("tag tree", "tag_tree", "populate"),
    ("header strip", "header_strip", "load_dataset"),
    ("image panel", "image_panel", "load_dataset"),
    ("sector panel", "_sector_panel", "load_dataset"),
])
def test_TC_OPEN_29_view_that_cannot_show_file_does_not_stop_the_switch(
        qtbot, tmp_path, monkeypatch, view, attr, method):
    """SRS-007 AC-007-6: one view failing costs that view, not the switch."""
    from factory import ds_monochrome2, ds_topcon
    a = _dicom(tmp_path, "a.dcm")
    new = ds_topcon("rnfl")
    pix = ds_monochrome2()
    for keyword in ("Rows", "Columns", "SamplesPerPixel",
                    "PhotometricInterpretation", "BitsAllocated", "BitsStored",
                    "HighBit", "PixelRepresentation", "PixelData"):
        setattr(new, keyword, getattr(pix, keyword))
    b = _write(new, tmp_path / "b.dcm")

    app = _app(qtbot)
    app.load_file(a)

    target = getattr(app, attr)
    real = getattr(target, method)

    def fill_then_raise(ds):
        real(ds)
        if ds is not None:          # the header strip is emptied through None
            raise ValueError("cannot convert float NaN to integer")
    monkeypatch.setattr(target, method, fill_then_raise)

    app.load_file(b)                               # must not raise

    resolved = str((tmp_path / "b.dcm").resolve())
    assert app.current_file == resolved
    assert app.windowTitle() == "b.dcm — DICOM Viewer"
    assert app._modified is False
    assert app._dataset_context["File"] == path_for_log(resolved)
    status = app.status_label.text()
    assert status.startswith(resolved)
    assert f"Could not show: {view} (Help → Recent Problems)" in status
    assert app._get_recent()[0] == resolved
    assert app._folder_files[app._folder_index] == resolved
    assert app.save_action.isEnabled() and app.save_as_action.isEnabled()
    assert _EMPTIED[view](app)


# ── TC-OPEN-30 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_30_views_that_show_the_file_name_nothing_in_status(
        qtbot, tmp_path):
    """SRS-007 AC-007-6: the status bar names a view only when it failed."""
    app = _app(qtbot)
    app.load_file(_dicom(tmp_path))
    assert "Could not show" not in app.status_label.text()


# ── TC-OPEN-31 ───────────────────────────────────────────────────────────────

def test_TC_OPEN_31_size_unreadable_after_read_still_switches(
        qtbot, tmp_path, monkeypatch):
    """SRS-016 AC-016-6: a file gone by the time its size is read still opens."""
    path = _dicom(tmp_path)
    app = _app(qtbot)

    def gone(_path):
        raise FileNotFoundError(_path)
    monkeypatch.setattr(fileiomod.os.path, "getsize", gone)
    app.load_file(path)

    resolved = str((tmp_path / "a.dcm").resolve())
    assert app.current_file == resolved
    assert app.status_label.text().startswith(f"{resolved}   |   size unknown   |   ")
