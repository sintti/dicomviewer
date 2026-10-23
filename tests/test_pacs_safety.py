"""SRS-066: where each image came from, an image cut short never shown, and
the PACS session ended after a while without activity (redesign step 22).

The studies come from ``tests/fake_dicomweb.py`` on localhost; the proxy
variables are cleared so it is reached directly.
"""

from __future__ import annotations

import io
from pathlib import Path

import pydicom
import pytest
from factory import ds_monochrome2
from fake_dicomweb import FakeDicomWeb
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication
from test_pacs_open import _add, _app, _no_proxy  # noqa: F401  (a fixture)

from dicomviewer.app.file_io import INTENDED_USE_NOTICE, LOCAL_SOURCE, _read_and_prepare
from dicomviewer.app.pacs import SESSION_SETTING
from dicomviewer.pacs.dicomweb import DicomWebClient
from dicomviewer.pacs.query import Series
from dicomviewer.pacs.retrieve import RetrievedStudies, retrieve
from dicomviewer.render.limits import incomplete_refusal
from dicomviewer.ui.image_panel import prepare_image
from dicomviewer.ui.pacs import PacsServersDialog

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")


def _file(tmp_path, name="local.dcm", cut=0) -> str:
    """A 64 x 64 image, its last *cut* bytes left off."""
    ds = ds_monochrome2()
    ds.Rows = ds.Columns = 64
    ds.PixelData = bytes(64 * 64 * 2)
    out = io.BytesIO()
    ds.save_as(out, enforce_file_format=True)
    data = out.getvalue()
    path = tmp_path / name
    path.write_bytes(data[:len(data) - cut] if cut else data)
    return str(path)


# ── TC-PSAFE-01 ──────────────────────────────────────────────────────────────

def test_TC_PSAFE_01_the_source_is_shown(qtbot, tmp_path):
    """AC-066-1: the status bar and slot header say where the file came from;
    the status bar says the viewer is not for diagnosis."""
    with FakeDicomWeb() as fake:
        _add(fake, "1", ("CT",))
        a = _app(qtbot, fake)
        a.set_slot_layout(2)
        a.pacs_page.group_button("CT").click()          # the study, into slot A
        slot = a.slots[0]
        assert slot.document.source == "PACS: Fake"
        assert slot.header.source == "PACS: Fake"
        assert "PACS: Fake" in slot.header.accessibleName()
        assert a.source_label.text() == "PACS: Fake"
        assert a.notice_label.isVisible()
        assert a.notice_label.text() == INTENDED_USE_NOTICE == "Not for diagnostic use"

        a.activate_slot(a.slots[1])
        a.load_file(_file(tmp_path))
        assert a.slots[1].header.source == LOCAL_SOURCE == "Local file"
        assert a.source_label.text() == "Local file"
        a.activate_slot(a.slots[0])
        assert a.source_label.text() == "PACS: Fake"   # follows the active slot
        a.close()


def test_TC_PSAFE_01b_nothing_said_without_a_file(qtbot):
    """AC-066-1: with no file open, no source and no notice."""
    from dicomviewer.app.window import DicomViewerApp
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.show()
    assert a.source_label.text() == ""
    assert not a.notice_label.isVisible()
    assert a.slots[0].header.source == ""


# ── TC-PSAFE-02 ──────────────────────────────────────────────────────────────

def test_TC_PSAFE_02_an_image_cut_short_is_not_shown(qtbot, tmp_path):
    """AC-066-2: pixel data shorter than its header says is refused, and
    the image panel says the image is incomplete; the tags still show."""
    from dicomviewer.app.window import DicomViewerApp
    path = _file(tmp_path, "cut.dcm", cut=3000)
    ds, prepared, _ = _read_and_prepare(path)
    assert prepared.frames == () and "incomplete" in prepared.message
    assert "5,192 bytes" in prepared.message and "8,192" in prepared.message

    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.show()
    a.load_file(path)
    label = a.image_panel._image_label
    assert label.pixmap().isNull()
    assert label.text().startswith("This image is incomplete")
    assert a.tag_tree.topLevelItemCount() > 0       # the tags are shown


def test_TC_PSAFE_02b_a_whole_image_is_not_refused(tmp_path):
    """AC-066-2: whole data, padded data and compressed data pass the check."""
    whole = pydicom.dcmread(_file(tmp_path))
    assert incomplete_refusal(whole) is None
    assert prepare_image(whole).message is None

    whole.PixelData = whole.PixelData + b"\0\0"       # more than needed: drawn
    assert incomplete_refusal(whole) is None
    bare = pydicom.Dataset()                          # nothing to check against
    assert incomplete_refusal(bare) is None
    whole.file_meta.TransferSyntaxUID = pydicom.uid.RLELossless
    whole.PixelData = b"\0" * 10                      # left to its decoder
    assert incomplete_refusal(whole) is None


# ── TC-PSAFE-03 ──────────────────────────────────────────────────────────────

def _press(a):
    QApplication.sendEvent(a, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Shift,
                                        Qt.KeyboardModifier.NoModifier))


def test_TC_PSAFE_03_the_session_ends_without_activity(qtbot, tmp_path):
    """AC-066-3: after the minutes set without activity, retrieved images are
    closed and deleted and the results cleared; local files stay."""
    with FakeDicomWeb() as fake:
        _add(fake, "1", ("CT",))
        _add(fake, "2", ("MR",))
        a = _app(qtbot, fake)
        assert a.pacs_session_open                    # from the first search
        assert a._pacs_idle.interval() == 15 * 60_000
        assert a._pacs_idle.timerType() == Qt.TimerType.PreciseTimer
        a._pacs_idle.start(60_000)
        qtbot.wait(200)
        before = a._pacs_idle.remainingTime()
        _press(a)                                     # activity: from now again
        assert a._pacs_idle.remainingTime() > before + 100

        a.set_slot_layout(3)
        a.pacs_page.group_button("CT").click()        # slot A
        a.activate_slot(a.slots[1])
        a.set_pacs_shown(True)
        a.pacs_page.group_button("MR").click()        # slot B
        a.activate_slot(a.slots[2])
        local = _file(tmp_path)
        a.load_file(local)                            # slot C
        root = a.pacs_retrieved.root
        assert root.exists()

        a._on_pacs_idle()
        assert not a.pacs_session_open
        assert [s.document.path for s in a.slots[:3]] == [None, None, local]
        assert a.active_slot is a.slots[2]
        assert not root.exists()
        assert a.pacs_page.studies == [] and a.pacs_page.selected is None
        said = "The PACS session ended after 15 minutes without activity."
        assert a.pacs_page.message.text().startswith(said)
        assert a.pacs_page.message_button.text() == "Search again"
        assert a.status_bar.currentMessage().startswith(said)
        _press(a)                                     # no session: nothing runs
        assert not a.pacs_session_open

        a.load_file(local)                            # the notice goes
        assert a.status_bar.currentMessage() == ""
        a.pacs_page.message_button.click()            # and a new session starts
        qtbot.waitUntil(lambda: not a.pacs_searching, timeout=5000)
        assert a.pacs_session_open and len(a.pacs_page.studies) == 2
        a.close()


def test_TC_PSAFE_03b_not_while_retrieving(qtbot):
    """AC-066-3: a long retrieve is not idleness."""
    with FakeDicomWeb() as fake:
        _add(fake, "1", ("CT",))
        a = _app(qtbot, fake)
        a._pacs_retrieving = True
        a._on_pacs_idle()
        assert a.pacs_session_open and a.pacs_page.studies
        a._pacs_retrieving = False
        a.close()


def _accept_left_open():
    """Without the fix the dialog would stay up: accept it, as a user back
    at the desk would, so the test fails rather than hangs."""
    modal = QApplication.activeModalWidget()
    if modal is not None:
        modal.accept()


def _opened(qtbot, fake):
    """A window with study 1 retrieved into slot A, edited, and back on the viewer."""
    _add(fake, "1", ("CT",))
    a = _app(qtbot, fake)
    a.pacs_page.group_button("CT").click()
    assert a.pacs_retrieved.holds(a.document.path)
    a._mark_modified()
    return a


def test_TC_PSAFE_03c_an_open_edit_dialog_is_cancelled_first(qtbot):
    """AC-066-3: the session ending with a tag's edit dialog open cancels the
    dialog, then closes the file; and says unsaved changes went too."""
    from test_edit_integration import _dbl, _row
    with FakeDicomWeb() as fake:
        a = _opened(qtbot, fake)
        seen = []
        QTimer.singleShot(100, lambda: seen.append(QApplication.activeModalWidget()))
        QTimer.singleShot(150, a._on_pacs_idle)
        QTimer.singleShot(1500, _accept_left_open)
        _dbl(a, _row(a, "(0010,0010)"))          # the real dialog, modal
        assert type(seen[0]).__name__ == "TagEditDialog"
        qtbot.waitUntil(lambda: not a.pacs_session_open, timeout=3000)
        assert a.document.path is None and a.pacs_retrieved.root is None
        assert a.pacs_page.message.text().endswith(
            "closed and deleted, including unsaved changes.")
        a.close()


def test_TC_PSAFE_03d_an_open_save_as_is_cancelled_first(qtbot, tmp_path, monkeypatch):
    """AC-066-3: the session ending with Save As open (the real dialog)
    cancels it: nothing is written, and the file closes after."""
    with FakeDicomWeb() as fake:
        a = _opened(qtbot, fake)
        written = []
        monkeypatch.setattr(a, "_write_dataset", written.append)
        QTimer.singleShot(150, a._on_pacs_idle)
        QTimer.singleShot(1500, _accept_left_open)
        a.save_file_as()
        assert written == []
        qtbot.waitUntil(lambda: not a.pacs_session_open, timeout=3000)
        assert a.document.path is None
        a.close()


# ── TC-PSAFE-04 ──────────────────────────────────────────────────────────────

def test_TC_PSAFE_04_the_session_length_is_a_setting(qtbot):
    """AC-066-4: set in the servers dialog, 15 minutes by default, 1 to 480."""
    from dicomviewer.app.window import DicomViewerApp
    a = DicomViewerApp()
    qtbot.addWidget(a)
    assert a.pacs_session_minutes == 15
    for stored, used in (("30", 30), ("0", 1), ("9999", 480), ("soon", 15)):
        a.settings.setValue(SESSION_SETTING, stored)
        assert a.pacs_session_minutes == used

    dialog = PacsServersDialog([], lambda *_: "", None, session_minutes=20)
    qtbot.addWidget(dialog)
    assert dialog.session_minutes == 20
    dialog.session.setValue(0)
    assert dialog.session_minutes == 1
    dialog.session.setValue(45)
    assert dialog.session_minutes == 45


# ── TC-PSAFE-05 ──────────────────────────────────────────────────────────────

def test_TC_PSAFE_05_series_sharing_a_number_keep_apart(qtbot, tmp_path):
    """AC-066-5: two series with one number get files of their own, and a
    preview and name each in the strip."""
    with FakeDicomWeb() as fake:
        _add(fake, "1", ("MR",), images=(2, 1, 1))
        client = DicomWebClient(fake.url)
        store = RetrievedStudies()
        folder = store.folder_for("1", "study")
        twins = [Series("1.1", 3, "MR", "T2 AX", 2), Series("1.2", 3, "MR", "DWI", 1)]
        files = retrieve(client, "1", folder, twins)
        prefixes = {uid: store.series_key(f[0]) for uid, f in files.items()}
        assert prefixes["1.1"] == "0003" and prefixes["1.2"].startswith("0003x")
        store.keep(folder, twins, files, source="Fake")

        third = Series("1.3", 3, "MR", "FLAIR", 1)    # a later open: taken too
        more = retrieve(client, "1", folder, [third], taken=store.taken(folder))
        assert store.series_key(more["1.3"][0]) not in prefixes.values()
        store.keep(folder, [third], more, source="Fake")
        assert [store.series_label_of(f[0]) for f in (*files.values(), more["1.3"])] == [
            "T2 AX", "DWI", "FLAIR"]
        assert store.source_of(files["1.1"][0]) == "Fake"
        assert store.source_of(str(tmp_path / "x.dcm")) is None
        assert sorted(Path(p).name for p in folder.iterdir())[0] == "0003-00001.dcm"
        store.discard()
