"""Small robustness bugs from the code audit (P3 item 24), one case each.

TC-ROB-01 .. TC-ROB-08.
"""

from __future__ import annotations

import json
import os

import numpy as np
import pydicom
import pytest
from pydicom.dataelem import DataElement
from pydicom.dataset import Dataset
from PySide6.QtGui import QColor

from dicomviewer.app.window import DicomViewerApp
from dicomviewer.core import header
from dicomviewer.core.paths import natural_key
from dicomviewer.diagnostics import DEFAULT_LEVEL, Problem, resolve_level
from dicomviewer.sectors.detection import detect_rnfl
from dicomviewer.ui import problems_dialog as problemsmod
from dicomviewer.ui.image_panel import DicomImagePanel
from dicomviewer.ui.tag_tree import DicomTagTree
from factory import _apply_pixels, ds_min, rnfl_payload, rnfl_item, topcon_seq

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")


def _app(qtbot):
    app = DicomViewerApp()
    qtbot.addWidget(app)
    return app


def _dcm(path, ds=None):
    (ds or ds_min()).save_as(str(path), enforce_file_format=False)
    return str(path)


def _study(tmp_path):
    folder = tmp_path / "study"     # apart from the isolated settings file
    folder.mkdir()
    return folder


# ── TC-ROB-01 ────────────────────────────────────────────────────────────────

def test_TC_ROB_01_non_ascii_digits_do_not_crash_sorting_or_settings():
    """str.isdigit is true of "²", which int() refuses."""
    names = ["scan10", "a1²", "scan2", "²"]
    assert sorted(names, key=natural_key) == ["a1²", "scan2", "scan10", "²"]
    assert resolve_level("²") == (DEFAULT_LEVEL, "²")
    assert resolve_level("10") == (10, None)
    # A DA of eight "digits" one of which is "²" is shown as stored, not
    # cut into a date it is not.
    assert header._as_iso_date("2024010²") == "2024010²"
    assert header._as_iso_date("20240102") == "2024-01-02"


# ── TC-ROB-02 ────────────────────────────────────────────────────────────────

def test_TC_ROB_02_next_steps_past_a_file_that_cannot_be_read(qtbot, qmb, tmp_path, monkeypatch):
    folder = _study(tmp_path)
    a, b, c = (_dcm(folder / n) for n in ("a.dcm", "b.dcm", "c.dcm"))
    real = pydicom.dcmread

    def flaky(path, *args, **kwargs):
        if str(path).endswith("b.dcm"):
            raise OSError("unreadable")
        return real(path, *args, **kwargs)

    monkeypatch.setattr("dicomviewer.app.file_io.pydicom.dcmread", flaky)
    calls = qmb()
    app = _app(qtbot)
    app.load_file(a)
    app._navigate(+1)
    assert app.current_file == c                    # not stuck before b
    assert [x[1][1] for x in calls if x[0] == "critical"] == ["Error Reading File"]
    app._navigate(-1)
    assert app.current_file == a                    # and back past it


# ── TC-ROB-03 ────────────────────────────────────────────────────────────────

def test_TC_ROB_03_save_as_beside_the_original_updates_everything(qtbot, qfd, qmb, tmp_path):
    qmb()
    folder = _study(tmp_path)
    original = _dcm(folder / "a.dcm")
    app = _app(qtbot)
    app.load_file(original)
    context_before = dict(app._dataset_context)

    qfd(str(folder / "sub" / ".." / "copy.dcm"))     # an unnormalised spelling
    app.save_file_as()

    copy = str(folder / "copy.dcm")
    assert app.current_file == copy
    assert [os.path.basename(p) for p in app._folder_files] == ["a.dcm", "copy.dcm"]
    assert app._get_recent() == [copy, original]    # one entry each
    assert app._dataset_context["File"] != context_before["File"]


# ── TC-ROB-04 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("typed,stored", [("212,5", 212.5), ("212.5", 212.5), ("n/a", "n/a")])
def test_TC_ROB_04_sector_entry_follows_the_other_numeric_fields(qtbot, qid, qmb, typed, stored, tmp_path):
    qmb()
    app = _app(qtbot)
    app.load_file(_dcm(tmp_path / "s.dcm", topcon_seq(rnfl_item())))
    qid(typed, True)
    app._sector_panel._on_rnfl_sector_clicked(0)
    assert app._sector_panel._rnfl_widget.value(0) == stored


@pytest.mark.parametrize("typed", ["nan", "inf", "-inf"])
def test_TC_ROB_04b_sector_entry_refuses_what_is_not_a_thickness(qtbot, qid, qmb, typed, tmp_path):
    app = _app(qtbot)
    app.load_file(_dcm(tmp_path / "s.dcm", topcon_seq(rnfl_item())))
    before = app._sector_panel._rnfl_widget.value(0)
    calls = qmb()
    qid(typed, True)
    app._sector_panel._on_rnfl_sector_clicked(0)
    assert app._sector_panel._rnfl_widget.value(0) == before
    assert [x[1][1] for x in calls if x[0] == "warning"] == ["Invalid Value"]


# ── TC-ROB-05 ────────────────────────────────────────────────────────────────

def test_TC_ROB_05_rnfl_markers_read_as_bytes_are_still_recognised():
    """A private element read without its dictionary arrives as UN bytes."""
    item = Dataset()
    item.add(DataElement(0x3F931020, "UN", b"TSNIT\x00"))
    item.add(DataElement(0x3F931021, "UN", b"RNFL"))
    item.add(DataElement(0x3F931023, "LT", json.dumps(rnfl_payload())))
    found = detect_rnfl(topcon_seq(item))
    assert found is not None and found.item_index == 0


# ── TC-ROB-06 ────────────────────────────────────────────────────────────────

def test_TC_ROB_06_sixteen_bit_colour_is_scaled_not_cut_to_its_low_byte(qtbot):
    ds = ds_min()
    rgb = np.zeros((2, 2, 3), dtype=np.uint16)
    rgb[0, 0] = (65535, 0, 0)           # full red
    rgb[0, 1] = (32768, 32768, 32768)   # mid grey; the low byte of 32768 is 0
    rgb[1, 0] = (0, 256, 0)             # dark green; low byte 0, scaled 1
    _apply_pixels(ds, rgb, "RGB", bits=16, samples=3)
    panel = DicomImagePanel()
    qtbot.addWidget(panel)
    panel.load_dataset(ds)
    image = panel._pixmaps[0].toImage()
    assert QColor(image.pixel(0, 0)).getRgb()[:3] == (255, 0, 0)
    assert QColor(image.pixel(1, 0)).getRgb()[:3] == (128, 128, 128)
    assert QColor(image.pixel(0, 1)).getRgb()[:3] == (0, 1, 0)


# ── TC-ROB-07 ────────────────────────────────────────────────────────────────

def test_TC_ROB_07_the_filter_keeps_its_place_after_an_edit():
    ds = Dataset()
    ds.PatientName = "Doe^match"
    ds.StudyDescription = "match two"
    ds.SeriesDescription = "match three"
    tree = DicomTagTree()
    tree.populate(ds)
    tree.filter("match")
    tree.next_match()
    tree.next_match()
    assert tree.match_position == 2
    tree.reapply_filter()                   # as after editing a row
    assert tree.match_position == 2
    tree.next_match()
    assert tree.match_position == 3         # stepping continues from it


# ── TC-ROB-08 ────────────────────────────────────────────────────────────────

def test_TC_ROB_08_a_traceback_takes_one_line_in_recent_problems(qtbot, monkeypatch):
    message = "Unhandled error\nTraceback (most recent call last):\n  File \"x\", line 1"
    problem = Problem(when="12:00:00", level="ERROR", source="dicomviewer", message=message)
    monkeypatch.setattr(problemsmod, "recent_problems", lambda: [problem])
    dialog = problemsmod.ProblemsDialog()
    qtbot.addWidget(dialog)
    cell = dialog.table.item(0, 2)
    assert cell.text() == "Unhandled error"
    assert "Traceback" in cell.toolTip()
