"""SRS-064: PACS results grouped by scan type, and opened into the slots
(redesign step 20).

The studies come from ``tests/fake_dicomweb.py`` on localhost, which lists
their series and sends their images by WADO-RS; the proxy variables are
cleared so it is reached directly.
"""

from __future__ import annotations

import io
import os
import tempfile
import time
from pathlib import Path

import pydicom
import pytest
from factory import ds_monochrome2
from fake_dicomweb import FakeDicomWeb, study
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QProgressDialog, QPushButton

from dicomviewer.app.window import DicomViewerApp
from dicomviewer.pacs.dicomweb import DicomWebClient, DicomWebError, split_multipart
from dicomviewer.pacs.query import Study
from dicomviewer.pacs.retrieve import (
    FOLDER_PREFIX,
    LOCK_NAME,
    RetrieveCancelled,
    RetrievedStudies,
    remove_stale_folders,
    retrieve_study,
)
from dicomviewer.pacs.servers import PacsServer
from dicomviewer.ui.pacs import scan_type

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")

OCTOBER = "2026-10-01 – 2026-10-31"


@pytest.fixture(autouse=True)
def _no_proxy(monkeypatch):
    for name in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY",
                 "all_proxy"):
        monkeypatch.delenv(name, raising=False)


def _image(study_uid: str, series_uid: str, number: int, modality: str) -> bytes:
    ds = ds_monochrome2()
    ds.StudyInstanceUID, ds.SeriesInstanceUID = study_uid, series_uid
    ds.InstanceNumber, ds.Modality = number, modality
    out = io.BytesIO()
    ds.save_as(out, enforce_file_format=True)
    return out.getvalue()


def _add(fake, uid: str, modalities: tuple[str, ...], images=(2,), date="20261020",
         description=""):
    """A study the fake both finds and sends: *images* per series."""
    fake.studies.append(study(uid, f"P^{uid}", f"ID-{uid}", date, modalities,
                              description or f"{modalities[0]} study {uid}",
                              series=len(images), images=sum(images)))
    fake.instances[uid] = {
        f"{uid}.{s}": [_image(uid, f"{uid}.{s}", n, modalities[0])
                       for n in range(count, 0, -1)]       # sent out of order
        for s, count in enumerate(images, start=1)}


def _studies(a):
    """The study folders retrieved, the lock file aside."""
    return [p for p in a.pacs_retrieved.root.iterdir() if p.name != ".lock"]


def _app(qtbot, fake):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1400, 800)
    a.show()
    qtbot.waitExposed(a)
    server = PacsServer("Fake", fake.url)
    a.pacs_servers.save([server])
    a.pacs_servers.set_current(server.id)
    a.set_pacs_shown(True)
    a.pacs_page.dates.setText(OCTOBER)
    a.pacs_page.search_button.click()
    qtbot.waitUntil(lambda: not a.pacs_searching, timeout=5000)
    return a


# ── TC-POPEN-01 ──────────────────────────────────────────────────────────────

def test_TC_POPEN_01_results_grouped_by_scan_type(qtbot):
    """AC-064-1, AC-064-2: a group per scan type, with a count; groups fold."""
    with FakeDicomWeb() as fake:
        for uid, mods in (("1", ("CT",)), ("2", ("MR",)), ("3", ("SR", "CT")),
                          ("4", ("OPT", "OP")), ("5", ("SR",)), ("6", ("CT",))):
            _add(fake, uid, mods)
        a = _app(qtbot, fake)
        page = a.pacs_page
        assert page.groups() == ["CT", "MR", "OPT", "Other"]     # as they first appear
        labels = [page.group_item(k).text(0) for k in page.groups()]
        assert labels == ["CT · 3 studies", "MR · 1 study", "OPT · 1 study",
                          "Other · 1 study"]
        assert [page.group_button(k).text() for k in page.groups()] == [
            "Open 3 in grid", "Open", "Open", "Open"]
        assert [s.uid for s in page.group_studies(page.group_item("CT"))] == ["1", "3", "6"]
        assert page.group_button("CT").isVisible()

        group = page.group_item("CT")
        assert not group.flags() & Qt.ItemFlag.ItemIsSelectable
        assert page.selected.uid == "1"                 # the first study, not a header
        group.setExpanded(False)                        # folds
        assert not page.results.visualItemRect(group.child(0)).isValid()
        assert page.results.visualItemRect(page.group_item("MR").child(0)).isValid()
        group.setExpanded(True)
        assert page.results.visualItemRect(group.child(0)).isValid()

        assert scan_type(Study("x", modalities=("KO", "PR", "MR"))) == "MR"
        assert scan_type(Study("x")) == "Other"


def test_TC_POPEN_01b_more_results_join_their_groups(qtbot):
    """AC-064-1: a further page adds to the groups and their counts."""
    with FakeDicomWeb() as fake:
        for uid, mods in (("1", ("CT",)), ("2", ("MR",)), ("3", ("CT",)),
                          ("4", ("CT",)), ("5", ("US",)), ("6", ("CT",)), ("7", ("CT",))):
            _add(fake, uid, mods)
        a = DicomViewerApp()
        qtbot.addWidget(a)
        a.show()
        a.PACS_PAGE_SIZE = 3
        server = PacsServer("Fake", fake.url)
        a.pacs_servers.save([server])
        a.pacs_servers.set_current(server.id)
        a.set_pacs_shown(True)
        a.pacs_page.dates.setText(OCTOBER)
        a.pacs_page.search_button.click()
        qtbot.waitUntil(lambda: not a.pacs_searching, timeout=5000)
        page = a.pacs_page
        assert page.groups() == ["CT", "MR"]
        while page.more_button.isVisible():
            page.more_button.click()
            qtbot.waitUntil(lambda: not a.pacs_searching, timeout=5000)
        assert page.groups() == ["CT", "MR", "US"]
        assert page.group_item("CT").text(0) == "CT · 5 studies"
        assert page.group_button("CT").text() == "Open first 4 in grid"
        assert len(page.study_items()) == 7


# ── TC-POPEN-02 ──────────────────────────────────────────────────────────────

def test_TC_POPEN_02_retrieve_writes_whole_studies_only(tmp_path):
    """AC-064-4: a study is written whole, or its folder is gone."""
    kind = 'multipart/related; type="application/dicom"; boundary=b1'
    assert split_multipart(kind, b"--b1\r\nContent-Type: application/dicom\r\n\r\n"
                                 b"AB\r\n--b\r\n--b1\r\n\r\nCD\r\n--b1--\r\n") == [
        b"AB\r\n--b", b"CD"]
    for wrong_kind, body in (("application/dicom+json", b"[]"),
                             ('multipart/related; boundary=b1',
                              b"--b1\r\nContent-Type: image/jpeg\r\n\r\nX\r\n--b1--")):
        with pytest.raises(DicomWebError):
            split_multipart(wrong_kind, body)

    with FakeDicomWeb() as fake:
        _add(fake, "9", ("CT",), images=(3, 2))
        client = DicomWebClient(fake.url)
        seen = []
        (tmp_path / "a").mkdir()
        files = retrieve_study(client, "9", tmp_path / "a", lambda d, t: seen.append((d, t)))
        assert [Path(f).name for f in files] == [
            "0001-00001.dcm", "0001-00002.dcm", "0001-00003.dcm",
            "0002-00001.dcm", "0002-00002.dcm"]
        assert seen == [(0, 5), (1, 5), (2, 5), (3, 5), (4, 5), (5, 5)]   # per image
        assert not list((tmp_path / "a").glob("*.part"))
        assert pydicom.dcmread(files[0]).InstanceNumber == 1

        fake.fail_series["9.2"] = 500                   # the second series fails
        (tmp_path / "b").mkdir()
        with pytest.raises(DicomWebError, match="problem of its own"):
            retrieve_study(client, "9", tmp_path / "b")
        assert not (tmp_path / "b").exists()            # nothing half-written kept

        del fake.fail_series["9.2"]
        (tmp_path / "c").mkdir()

        def cancel(done, total):
            if done:
                raise RetrieveCancelled
        with pytest.raises(RetrieveCancelled):
            retrieve_study(client, "9", tmp_path / "c", cancel)
        assert not (tmp_path / "c").exists()

    store = RetrievedStudies()
    first, second = store.new_folder("2026-10-20-CT"), store.new_folder("2026-10-20-CT")
    assert first != second and first.parent == second.parent == store.root
    assert first.name == "01-2026-10-20-CT" and store.new_folder("../x").name == "03-x"
    if os.name == "posix":
        assert store.root.stat().st_mode & 0o077 == 0  # this user's only
    store.discard()
    assert not first.parent.exists() and store.root is None


# ── TC-POPEN-03 ──────────────────────────────────────────────────────────────

def test_TC_POPEN_03_open_a_group_into_the_slots(qtbot):
    """AC-064-3: Open on a group fills a slot per study, in a matching layout."""
    with FakeDicomWeb() as fake:
        _add(fake, "1", ("CT",), images=(3,))
        _add(fake, "2", ("MR",))
        _add(fake, "3", ("CT",), images=(2, 2))
        a = _app(qtbot, fake)
        a.set_slot_layout(1)
        recent = a.settings.value("recent_files", [])
        a.pacs_page.group_button("CT").click()
        assert not a.pacs_shown and a.viewer_page.isVisible()
        assert a.slot_layout == 2 and a.active_slot is a.slots[0]
        paths = [a.slots[i].document.path for i in range(2)]
        root = a.pacs_retrieved.root
        assert all(p and Path(p).parent.parent == root for p in paths)
        assert [pydicom.dcmread(p).StudyInstanceUID for p in paths] == ["1", "3"]
        assert Path(paths[0]).name == "0001-00001.dcm"  # the first image
        assert len(a._folder_files) == 3                # the strip: the study's images
        assert a.settings.value("recent_files", []) == recent
        assert a.settings.value("slot_layout", 1) in (1, "1")   # not remembered

        a.close()                                       # retrieved studies are deleted
        assert not root.exists()


def test_TC_POPEN_04_open_one_study_into_the_active_slot(qtbot):
    """AC-064-3: Open on a group of one, or Enter on a study, fills the active slot."""
    with FakeDicomWeb() as fake:
        _add(fake, "1", ("CT",))
        _add(fake, "2", ("MR",))
        a = _app(qtbot, fake)
        a.set_slot_layout(2)
        a.activate_slot(a.slots[1])
        page = a.pacs_page
        item = page.group_item("MR").child(0)
        page.results.itemActivated.emit(item, 0)       # Enter, or a double-click
        assert a.slot_layout == 2 and a.active_slot is a.slots[1]
        assert pydicom.dcmread(a.slots[1].document.path).StudyInstanceUID == "2"
        assert a.slots[0].document.path is None

        a.set_pacs_shown(True)
        page.group_button("CT").click()
        assert pydicom.dcmread(a.slots[1].document.path).StudyInstanceUID == "1"
        assert len(list(_studies(a))) == 2


def test_TC_POPEN_05_a_failed_retrieve_opens_nothing(qtbot, qmb):
    """AC-064-4: a study that cannot be retrieved is said, and nothing opens."""
    calls = qmb()
    with FakeDicomWeb() as fake:
        _add(fake, "1", ("CT",))
        _add(fake, "2", ("CT",), images=(1, 1))
        fake.fail_series["2.2"] = 503
        a = _app(qtbot, fake)
        a.pacs_page.group_button("CT").click()
        assert a.pacs_shown                             # still on the PACS page
        assert all(slot.document.path is None for slot in a.slots)
        assert [c[0] for c in calls] == ["warning"]
        assert "could not be retrieved" in calls[0][1][2] and "503" in calls[0][1][2]
        assert list(_studies(a)) == []     # both deleted


def test_TC_POPEN_06_at_most_four_open(qtbot):
    """AC-064-3: a group of more than four opens its first four."""
    with FakeDicomWeb() as fake:
        for uid in "123456":
            _add(fake, uid, ("CT",), images=(1,))
        a = _app(qtbot, fake)
        assert a.pacs_page.group_button("CT").text() == "Open first 4 in grid"
        a.pacs_page.group_button("CT").click()
        assert a.slot_layout == 4
        assert [pydicom.dcmread(s.document.path).StudyInstanceUID for s in a.slots[:4]] \
            == ["1", "2", "3", "4"]
        assert sorted(set(fake.retrieved)) == ["1.1", "2.1", "3.1", "4.1"]


def test_TC_POPEN_07_cancel_while_retrieving(qtbot, qmb):
    """AC-064-4, AC-064-5: progress is shown; Cancel stops between series and
    opens nothing, with nothing kept."""
    calls = qmb()
    with FakeDicomWeb() as fake:
        _add(fake, "1", ("CT",), images=(2, 2, 2))
        a = _app(qtbot, fake)
        fake.delay_s = 0.3
        seen = {}

        def cancel():
            dialog = a.findChild(QProgressDialog)
            seen["label"] = dialog.labelText()
            seen["modal"] = dialog.windowModality()
            dialog.findChild(QPushButton).click()
            seen["after"] = (dialog.isVisible(), dialog.labelText())
        QTimer.singleShot(450, cancel)
        assert not a.open_pacs_studies(a.pacs_page.group_studies(a.pacs_page.group_item("CT")))
        assert seen["label"].startswith("Retrieving the study: ")
        assert seen["modal"] == Qt.WindowModality.WindowModal
        assert seen["after"] == (True, "Cancelling…")      # held until it has stopped
        assert len(fake.retrieved) < 3 and calls == []
        assert a.pacs_shown and a.slots[0].document.path is None
        assert list(_studies(a)) == []


# ── TC-POPEN-08 ──────────────────────────────────────────────────────────────

def test_TC_POPEN_08_a_series_streams_to_disk(tmp_path, monkeypatch):
    """AC-064-7: a series is written as it arrives; memory holds a chunk,
    never the series."""
    from dicomviewer.pacs import dicomweb
    big = 4 * 1024 * 1024
    with FakeDicomWeb() as fake:
        _add(fake, "9", ("CT",), images=(1,))
        small = fake.instances["9"]["9.1"][0]
        # Six images of 4 MB: a 24 MB series.
        fake.instances["9"]["9.1"] = [small + bytes(big) for _ in range(6)]
        readers = []
        real = dicomweb.MultipartReader

        class Watched(real):
            def __init__(self, *args):
                super().__init__(*args)
                readers.append(self)
        monkeypatch.setattr(dicomweb, "MultipartReader", Watched)

        import tracemalloc
        tracemalloc.start()
        try:
            files = retrieve_study(DicomWebClient(fake.url), "9", tmp_path)
            _current, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        assert len(files) == 6 and all(os.path.getsize(f) == len(small) + big for f in files)
        assert readers[0].max_buffered <= dicomweb.CHUNK_SIZE + 128
        assert peak < big                   # less than one image, let alone six

    reader = real('multipart/related; boundary=b1')
    body = b"--b1\r\n\r\n" + b"x" * 1000 + b"\r\n--b1--"
    events = [e for i in range(0, len(body), 7) for e in reader.feed(body[i:i + 7])]
    reader.close()
    assert b"".join(v for k, v in events if k == "data") == b"x" * 1000
    assert reader.max_buffered < 40
    cut = real('multipart/related; boundary=b1')
    cut.feed(b"--b1\r\n\r\nxx")
    with pytest.raises(DicomWebError, match="cut short"):
        cut.close()


# ── TC-POPEN-09 ──────────────────────────────────────────────────────────────

def test_TC_POPEN_09_cancel_acts_within_a_series(tmp_path, qtbot, qmb):
    """AC-064-5: Cancel is heeded between chunks, not only between series."""
    with FakeDicomWeb() as fake:
        _add(fake, "9", ("CT",), images=(1,))
        small = fake.instances["9"]["9.1"][0]
        fake.instances["9"]["9.1"] = [small + bytes(1024 * 1024) for _ in range(5)]
        asked = []

        def cancelled():
            asked.append(1)
            return len(asked) > 3           # a few chunks into the first image
        landed = []
        folder = tmp_path / "x"
        folder.mkdir()
        with pytest.raises(RetrieveCancelled):
            retrieve_study(DicomWebClient(fake.url), "9", folder,
                           lambda d, t: landed.append(d), cancelled)
        assert landed == [0]                # not one whole image
        assert not folder.exists()

        # In the window: Cancel during one long series stops it in good time.
        calls = qmb()
        fake.instances["9"]["9.1"] = [small] * 20
        fake.part_delay_s = 0.1             # two seconds for the series
        a = _app(qtbot, fake)
        timing = {}

        def cancel():
            timing["at"] = time.monotonic()
            a.findChild(QProgressDialog).findChild(QPushButton).click()
        QTimer.singleShot(400, cancel)
        assert not a.open_pacs_studies(a.pacs_page.group_studies(a.pacs_page.group_item("CT")))
        assert time.monotonic() - timing["at"] < 1.0
        assert calls == [] and _studies(a) == []


# ── TC-POPEN-10 ──────────────────────────────────────────────────────────────

def test_TC_POPEN_10_folders_left_behind_are_removed(tmp_path, monkeypatch):
    """AC-064-6: what a crashed viewer left goes; a living window's stays."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    living = RetrievedStudies()
    living.new_folder("2026-10-20-CT")              # holds its lock
    crashed = tmp_path / (FOLDER_PREFIX + "crashed")
    (crashed / "01-2026-10-20-CT").mkdir(parents=True)
    (crashed / LOCK_NAME).touch()                   # its lock, no longer held
    old = tmp_path / (FOLDER_PREFIX + "nolock")
    old.mkdir()
    os.utime(old, (time.time() - 3600, time.time() - 3600))
    young = tmp_path / (FOLDER_PREFIX + "starting")
    young.mkdir()                                   # may be a window starting up
    other = tmp_path / "someone-elses"
    other.mkdir()

    removed = remove_stale_folders(str(tmp_path))
    assert sorted(p.name for p in removed) == sorted([crashed.name, old.name])
    assert living.root.exists() and young.exists() and other.exists()
    living.discard()


def test_TC_POPEN_10b_a_new_window_clears_what_was_left(qtbot, tmp_path, monkeypatch):
    """AC-064-6: the clean-up runs as a window starts, off the UI thread."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    left = tmp_path / (FOLDER_PREFIX + "left")
    left.mkdir()
    (left / LOCK_NAME).touch()
    a = DicomViewerApp()
    qtbot.addWidget(a)
    qtbot.waitUntil(lambda: not left.exists(), timeout=3000)
