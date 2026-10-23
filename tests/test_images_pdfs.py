"""SRS-068: ordinary images and PDFs beside the scans (redesign step 24).

The files are written to a temporary folder: PNG and JPEG by Qt, PDFs by
the factory's minimal writer, DICOM by the factory.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from factory import _minimal_pdf, ds_monochrome2
from PySide6.QtGui import QColor, QImage

from dicomviewer.app.window import DicomViewerApp
from dicomviewer.core.paths import DICOM, IMAGE, PDF, file_kind, is_browsable
from dicomviewer.render.plain import prepare_plain_file, read_image, type_label
from dicomviewer.render.thumbnail import thumbnail_for_path
from dicomviewer.ui.image_panel import PAN, SCROLL, WINDOW, ZOOM
from dicomviewer.ui.tool_rail import NOT_HERE

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")


def _png(path: Path, w=40, h=20, color="red", alpha=False) -> str:
    image = QImage(w, h, QImage.Format.Format_ARGB32 if alpha else QImage.Format.Format_RGB32)
    image.fill(QColor(0, 0, 0, 0) if alpha else QColor(color))
    image.save(str(path))
    return str(path)


def _folder(tmp_path) -> dict[str, str]:
    """A study folder with a scan, a photo, a picture and a two-page report."""
    files = {}
    ds = ds_monochrome2()
    ds.save_as(tmp_path / "01-scan.dcm", enforce_file_format=True)
    files["dcm"] = str(tmp_path / "01-scan.dcm")
    files["png"] = _png(tmp_path / "02-picture.png")
    files["jpg"] = _png(tmp_path / "03-photo.JPG", 30, 60, "blue")
    (tmp_path / "04-report.pdf").write_bytes(_minimal_pdf(pages=2))
    files["pdf"] = str(tmp_path / "04-report.pdf")
    (tmp_path / "05-notes.txt").write_text("not listed")
    return files


def _window(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1400, 800)
    a.show()
    qtbot.waitExposed(a)
    return a


# ── TC-PLAIN-01 ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("name,kind", [
    ("a.png", IMAGE), ("a.JPEG", IMAGE), ("a.jpg", IMAGE), ("a.tif", IMAGE),
    ("a.webp", IMAGE), ("a.Pdf", PDF), ("a.dcm", DICOM), ("IM0001", DICOM)])
def test_TC_PLAIN_01_images_and_pdfs_are_listed(name, kind):
    """AC-068-1: images and PDFs are listed beside DICOM files, by extension."""
    assert is_browsable(name) and file_kind(name) == kind
    assert not is_browsable("notes.txt")


def test_TC_PLAIN_01b_what_a_file_is_called():
    assert type_label("x.png") == "PNG image"
    assert type_label("x.jpg") == "JPEG image"
    assert type_label("x.tif") == "TIFF image"
    assert type_label("x.pdf", 1) == "PDF document, 1 page"
    assert type_label("x.pdf", 3) == "PDF document, 3 pages"


# ── TC-PLAIN-02 ──────────────────────────────────────────────────────────────

def test_TC_PLAIN_02_the_strip_previews_them(qtbot, tmp_path):
    """AC-068-1: the strip has a square preview for each; a PDF's is its first page."""
    files = _folder(tmp_path)
    a = _window(qtbot)
    a.load_file(files["dcm"])
    assert [Path(p).name for p in a.file_strip.paths] == [
        "01-scan.dcm", "02-picture.png", "03-photo.JPG", "04-report.pdf"]
    png = thumbnail_for_path(files["png"], 64)
    assert png is not None and png.pixelColor(64, 64) == QColor("red")
    assert png.pixelColor(64, 4) == QColor("black")         # letterboxed, as a scan is
    pdf = thumbnail_for_path(files["pdf"], 64)
    assert pdf is not None and pdf.pixelColor(64, 64) == QColor("white")    # a page
    (tmp_path / "bad.png").write_bytes(b"not a png")
    assert thumbnail_for_path(str(tmp_path / "bad.png"), 64) is None        # marked


# ── TC-PLAIN-03 ──────────────────────────────────────────────────────────────

def test_TC_PLAIN_03_an_image_opens_like_a_scan(qtbot, tmp_path):
    """AC-068-2: an image fills the slot with no window/level, tags, header,
    sector analysis or Save; the status bar and slot header say what it is."""
    files = _folder(tmp_path)
    a = _window(qtbot)
    a.load_file(files["dcm"])
    assert a.tag_tree.topLevelItemCount() > 1
    a.load_file(files["png"])
    panel = a.image_panel
    assert panel.frame_count() == 1 and not panel.windowable
    assert not panel._wl_widget.isVisible()
    assert a.document.dataset is None and a.document.kind == "image"
    assert a.tag_tree.topLevelItem(0).text(0) == "A PNG image has no DICOM tags."
    assert not a._right_tabs.isTabVisible(1)                # no sector analysis
    assert not a.save_action.isEnabled() and not a.save_as_action.isEnabled()
    assert a.export_frame_action.isEnabled()                # as a PNG, still
    assert a.status_label.text().endswith("|   PNG image")
    assert a.active_slot.header.series == "PNG image"
    assert a.source_label.text() == "Local file"
    assert a.windowTitle().startswith("02-picture.png")
    assert a.nav_label.text() == "2 / 4"

    a._navigate(1)                                          # on to the photo
    assert a.document.path == str(Path(files["jpg"]).resolve())
    assert np.asarray(panel._raw_frames[0]).shape == (60, 30, 3)
    a._navigate(-2)                                         # back to the scan
    assert a.document.kind == "dicom" and panel.windowable
    assert not a._right_tabs.isTabVisible(1)                # no Topcon sector data (SRS-082)


def test_TC_PLAIN_03b_transparency_and_failures(qtbot, tmp_path, qmb):
    """AC-068-2: a transparent image shows on white; one that cannot be read
    is reported as a DICOM file that cannot be read is."""
    clear = read_image(_png(tmp_path / "clear.png", alpha=True))
    assert clear[0, 0].tolist() == [255, 255, 255]
    calls = qmb()
    a = _window(qtbot)
    (tmp_path / "bad.png").write_bytes(b"not a png")
    assert a.load_file(str(tmp_path / "bad.png")) == "failed"
    assert calls and calls[0][0] == "critical"
    (tmp_path / "bad.pdf").write_bytes(b"plain text")
    with pytest.raises(ValueError, match="not a PDF"):
        prepare_plain_file(str(tmp_path / "bad.pdf"))


# ── TC-PLAIN-04 ──────────────────────────────────────────────────────────────

def test_TC_PLAIN_04_a_pdf_opens_page_by_page(qtbot, tmp_path):
    """AC-068-2: a PDF shows its pages as frames, with no window/level."""
    files = _folder(tmp_path)
    a = _window(qtbot)
    a.load_file(files["pdf"])
    panel = a.image_panel
    assert panel.frame_count() == 2 and not panel.windowable
    assert a.document.label == "PDF document, 2 pages"
    assert a.tag_tree.topLevelItem(0).text(0) == "A PDF document has no DICOM tags."
    assert not a.export_pdf_action.isEnabled()              # it is already a PDF
    assert panel._frame_label.text() == "Page 1 / 2"


# ── TC-PLAIN-05 ──────────────────────────────────────────────────────────────

def test_TC_PLAIN_05_the_tool_rail_offers_what_applies(qtbot, tmp_path):
    """AC-068-3: window/level only for a greyscale image; scroll only for
    more than one frame or page; everything with no file open."""
    files = _folder(tmp_path)
    a = _window(qtbot)
    rail = a.tool_rail.tool_actions
    assert rail[WINDOW].isEnabled() and rail[SCROLL].isEnabled()
    a.load_file(files["png"])
    assert not rail[WINDOW].isEnabled() and not rail[SCROLL].isEnabled()
    assert rail[WINDOW].toolTip().endswith(NOT_HERE)
    a.load_file(files["pdf"])
    assert not rail[WINDOW].isEnabled() and rail[SCROLL].isEnabled()
    a.load_file(files["dcm"])
    assert rail[WINDOW].isEnabled() and not rail[SCROLL].isEnabled()
    assert not rail[WINDOW].toolTip().endswith(NOT_HERE)

    # The tool in force is never greyed out: Pan stands in for it, and the
    # tool chosen comes back once it applies again.
    rail[WINDOW].trigger()
    a.load_file(files["png"])
    assert a.tool_rail.tool == PAN and a.image_panel._tool == PAN
    a.load_file(files["dcm"])
    assert a.tool_rail.tool == WINDOW and a.image_panel._tool == WINDOW
    a.load_file(files["pdf"])
    rail[SCROLL].trigger()
    a.load_file(files["dcm"])                               # one frame
    assert a.tool_rail.tool == PAN and a.image_panel._tool == PAN
    a.load_file(files["pdf"])
    assert a.tool_rail.tool == SCROLL
    rail[ZOOM].trigger()                                    # chosen while it applies
    a.load_file(files["png"])
    assert a.tool_rail.tool == ZOOM
    a.load_file(files["dcm"])

    a.set_slot_layout(2)                                    # follows the active slot
    a.activate_slot(a.slots[1])
    a.load_file(files["png"])
    assert not rail[WINDOW].isEnabled()
    a.activate_slot(a.slots[0])
    assert rail[WINDOW].isEnabled()
    a._close_file()
    assert rail[WINDOW].isEnabled() and rail[SCROLL].isEnabled()
    for action in a.tool_rail.command_actions.values():     # each applies to all
        assert action.isEnabled()


# ── TC-PLAIN-06 ──────────────────────────────────────────────────────────────

def test_TC_PLAIN_06_a_preset_kept_back_says_so(qtbot, tmp_path, qmb):
    """SRS-067 (review note): a preset applied only in part says so."""
    from PySide6.QtWidgets import QMessageBox

    from dicomviewer.core.presets import PRESETS_SETTING, LayoutPreset, presets_to_json
    files = _folder(tmp_path)
    a = _window(qtbot)
    a.settings.setValue(PRESETS_SETTING, presets_to_json([
        LayoutPreset("Two", 2, ("Perfusion", "MR"))]))
    a.load_file(files["dcm"])
    a._mark_modified()                                      # slot A has edits
    qmb(QMessageBox.StandardButton.Cancel)                  # and keeps them
    a.apply_layout_preset("Two")
    assert "only in part: slot A kept its unsaved changes" in a.status_bar.currentMessage()
    assert a.slots[0].document.path == str(Path(files["dcm"]).resolve())
