"""SRS-077 — the pixel probe.

TC-PROBE-01 .. TC-PROBE-10. The panel cases read pixels back through
:meth:`DicomImagePanel.reading_at` and compare them with what the panel draws;
the window cases drive the status bar item. The design is
``aidocs/design/improvements/D4-pixel-probe-and-presets.md``.
"""

from __future__ import annotations

import numpy as np
import pytest
from pydicom.dataelem import DataElement
from pydicom.dataset import Dataset
from pydicom.sequence import Sequence
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QLabel

from dicomviewer.app import settings_store as ss
from dicomviewer.app.window import DicomViewerApp
from dicomviewer.render.probe import PixelReading
from dicomviewer.ui.image_panel import DicomImagePanel, prepare_image
from factory import _apply_pixels, ds_min, ds_monochrome2, ds_palette, ds_rgb, ds_ybr

pytestmark = pytest.mark.usefixtures("qapp")


# ── helpers ──────────────────────────────────────────────────────────────────

def _panel(qtbot, size=(400, 400)):
    p = DicomImagePanel()
    qtbot.addWidget(p)
    p.resize(*size)
    p.show()
    qtbot.waitExposed(p)
    return p


def _grey(image) -> np.ndarray:
    bits = image.constBits()
    rows = np.frombuffer(bytes(bits)[: image.sizeInBytes()], dtype=np.uint8)
    return rows.reshape(image.height(), image.bytesPerLine())[:, : image.width()]


def _ct(values, slope=1, intercept=-1024, modality="CT", photometric="MONOCHROME2"):
    ds = ds_min()
    ds.SOPClassUID = "1.2.840.10008.5.1.4.1.1.2"
    ds.Modality = modality
    _apply_pixels(ds, np.asarray(values, dtype=np.uint16), photometric)
    ds.RescaleSlope = slope
    ds.RescaleIntercept = intercept
    return ds


#: 64 distinct stored values, 0, 20, … 1260.
VALUES = (np.arange(64) * 20).reshape(8, 8)


def _centre_of(p: DicomImagePanel, x: int, y: int) -> QPointF:
    """The point on the pixel area at the middle of the block that
    :meth:`pixel_at` says is frame pixel (x, y)."""
    label = p._image_label
    for vy in range(label.height()):
        for vx in range(label.width()):
            point = QPointF(label.pos()) + QPointF(vx + 0.5, vy + 0.5)
            if p.pixel_at(point) == (x, y):
                first = (vx, vy)
                break
        else:
            continue
        break
    else:
        raise AssertionError(f"pixel {(x, y)} not on screen")
    # The middle of its block, as drawn.
    vx, vy = first
    xs = [v for v in range(vx, label.width())
          if p.pixel_at(QPointF(label.pos()) + QPointF(v + 0.5, vy + 0.5)) == (x, y)]
    ys = [v for v in range(vy, label.height())
          if p.pixel_at(QPointF(label.pos()) + QPointF(vx + 0.5, v + 0.5)) == (x, y)]
    return QPointF(label.pos()) + QPointF((xs[0] + xs[-1]) / 2 + 0.5, (ys[0] + ys[-1]) / 2 + 0.5)


def _move(widget, pos: QPointF):
    event = QMouseEvent(QEvent.Type.MouseMove, pos, widget.mapToGlobal(pos),
                        Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                        Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(widget, event)


# ── TC-PROBE-01 ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("turns,flip", [(0, False), (1, False), (2, True), (3, True)])
def test_TC_PROBE_01_pointer_maps_to_the_stored_pixel_however_viewed(qtbot, turns, flip):
    """AC-077-1: the column and row are the stored frame's, through rotation,
    flip and pan: at actual size nothing is resampled, so the grey drawn
    under the pointer must be the grey of the pixel the probe names."""
    rng = np.random.default_rng(7)
    ds = ds_min()
    ds.SOPClassUID = "1.2.840.10008.5.1.4.1.1.7"
    _apply_pixels(ds, rng.integers(0, 256, (500, 620), dtype=np.uint8), "MONOCHROME2", bits=8)
    ds.WindowCenter, ds.WindowWidth = 128, 256
    p = _panel(qtbot, size=(400, 400))
    p.load_dataset(ds)
    for _ in range(turns):
        p.rotate()
    if flip:
        p.flip()
    p.show_actual_size()
    p._drag_by(0, 0)
    p.set_tool("pan")
    p._drag_by(37, -21)                             # panned off the middle
    QApplication.processEvents()
    drawn = p._image_label.pixmap().toImage()
    frame = _grey(p.frame_image(0))
    label = p._image_label
    for _ in range(200):
        vx, vy = int(rng.integers(0, label.width())), int(rng.integers(0, label.height()))
        x, y = p.pixel_at(QPointF(label.pos()) + QPointF(vx + 0.5, vy + 0.5))
        assert drawn.pixelColor(vx, vy).red() == frame[y, x]


def test_TC_PROBE_01b_fitted_corners(qtbot):
    """AC-077-1: fitted, the top right of the drawn image is column 7, row 0;
    turned a quarter clockwise, it is column 0, row 0; off it, nothing."""
    p = _panel(qtbot)
    p.load_dataset(_ct(VALUES))
    label = p._image_label
    corner = QPointF(label.pos()) + QPointF(label.width() - 1, 1)
    assert p.pixel_at(corner) == (7, 0)
    p.rotate()
    assert p.pixel_at(corner) == (0, 0)
    assert p.pixel_at(QPointF(label.pos()) + QPointF(-2, 1)) is None


# ── TC-PROBE-02 ──────────────────────────────────────────────────────────────

def test_TC_PROBE_02_rescaled_ct_stored_hu_and_shown(qtbot):
    """AC-077-1, AC-077-2: Stored, HU and Shown, the last as the image is drawn."""
    p = _panel(qtbot)
    ds = _ct(VALUES)
    p.load_dataset(ds)
    shown = _grey(p.frame_image(0))
    for x, y in ((0, 0), (3, 4), (7, 7)):
        reading = p.reading_at(_centre_of(p, x, y))
        assert (reading.x, reading.y) == (x, y)
        assert reading.stored == VALUES[y, x]
        assert reading.rescale_label == "HU"
        assert reading.rescaled == VALUES[y, x] - 1024
        assert reading.shown == shown[y, x]
    assert reading.text().startswith("x 7  y 7  Stored 1260  HU 236  Shown")


def test_TC_PROBE_02b_fractional_slope_read_back_exactly(qtbot):
    """AC-077-2: a fractional slope, worked in float32, gives the stored value back."""
    p = _panel(qtbot)
    p.load_dataset(_ct(VALUES, slope=0.5, intercept=-10.25, modality="PT"))
    reading = p.reading_at(_centre_of(p, 5, 3))
    assert reading.stored == VALUES[3, 5]
    assert reading.rescaled == pytest.approx(VALUES[3, 5] * 0.5 - 10.25)
    assert reading.rescale_label == "Rescaled"


# ── TC-PROBE-03 ──────────────────────────────────────────────────────────────

def test_TC_PROBE_03_monochrome1_stored_is_the_files(qtbot):
    """AC-077-2: MONOCHROME1 is inverted for display; the probe still says the
    stored value, and the grey as drawn."""
    p = _panel(qtbot)
    ds = _ct(VALUES, photometric="MONOCHROME1")
    ds.WindowCenter, ds.WindowWidth = 0, 1000
    p.load_dataset(ds)
    shown = _grey(p.frame_image(0))
    for x, y in ((0, 0), (6, 2)):
        reading = p.reading_at(_centre_of(p, x, y))
        assert reading.stored == VALUES[y, x]
        assert reading.rescaled == VALUES[y, x] - 1024
        assert reading.shown == shown[y, x]
    # Bright is low on MONOCHROME1: the smallest value is drawn whitest.
    assert p.reading_at(_centre_of(p, 0, 0)).shown > p.reading_at(_centre_of(p, 7, 7)).shown


# ── TC-PROBE-04 ──────────────────────────────────────────────────────────────

def _lut_item(data, first=0, bits=8):
    item = Dataset()
    item.add(DataElement(0x00283002, "US", [len(data), first, bits]))
    item.add(DataElement(0x00283006, "US", [int(v) for v in data]))
    return item


@pytest.mark.parametrize("photometric", ["MONOCHROME2", "MONOCHROME1"])
def test_TC_PROBE_04_voi_lut_shown_as_drawn(qtbot, photometric):
    """AC-077-2: through a VOI LUT, Shown is the grey the LUT and window give."""
    ds = ds_min()
    ds.SOPClassUID = "1.2.840.10008.5.1.4.1.1.7"
    _apply_pixels(ds, np.arange(64, dtype=np.uint16).reshape(8, 8), photometric)
    ds.VOILUTSequence = Sequence([_lut_item((np.arange(64) ** 2) // 16)])
    p = _panel(qtbot)
    p.load_dataset(ds)
    assert p._voi is not None
    shown = _grey(p.frame_image(0))
    for x, y in ((1, 0), (4, 4), (7, 6)):
        reading = p.reading_at(_centre_of(p, x, y))
        assert reading.stored == y * 8 + x
        assert reading.shown == shown[y, x]
        assert reading.rescaled is None             # no rescale


# ── TC-PROBE-05 ──────────────────────────────────────────────────────────────

def test_TC_PROBE_05_colour_rgb_ybr_and_palette(qtbot):
    """AC-077-1, AC-077-2: RGB and YBR say R G B, after conversion; palette colour
    says its stored index, then R G B."""
    p = _panel(qtbot)
    p.load_dataset(ds_rgb())
    reading = p.reading_at(_centre_of(p, 2, 2))
    assert reading.rgb == (200, 0, 0) and reading.stored is None and reading.shown is None
    assert reading.text() == "x 2  y 2  R 200  G 0  B 0"

    p.load_dataset(ds_ybr())
    prepared = prepare_image(ds_ybr())
    reading = p.reading_at(_centre_of(p, 1, 1))
    assert reading.rgb == tuple(int(c) for c in prepared.frames[0][1, 1])

    p.load_dataset(ds_palette())
    prepared = prepare_image(ds_palette())
    reading = p.reading_at(_centre_of(p, 3, 5))
    assert reading.stored == 5 * 8 + 3
    assert reading.rgb == tuple(int(c) for c in prepared.frames[0][5, 3])
    assert reading.text().startswith("x 3  y 5  Stored 43  R ")


# ── TC-PROBE-06 ──────────────────────────────────────────────────────────────

def test_TC_PROBE_06_rescaled_shown_only_when_rescaled_and_named(qtbot):
    """AC-077-1: the rescaled value only when slope ≠ 1 or intercept ≠ 0; HU for CT,
    else the Rescale Type, else "Rescaled"."""
    p = _panel(qtbot)
    p.load_dataset(_ct(VALUES, slope=1, intercept=0))
    reading = p.reading_at(_centre_of(p, 1, 1))
    assert reading.rescaled is None
    assert [label for label, _ in reading.parts()] == ["x", "y", "Stored", "Shown"]

    ds = _ct(VALUES, slope=2, intercept=0, modality="MR")
    ds.RescaleType = "OD"
    p.load_dataset(ds)
    reading = p.reading_at(_centre_of(p, 1, 1))
    assert (reading.rescale_label, reading.rescaled) == ("OD", VALUES[1, 1] * 2)


# ── TC-PROBE-07 ──────────────────────────────────────────────────────────────

def test_TC_PROBE_07_multiframe_and_modality_lut(qtbot):
    """AC-077-1, AC-077-2: Frame i/n for a multi-frame image, read from the frame on screen; a
    Modality LUT Sequence's stored values are read from the decode."""
    p = _panel(qtbot)
    p.load_dataset(ds_monochrome2(frames=3))
    p._show_frame(2)
    reading = p.reading_at(_centre_of(p, 1, 0))
    assert (reading.frame, reading.frames, reading.stored) == (2, 3, 1 + 2)
    assert "Frame 3/3" in reading.text()

    ds = ds_monochrome2()
    lut = Dataset()
    lut.LUTDescriptor = [64, 0, 16]
    lut.ModalityLUTType = "HU"
    lut.LUTData = [int(v) * 3 for v in range(64)]
    ds.ModalityLUTSequence = Sequence([lut])
    p.load_dataset(ds)
    reading = p.reading_at(_centre_of(p, 4, 1))
    assert reading.stored == 12
    assert (reading.rescale_label, reading.rescaled) == ("HU", 36)


# ── TC-PROBE-08 ──────────────────────────────────────────────────────────────

def test_TC_PROBE_08_view_inversion_included(qtbot):
    """AC-077-2: Shown includes the view's inversion."""
    p = _panel(qtbot)
    p.load_dataset(_ct(VALUES))
    before = p.reading_at(_centre_of(p, 2, 2)).shown
    p.invert()
    assert p.reading_at(_centre_of(p, 2, 2)).shown == 255 - before


# ── TC-PROBE-09 ──────────────────────────────────────────────────────────────

def test_TC_PROBE_09_signal_on_move_none_off_the_image(qtbot):
    """AC-077-1: the pointer over the pixels emits a reading; over the margin,
    off the area or with no image, None. No click needed."""
    p = _panel(qtbot, size=(600, 300))          # wide: margins left and right
    p.load_dataset(_ct(VALUES))
    seen = []
    p.probed.connect(seen.append)
    viewport = p._scroll.viewport()
    _move(viewport, _centre_of(p, 4, 4))
    assert isinstance(seen[-1], PixelReading) and (seen[-1].x, seen[-1].y) == (4, 4)
    _move(viewport, QPointF(2, 150))            # the black margin
    assert seen[-1] is None
    QApplication.sendEvent(viewport, QEvent(QEvent.Type.Leave))
    assert seen[-1] is None
    p.probe_enabled = False
    count = len(seen)
    _move(viewport, _centre_of(p, 4, 4))
    assert len(seen) == count


# ── TC-PROBE-10 ──────────────────────────────────────────────────────────────

def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1300, 850)
    a.show()
    qtbot.waitExposed(a)
    return a


def _open(a, qtbot, tmp_path, ds, name):
    path = tmp_path / name
    ds.save_as(str(path), enforce_file_format=False)
    a.load_file(str(path))
    qtbot.waitUntil(lambda: not a._loading, timeout=5000)
    QApplication.processEvents()


@pytest.mark.usefixtures("iso_settings")
def test_TC_PROBE_10_status_bar_item(qtbot, tmp_path):
    """AC-077-1: in the status bar left of the problem counts; the slot letter
    with two slots or more, from any slot; blank off the image with its width
    kept; View › Pixel Probe and Settings › Viewing turn it off."""
    a = _app(qtbot)
    items = [w for w in a.status_bar.findChildren(type(a.probe_label))]
    assert items == [a.probe_label]
    a.problem_counts.show()                 # shown with findings: its place
    QApplication.processEvents()
    assert a.probe_label.x() < a.problem_counts.x()
    _open(a, qtbot, tmp_path, _ct(VALUES), "ct.dcm")
    panel = a.slots[0].image_panel
    viewport = panel._scroll.viewport()
    _move(viewport, _centre_of(panel, 7, 7))
    assert a.probe_text.startswith("x 7  y 7  Stored 1260  HU 236  Shown")
    width = a.probe_label.sizeHint().width()
    _move(viewport, QPointF(1, 1))
    assert a.probe_text == "" and a.probe_label.sizeHint().width() == width

    # Two slots: the letter, from slot B though slot A is active.
    a.set_slot_layout(2)
    a.activate_slot(a.slots[1])
    _open(a, qtbot, tmp_path, _ct(VALUES), "ct2.dcm")
    a.activate_slot(a.slots[0])
    QApplication.processEvents()
    other = a.slots[1].image_panel
    _move(other._scroll.viewport(), _centre_of(other, 0, 0))
    assert a.probe_text.startswith("B  x 0  y 0  Stored 0  HU -1024")

    # Off: the menu and the setting are one choice.
    assert a.probe_action.isChecked()
    a.probe_action.trigger()
    assert a.store.get(ss.PIXEL_PROBE) is False
    assert a.probe_label.isHidden() and a.probe_text == ""
    _move(other._scroll.viewport(), _centre_of(other, 0, 0))
    assert a.probe_text == ""
    a.store.set(ss.PIXEL_PROBE, True)
    assert a.probe_action.isChecked() and not a.probe_label.isHidden()
    rows = {row.key: row for c in a._settings_categories() if c.name == "Viewing"
            for row in c.rows}
    assert rows["pixel_probe"].get() is True


# ── TC-PROBE-11 ──────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
@pytest.mark.parametrize("layout", [1, 4])
def test_TC_PROBE_11_a_long_path_gives_way_to_the_probe(qtbot, tmp_path, layout):
    """AC-077-1: at the window's smallest width, with a path of over 100
    characters, the probe keeps its width and shows its whole reading; the
    path is cut in the middle and is whole in its tooltip and text."""
    a = _app(qtbot)
    a.resize(1100, 700)
    a.set_slot_layout(layout)
    folder = tmp_path / ("a_folder_with_a_long_name_" * 4)
    folder.mkdir()
    _open(a, qtbot, folder, _ct(VALUES), "a_long_file_name.dcm")
    path = str(folder / "a_long_file_name.dcm")
    assert len(path) > 100 and a.width() == 1100
    panel = a.active_slot.image_panel
    _move(panel._scroll.viewport(), _centre_of(panel, 7, 7))
    QApplication.processEvents()
    probe = a.probe_label
    assert a.probe_text.endswith(f"Shown {panel.reading_at(_centre_of(panel, 7, 7)).shown}")
    assert probe.isVisible()
    inside = probe.mapTo(a.status_bar, probe.rect().topLeft())
    assert inside.x() >= 0 and inside.x() + probe.width() <= a.status_bar.width()
    assert probe.width() >= probe.fontMetrics().horizontalAdvance(a.probe_text)
    assert probe.width() >= probe.kept_width
    # The path gave way: cut in the middle, whole where it is asked for.
    status = a.status_label
    assert status.text().startswith(path)
    assert path in status.toolTip()
    shown = QLabel.text(status)
    assert "…" in shown and len(shown) < len(status.text())
    # Only the path is cut: the size and the tag count stay whole while
    # they fit; with no room for them as well, they are shown from the size.
    tail = status.text()[len(path):]
    assert tail.endswith("top-level tags")
    metrics = status.fontMetrics()
    if status.contentsRect().width() > metrics.horizontalAdvance("…" + tail):
        assert shown.endswith(tail) and "…" in shown[:-len(tail)]
    else:
        assert shown.startswith(tail.strip(" |")[:6]) and path[:8] not in shown
    a.resize(1700, 700)
    QApplication.processEvents()
    assert status.width() < metrics.horizontalAdvance(status.text())
    shown = QLabel.text(status)
    assert shown.endswith(tail) and "…" in shown[:-len(tail)]
    assert a.mode_label.width() >= a.mode_label.sizeHint().width()
