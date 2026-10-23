"""SRS-048 — the app shell: title bar, activity rail, status bar (Integration).

TC-SHELLR-01 .. TC-SHELLR-06. Isolated QSettings scope (``iso_settings``).
"""

from __future__ import annotations

import sys

import pytest

from dicomviewer.app.window import DicomViewerApp
from dicomviewer.ui import theme as themes
from factory import ds_min

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")


def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1300, 760)
    a.show()
    return a


def _open(app, qtbot, tmp_path, ds, name="a.dcm"):
    path = tmp_path / name
    ds.save_as(str(path), enforce_file_format=False)
    app.load_file(str(path))
    qtbot.waitUntil(lambda: not app._loading, timeout=5000)
    return path


def _geometry(widget):
    return (widget.mapTo(widget.window(), widget.rect().topLeft()), widget.size())


# ── TC-SHELLR-01 ─────────────────────────────────────────────────────────────

def test_TC_SHELLR_01_title_bar_holds_menus(qtbot):
    """AC-048-1."""
    a = _app(qtbot)
    bar = a.title_bar
    assert bar.height() == 36 == themes.TITLE_BAR_HEIGHT
    assert bar.width() == a.centralWidget().width()
    assert bar.mapTo(a, bar.rect().topLeft()).y() == (
        a.centralWidget().mapTo(a, a.centralWidget().rect().topLeft()).y())
    assert [act.text() for act in a.menuBar().actions()] == [
        "&File"] + (["&Edit"] if a.editing_enabled else []) + ["&View", "&Help"]
    if sys.platform != "darwin":
        assert a.menuBar().parent() is not None
        assert bar.isAncestorOf(a.menuBar())
        left = a.menuBar().mapTo(a, a.menuBar().rect().topLeft()).x()
        assert left < 40


# ── TC-SHELLR-02 ─────────────────────────────────────────────────────────────

def test_TC_SHELLR_02_activity_rail(qtbot):
    """AC-048-2."""
    a = _app(qtbot)
    rail = a.activity_rail
    assert rail.width() == 48 == themes.ACTIVITY_RAIL_WIDTH
    assert rail.mapTo(a, rail.rect().topLeft()).x() == 0
    assert rail.mapTo(a, rail.rect().topLeft()).y() == a.title_bar.height()
    assert rail.height() == a.centralWidget().height() - a.title_bar.height()
    assert rail.objectName() == themes.ACTIVITY_RAIL
    for theme in themes.THEMES.values():
        assert f"background: {theme['rail-bg']}" in themes.stylesheet_for(theme)


# ── TC-SHELLR-03 ─────────────────────────────────────────────────────────────

def test_TC_SHELLR_03_status_bar_height_no_grip(qtbot):
    """AC-048-3."""
    a = _app(qtbot)
    assert a.status_bar.height() == 24 == themes.STATUS_BAR_HEIGHT
    assert not a.status_bar.isSizeGripEnabled()
    bottom = a.status_bar.mapTo(a, a.status_bar.rect().bottomLeft()).y() + 1
    assert bottom == a.height()


# ── TC-SHELLR-04 ─────────────────────────────────────────────────────────────

def test_TC_SHELLR_04_workspace_between_regions(qtbot, tmp_path):
    """AC-048-4: the viewer works as before inside the frame."""
    a = _app(qtbot)
    _open(a, qtbot, tmp_path, ds_min())
    ws = a._splitter
    left = ws.mapTo(a, ws.rect().topLeft()).x()
    assert left == a.activity_rail.width()
    assert ws.mapTo(a, ws.rect().topLeft()).y() >= a.title_bar.height()
    assert ws.mapTo(a, ws.rect().bottomRight()).y() < a.status_bar.y()
    assert a.tag_tree.topLevelItemCount() > 0
    assert a.header_strip.isVisible()


# ── TC-SHELLR-05 ─────────────────────────────────────────────────────────────

def test_TC_SHELLR_05_regions_stay_put_on_open(qtbot, tmp_path):
    """AC-048-5."""
    a = _app(qtbot)
    regions = (a.title_bar, a.activity_rail, a.status_bar)
    before = [_geometry(r) for r in regions]
    _open(a, qtbot, tmp_path, ds_min(), "a.dcm")
    assert [_geometry(r) for r in regions] == before
    _open(a, qtbot, tmp_path, ds_min(), "b.dcm")
    assert [_geometry(r) for r in regions] == before


# ── TC-SHELLR-06 ─────────────────────────────────────────────────────────────

def test_TC_SHELLR_06_modality_in_status_bar(qtbot, tmp_path):
    """AC-048-6."""
    a = _app(qtbot)
    assert a.modality_label.text() == ""

    ds = ds_min()
    ds.Modality = "CT"
    _open(a, qtbot, tmp_path, ds, "ct.dcm")
    assert a.modality_label.text() == "CT"
    assert a.status_label.text().startswith(str(tmp_path / "ct.dcm"))

    # An edit to Modality is followed.
    a._dataset.Modality = "MR"
    a._mark_modified(a.tag_tree, a._dataset["Modality"])
    assert a.modality_label.text() == "MR"

    ds2 = ds_min()
    if "Modality" in ds2:
        del ds2["Modality"]
    _open(a, qtbot, tmp_path, ds2, "none.dcm")
    assert a.modality_label.text() == ""
