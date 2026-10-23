"""SRS-079 — study and series grouping in the explorer (design D6).

TC-STUDY-01 .. TC-STUDY-11. Unit cases drive :mod:`dicomviewer.core.study_index`;
the window cases drive the explorer's Studies view, the file strip and the
slots over a real main window, on files written to a temporary folder. The
design is ``aidocs/design/improvements/D6-study-series-grouping.md``.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import pydicom
import pytest
from PySide6.QtWidgets import QApplication

from dicomviewer.app import settings_store as ss
from dicomviewer.app.window import DicomViewerApp
from dicomviewer.core import study_index as si
from dicomviewer.core.presets import LayoutPreset, presets_to_json
from dicomviewer.core.study_index import (
    OTHER_FILE, UNREADABLE, FileHeader, HeaderIndex, group, read_header, scan_folder,
)
from dicomviewer.ui.explorer import FOLDERS, STUDIES
from dicomviewer.ui.study_browser import KIND_PREFIX, OTHERS, WARNING_PREFIX
from dicomviewer.ui.study_browser import UNREADABLE as UNREADABLE_ROW
from factory import ds_monochrome2

pytestmark = pytest.mark.usefixtures("qapp")


def _write(path: Path, patient=("S-1", "Doe^Jane"), study=("1.1", "20261001", "CT Chest"),
           series=("1.1.1", 1, "Axial", "CT"), instance=1):
    path.parent.mkdir(parents=True, exist_ok=True)
    ds = ds_monochrome2()
    ds.PatientID, ds.PatientName = patient
    ds.StudyInstanceUID, ds.StudyDate, ds.StudyDescription = study
    ds.SeriesInstanceUID, ds.SeriesNumber, ds.SeriesDescription, ds.Modality = series
    ds.InstanceNumber = instance
    ds.save_as(str(path), enforce_file_format=True)
    return str(path)


def _sample(root: Path) -> dict:
    """Two patients, three studies; series in subfolders, written out of order."""
    files = {}
    jane = ("S-1", "Doe^Jane")
    for i in (3, 1, 2):
        files.setdefault("ax", []).append(_write(
            root / "jane" / "ct" / f"ax{i}.dcm", jane, series=("1.1.2", 2, "AX T2", "MR"),
            instance=i))
    files["loc"] = [_write(root / "jane" / "ct" / "loc.dcm", jane,
                           series=("1.1.1", 1, "Localizer", "MR"))]
    files["dwi"] = [_write(root / "jane" / "dwi" / "d.dcm", jane,
                           series=("1.1.3", 3, "DWI b1000", "MR"))]
    files["old"] = [_write(root / "jane" / "old.dcm", jane,
                           study=("1.0", "20190101", ""), series=("1.0.1", 1, "", "CR"))]
    files["bob"] = [_write(root / "bob.dcm", ("S-2", "Adams^Bob"),
                           study=("2.1", "", "Knee"), series=("2.1.1", None, "Sag", "MR"))]
    (root / "photo.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (root / "broken.dcm").write_bytes(b"not a DICOM file at all")
    (root / ".hidden.dcm").write_bytes(b"")
    return files


# ── TC-STUDY-01 ──────────────────────────────────────────────────────────────

def test_TC_STUDY_01_grouping_and_order():
    """AC-2: by patient (ID, then name), study (newest first) and series (by
    number), files in instance order; missing values are named; scan types
    only when a study has more than one."""
    def h(path, **kw):
        return FileHeader(path, 1, 1, **kw)

    headers = [
        h("/z/b2", patient_id="P2", patient_name="Zed", study_uid="s2", study_date="20250101",
          series_uid="r2", series_number=2, series_description="T2 AX", modality="MR",
          instance_number=2),
        h("/z/b1", patient_id="P2", patient_name="Zed", study_uid="s2", study_date="20250101",
          series_uid="r2", series_number=2, series_description="T2 AX", modality="MR",
          instance_number=1),
        h("/z/c", patient_id="P2", patient_name="Zed", study_uid="s3", study_date="20261001",
          series_uid="r3", series_number=None, modality="CT"),
        h("/z/a", patient_id="P1", patient_name="Adams", study_uid="s1",
          series_uid="r1", series_number=1, series_description="DWI", modality="MR"),
        h("/z/a2", patient_id="P1", patient_name="Adams", study_uid="s1",
          series_uid="r0", series_number=7, series_description="T1 MPRAGE", modality="MR"),
        h("/z/n", patient_id="", patient_name="Nobody", study_uid="s4", series_uid="r4"),
    ]
    grouping = group(headers)
    assert [p.label for p in grouping.patients] == ["Adams · P1", "Nobody", "Zed · P2"]
    zed = grouping.patients[2]
    assert [s.date for s in zed.studies] == ["20261001", "20250101"]   # newest first
    assert zed.studies[1].series[0].files == ("/z/b1", "/z/b2")       # instance order
    assert zed.studies[0].label == "2026-10-01 · (no description)"
    assert zed.studies[0].series[0].label == "(no description)"
    assert zed.studies[1].series[0].label == "2 · T2 AX"
    assert zed.studies[1].detail == "MR · 1 series"
    adams = grouping.patients[0].studies[0]
    assert adams.label == "(no date) · (no description)"
    assert [s.number for s in adams.series] == [1, 7]
    assert [kind for kind, _ in adams.kinds()] == ["Diffusion", "T1"]
    assert len(zed.studies[1].kinds()) == 1
    assert grouping.summary() == "3 patients, 4 studies"
    assert grouping.series_of("/z/b2") is zed.studies[1].series[0]
    assert grouping.find(zed.key) is zed


# ── TC-STUDY-02 ──────────────────────────────────────────────────────────────

def test_TC_STUDY_02_headers_only_subfolders_and_files_not_grouped(tmp_path, monkeypatch):
    """AC-2, AC-6: every file under the folder, subfolders included, is read
    without its pixel data; images and PDFs, and unreadable files, are kept
    apart; a patient ID with two names is flagged."""
    files = _sample(tmp_path)
    _write(tmp_path / "jane" / "renamed.dcm", ("S-1", "Doe^J"), series=("1.1.9", 9, "Ax", "MR"))
    asked = []
    real = pydicom.dcmread

    def spy(path, *args, **kwargs):
        asked.append(kwargs.get("stop_before_pixels"))
        return real(path, *args, **kwargs)

    monkeypatch.setattr(si.pydicom, "dcmread", spy)
    headers = scan_folder(str(tmp_path), HeaderIndex())
    assert asked and all(asked)                          # never the pixel data
    grouping = group(headers)
    assert grouping.others == (str(tmp_path / "photo.png"),)
    assert grouping.unreadable == (str(tmp_path / "broken.dcm"),)
    assert not any(".hidden" in h.path for h in headers)
    jane = next(p for p in grouping.patients if p.patient_id == "S-1")
    assert jane.warning == "S-1 has 2 patient names"
    study = grouping.study_with_uid("1.1")
    assert [s.uid for s in study.series] == ["1.1.1", "1.1.2", "1.1.3", "1.1.9"]
    assert study.series[1].files == tuple(sorted(files["ax"], key=lambda p: p[-5]))
    assert read_header(str(tmp_path / "photo.png")).kind == OTHER_FILE
    assert read_header(str(tmp_path / "broken.dcm")).kind == UNREADABLE


# ── TC-STUDY-03 ──────────────────────────────────────────────────────────────

def test_TC_STUDY_03_only_changed_files_are_read_again(tmp_path, monkeypatch):
    """AC-3: a second scan reads only the files that changed or are new;
    a cancelled scan returns what it read."""
    _sample(tmp_path)
    index = HeaderIndex()
    first = scan_folder(str(tmp_path), index)
    index.update(first)
    read = []
    real = si.read_header
    monkeypatch.setattr(si, "read_header", lambda path, *a: read.append(path) or real(path, *a))
    assert len(scan_folder(str(tmp_path), index)) == len(first) and read == []
    changed = _write(tmp_path / "bob.dcm", ("S-2", "Adams^Bob"), series=("2.1.1", 4, "Sag", "MR"))
    os.utime(changed, ns=(time.time_ns(), time.time_ns() + 10**9))
    added = _write(tmp_path / "new" / "n.dcm")
    again = scan_folder(str(tmp_path), index)
    assert sorted(read) == sorted([changed, added]) and len(again) == len(first) + 1
    read.clear()
    partial = scan_folder(str(tmp_path), HeaderIndex(), cancelled=lambda: len(read) > 2)
    assert len(partial) == 3 < len(again)


def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1400, 900)
    a.show()
    qtbot.waitExposed(a)
    return a


def _studies(a, qtbot, folder):
    """Open the explorer on *folder* in Studies, and wait for the scan."""
    a.explorer.set_root(str(folder))
    a.set_explorer_view(STUDIES)
    qtbot.waitUntil(lambda: not a.explorer.studies.scanning, timeout=10000)
    QApplication.processEvents()
    return a.explorer.studies


def _key(browser, uid):
    found = next(s for p in browser.grouping.patients for st in p.studies
                 for s in (st, *st.series) if s.uid == uid)
    return found.key


def _click(browser, key):
    item = browser.item_for_key(key)
    browser.tree.itemClicked.emit(item, 0)
    QApplication.processEvents()


def _wait_loaded(a, qtbot):
    qtbot.waitUntil(lambda: not a._loading, timeout=5000)
    QApplication.processEvents()


# ── TC-STUDY-04 ──────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
def test_TC_STUDY_04_heading_switches_views_and_remembers(qtbot, tmp_path):
    """AC-1: the heading's Folders and Studies, exactly one pressed, and View ›
    Explorer View, switch the explorer; the choice persists across restarts."""
    a = _app(qtbot)
    explorer = a.explorer
    head = explorer.head.layout()
    order = [head.itemAt(i).widget() for i in range(head.count()) if head.itemAt(i).widget()]
    assert order.index(explorer.view_buttons[STUDIES]) + 1 == order.index(explorer.refresh_button)
    assert explorer.view == FOLDERS and explorer.view_buttons[FOLDERS].isChecked()
    a.set_explorer_shown(True)
    explorer.view_buttons[STUDIES].click()
    assert explorer.view == STUDIES and not explorer.view_buttons[FOLDERS].isChecked()
    assert explorer.pages.currentWidget() is explorer.studies
    assert a.explorer_view_actions[STUDIES].isChecked()
    assert a.store.get(ss.EXPLORER_VIEW) == STUDIES
    a.explorer_view_actions[FOLDERS].trigger()
    assert explorer.view == FOLDERS and explorer.pages.currentWidget() is explorer.tree
    a.set_explorer_view(STUDIES)
    a.close()
    again = _app(qtbot)
    assert again.explorer.view == STUDIES and again.explorer_view_actions[STUDIES].isChecked()
    assert again.explorer.view_buttons[STUDIES].accessibleName() == "Studies"


# ── TC-STUDY-05 ──────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
def test_TC_STUDY_05_scan_off_the_ui_thread_with_progress_and_stop(qtbot, tmp_path, monkeypatch):
    """AC-3: the scan runs on its own thread with a progress block and Stop,
    showing what was found as it goes; Stop keeps what was read; the tree
    and summary show the grouping."""
    root = tmp_path / "SAMPLE-STUDIES"
    _sample(root)
    a = _app(qtbot)
    browser = _studies(a, qtbot, root)
    assert browser.summary.text() == "SAMPLE-STUDIES · 2 patients, 3 studies"
    assert browser.progress.isHidden() and browser.tree.isVisible()
    texts = [browser.tree.topLevelItem(i).text(0)
             for i in range(browser.tree.topLevelItemCount())]
    assert texts == ["Adams^Bob · S-2", "Doe^Jane · S-1", "Other files", "Not readable"]

    for n in range(40):
        _write(root / "more" / f"m{n}.dcm", ("S-3", "Slow^Sam"), study=("3.1", "", ""),
               series=("3.1.1", 1, "", "CT"), instance=n)
    real = si.read_header
    ui_thread = QApplication.instance().thread()
    threads = []

    def slow(path, *args):
        from PySide6.QtCore import QThread
        threads.append(QThread.currentThread() is not ui_thread)
        time.sleep(0.02)
        return real(path, *args)

    monkeypatch.setattr(si, "read_header", slow)
    browser.rescan()
    assert browser.scanning and browser.progress.isVisible()
    assert browser.stop_button.isVisible()
    qtbot.waitUntil(lambda: "Reading headers ·" in browser.progress_label.text(), timeout=5000)
    assert " of 49 files" in browser.progress_label.text()
    browser.stop_button.click()
    assert not browser.scanning and browser.progress.isHidden()
    seen = sum(len(s.files) for s in browser.grouping.studies)
    assert 0 < seen < 45 and all(threads)
    assert browser.tree.isVisible()


# ── TC-STUDY-06 ──────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
def test_TC_STUDY_06_series_and_study_narrow_the_strip(qtbot, tmp_path):
    """AC-4: a series fills the strip with its files in instance order, opens
    the first, and wears a chip whose × shows the folder again; the arrows
    stay in the series; a study shows one preview per series."""
    files = _sample(tmp_path)
    a = _app(qtbot)
    browser = _studies(a, qtbot, tmp_path)
    _click(browser, _key(browser, "1.1.2"))
    _wait_loaded(a, qtbot)
    ordered = [str(tmp_path / "jane" / "ct" / f"ax{i}.dcm") for i in (1, 2, 3)]
    assert a.file_strip.paths == ordered and a.current_file == ordered[0]
    strip = a.file_strip
    assert strip.scope_shown and strip.scope.title.text() == "AX T2"
    assert strip.scope.detail.text() == "Series 2 · 3 files"
    assert a.scope_label.text() == "Series 2" and a.scope_label.isVisible()
    assert a.nav_label.text() == "1 / 3"
    a._navigate(1)
    _wait_loaded(a, qtbot)
    assert a.current_file == ordered[1] and strip.scope_shown
    # Choosing it again keeps the file open: it is already in the series.
    _click(browser, _key(browser, "1.1.2"))
    assert a.current_file == ordered[1]

    strip.scope.close_button.click()
    QApplication.processEvents()
    assert not strip.scope_shown and not a.scope_label.isVisible()
    assert strip.paths == sorted(
        [str(p) for p in (tmp_path / "jane" / "ct").iterdir()],
        key=lambda p: os.path.basename(p))

    _click(browser, _key(browser, "1.1"))
    previews = strip.previews
    assert [p._name for p in previews] == ["Localizer", "AX T2", "DWI b1000"]
    assert strip.scope.title.text() == "CT Chest"
    assert strip.scope.detail.text() == "3 series · 5 files"
    assert a.current_file == ordered[1]                  # a study opens nothing
    assert files["loc"][0] in strip.paths


# ── TC-STUDY-07 ──────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
def test_TC_STUDY_07_open_in_slots_grid_and_show_in_folders(qtbot, tmp_path):
    """AC-5: a series opens in a chosen slot of the layout; a study or a scan
    type opens its series in a grid; Show in Folders selects its first file."""
    files = _sample(tmp_path)
    a = _app(qtbot)
    a.set_slot_layout(2)
    browser = _studies(a, qtbot, tmp_path)
    series_item = browser.item_for_key(_key(browser, "1.1.3"))
    menu = browser.menu_for(series_item)
    texts = [x.text() for x in menu.actions() if x.text()]
    assert texts == ["Open in Slot A", "Open in Slot B", "Show in Folders"]
    menu.actions()[1].trigger()
    _wait_loaded(a, qtbot)
    assert a.slots[1].document.path == files["dwi"][0] and a.active_slot is a.slots[1]

    study_item = browser.item_for_key(_key(browser, "1.1"))
    grid = browser.menu_for(study_item).actions()[0]
    assert grid.text() == "Open 3 Series in a Grid"
    grid.trigger()
    _wait_loaded(a, qtbot)
    assert a.slot_layout == 3
    assert [s.document.path for s in a.slots[:3]] == [
        files["loc"][0], str(tmp_path / "jane" / "ct" / "ax1.dcm"), files["dwi"][0]]
    assert a.file_strip.scope.title.text() == "CT Chest"
    # A scan type's row opens its own series.
    kind = next(i for i in browser._items() if i.data(0, 256).startswith(KIND_PREFIX)
                and i.text(0) == "T2")
    assert browser.menu_for(kind).actions()[0].text() == "Open the Series"

    show = browser.menu_for(browser.item_for_key(_key(browser, "1.1.2"))).actions()[-1]
    show.trigger()
    QApplication.processEvents()
    assert a.explorer.view == FOLDERS and not a.file_strip.scope_shown
    selected = a.explorer.tree.selectedItems()
    assert [i.text(0) for i in selected] == ["ax1.dcm"]


# ── TC-STUDY-08 ──────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
def test_TC_STUDY_08_other_and_unreadable_rows_and_the_name_warning(qtbot, tmp_path):
    """AC-6: Other files and Not readable are rows with counts that fill the
    strip; a patient ID with more than one name has a warning row."""
    _sample(tmp_path)
    _write(tmp_path / "x.dcm", ("S-1", "Doe^J"), series=("1.1.9", 9, "Ax", "MR"))
    a = _app(qtbot)
    browser = _studies(a, qtbot, tmp_path)
    others = browser.item_for_key(OTHERS)
    unreadable = browser.item_for_key(UNREADABLE_ROW)
    assert (others.text(0), others.text(1)) == ("Other files", "1")
    assert (unreadable.text(0), unreadable.text(1)) == ("Not readable", "1")
    _click(browser, OTHERS)
    assert a.file_strip.paths == [str(tmp_path / "photo.png")]
    assert a.file_strip.scope.title.text() == "Other files"
    _click(browser, UNREADABLE_ROW)
    assert a.file_strip.paths == [str(tmp_path / "broken.dcm")]
    jane = next(p for p in browser.grouping.patients if p.patient_id == "S-1")
    warning = browser.item_for_key(WARNING_PREFIX + jane.key)
    assert warning.text(0) == "S-1 has 2 patient names" and warning.parent().text(0) \
        .startswith("Doe^Jane")


# ── TC-STUDY-09 ──────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
def test_TC_STUDY_09_presets_apply_to_a_grouped_local_study(qtbot, tmp_path):
    """AC-5, SRS-067: a layout preset fills the slots from the study Studies
    grouped, its series in subfolders included, matched by scan type."""
    files = _sample(tmp_path)
    a = _app(qtbot)
    a.settings.setValue(ss.LAYOUT_PRESETS.key, presets_to_json([
        LayoutPreset("Neuro", 2, ("Diffusion", "T2"))]))
    browser = _studies(a, qtbot, tmp_path)
    _click(browser, _key(browser, "1.1.1"))              # the localizer, alone in ct/
    _wait_loaded(a, qtbot)
    assert a.apply_layout_preset("Neuro")
    assert a.slots[0].document.path == files["dwi"][0]   # in another subfolder
    assert a.slots[1].document.path == str(tmp_path / "jane" / "ct" / "ax1.dcm")
    assert a.file_strip.scope.title.text() == "CT Chest"


# ── TC-STUDY-10 ──────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
def test_TC_STUDY_10_what_keeps_and_what_ends_the_scope(qtbot, tmp_path, qfd):
    """AC-4: another slot made active keeps the scope; the Folders view, a
    file chosen in Folders and Open File show the whole folder again."""
    files = _sample(tmp_path)
    a = _app(qtbot)
    a.set_slot_layout(2)
    a.activate_slot(a.slots[1])
    a.load_file(files["bob"][0])
    _wait_loaded(a, qtbot)
    a.activate_slot(a.slots[0])
    browser = _studies(a, qtbot, tmp_path)
    _click(browser, _key(browser, "1.1.2"))
    _wait_loaded(a, qtbot)
    a.activate_slot(a.slots[1])                          # bob is not in the series
    assert a.file_strip.scope_shown and a.file_strip.current_index == -1
    a.activate_slot(a.slots[0])
    assert a.file_strip.current_index == 0
    a.set_explorer_view(FOLDERS)
    assert not a.file_strip.scope_shown
    a.set_explorer_view(STUDIES)
    _click(browser, _key(browser, "1.1.2"))
    a.explorer.file_requested.emit(files["dwi"][0])
    _wait_loaded(a, qtbot)
    assert not a.file_strip.scope_shown and a.file_strip.paths == files["dwi"]
    _click(browser, _key(browser, "1.1.2"))
    _wait_loaded(a, qtbot)
    assert a.file_strip.scope_shown
    qfd(files["old"][0])
    a.open_file_dialog()
    _wait_loaded(a, qtbot)
    assert not a.file_strip.scope_shown


# ── TC-STUDY-11 ──────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
def test_TC_STUDY_11_the_date_keeps_its_room_and_one_file_is_singular(qtbot, tmp_path):
    """AC-2, AC-4: in the narrow explorer a long right side gives way before
    the study's date does; a study of one file says "1 file"."""
    for n, modality in enumerate(("CT", "MR", "PT", "SR", "OT", "US", "NM")):
        _write(tmp_path / f"m{n}.dcm", study=("9.9", "20040825", "A long study description"),
               series=(f"9.9.{n}", n, f"S{n}", modality))
    _write(tmp_path / "one.dcm", ("S-5", "One^File"), study=("5.5", "20200101", "Single"),
           series=("5.5.1", 1, "Only", "CT"))
    a = _app(qtbot)
    a.resize(1100, 700)
    browser = _studies(a, qtbot, tmp_path)
    study = browser.item_for_key(_key(browser, "9.9"))
    tree = browser.tree
    room = tree.viewport().width()
    assert tree.header().sectionSize(1) <= int(room * 0.34)
    assert study.toolTip(1) == study.text(1) == "CT, MR, PT, SR, OT, US, NM · 7 series"
    name_rect = tree.visualItemRect(study)
    date_width = tree.fontMetrics().horizontalAdvance("2004-08-25 ·")
    assert tree.header().sectionSize(0) - (name_rect.left() + 40) > date_width
    _click(browser, _key(browser, "5.5"))
    assert a.file_strip.scope.detail.text() == "1 series · 1 file"
