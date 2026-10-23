"""SRS-071 — the VOI LUT, the functional groups' VOI and rescale, and actual size.

TC-VOI-01 .. TC-VOI-14. Unit cases drive :func:`prepare_image` and the
renderer; the panel and window cases are Widget / Integration.
"""

from __future__ import annotations

import numpy as np
import pytest
from pydicom.dataelem import DataElement
from pydicom.dataset import Dataset
from pydicom.sequence import Sequence
from PySide6.QtCore import QSize
from PySide6.QtWidgets import QApplication

from dicomviewer.app.window import DicomViewerApp
from dicomviewer.render.pixmap import window_to_uint8
from dicomviewer.render.voi import VoiLut, voi_source
from dicomviewer.ui import image_panel as panelmod
from dicomviewer.ui.image_panel import DicomImagePanel, prepare_image
from factory import _apply_pixels, ds_min, ds_monochrome2

pytestmark = pytest.mark.usefixtures("qapp")


# ── helpers ──────────────────────────────────────────────────────────────────

def _lut_item(data, first=0, bits=8, entries=None, ow=False):
    item = Dataset()
    entries = len(data) if entries is None else entries
    item.add(DataElement(0x00283002, "US", [entries, first, bits]))
    if ow:
        item.add(DataElement(0x00283006, "OW", np.asarray(data, "<u2").tobytes()))
    else:
        item.add(DataElement(0x00283006, "US", [int(v) for v in data]))
    return item


def _image(arr, photometric="MONOCHROME2"):
    ds = ds_min()
    ds.SOPClassUID = "1.2.840.10008.5.1.4.1.1.7"
    _apply_pixels(ds, np.asarray(arr, dtype=np.uint16), photometric)
    return ds


#: 64 stored values, 0 … 63, one per pixel.
RAMP = np.arange(64, dtype=np.uint16).reshape(8, 8)
#: A curved LUT, so that the order of the LUT and an inversion shows:
#: v² / 16, over 0 … 63, is 0 … 248.
CURVE = (np.arange(64) ** 2) // 16


def _grey(image) -> np.ndarray:
    """A Grayscale8 QImage's pixels."""
    bits = image.constBits()
    rows = np.frombuffer(bytes(bits)[: image.sizeInBytes()], dtype=np.uint8)
    return rows.reshape(image.height(), image.bytesPerLine())[:, : image.width()]


def _panel(qtbot, size=(400, 400)):
    p = DicomImagePanel()
    qtbot.addWidget(p)
    p.resize(*size)
    p.show()
    qtbot.waitExposed(p)
    return p


def _displayed(ds) -> np.ndarray:
    """The 8-bit frame the panel would show for *ds*, as opened."""
    prepared = prepare_image(ds)
    from dicomviewer.render.pixmap import array_to_qimage
    return _grey(array_to_qimage(prepared.frames[0], prepared.wc, prepared.ww,
                                 False, prepared.voi))


# ── TC-VOI-01 ────────────────────────────────────────────────────────────────

def test_TC_VOI_01_lut_maps_clamps_below_and_past_its_range():
    """AC-071-1: values below the first mapped take entry 0, past the last
    take the last entry, and the ones between their own entry."""
    lut = VoiLut(first=10, data=np.array([5, 6, 7, 8], dtype=np.int32), top=255)
    out = lut.apply(np.array([0, 9, 10, 11, 13, 14, 1000], dtype=np.int32))
    assert out.tolist() == [5, 5, 5, 6, 8, 8, 8]
    # Fractional modality values (a fractional rescale) take the entry of the
    # whole value below them.
    assert lut.apply(np.array([10.9, 11.0, 12.5], dtype=np.float32)).tolist() == [5, 6, 7]


# ── TC-VOI-02 ────────────────────────────────────────────────────────────────

def test_TC_VOI_02_a_voi_lut_is_shown_through_and_windowed_over_its_output():
    """AC-071-1, AC-071-2: with a VOI LUT and no window, the image goes through
    the LUT, and the default window spans the LUT's output range."""
    ds = _image(RAMP)
    ds.VOILUTSequence = Sequence([_lut_item(CURVE, bits=8)])
    prepared = prepare_image(ds)
    assert prepared.voi is not None
    assert (prepared.wc, prepared.ww) == (127.5, 255.0)
    # The stored frames are still the modality values, for a probe to read.
    assert prepared.frames[0].tolist() == RAMP.tolist()
    assert _displayed(ds).ravel().tolist() == CURVE.tolist()


# ── TC-VOI-03 ────────────────────────────────────────────────────────────────

def test_TC_VOI_03_a_window_is_used_before_a_voi_lut():
    """AC-071-2: a file with both a window and a VOI LUT is shown with the window."""
    ds = _image(RAMP)
    ds.VOILUTSequence = Sequence([_lut_item(CURVE)])
    ds.WindowCenter, ds.WindowWidth = 32, 64
    prepared = prepare_image(ds)
    assert prepared.voi is None
    assert (prepared.wc, prepared.ww) == (32.0, 64.0)


# ── TC-VOI-04 ────────────────────────────────────────────────────────────────

def test_TC_VOI_04_monochrome1_inverts_after_the_lut():
    """AC-071-3: MONOCHROME1 is the LUT's output inverted, not the LUT of the
    inverted values. With a curved LUT the two differ everywhere but the ends."""
    ds = _image(RAMP, "MONOCHROME1")
    ds.VOILUTSequence = Sequence([_lut_item(CURVE, bits=8)])
    shown = _displayed(ds).ravel().astype(int)
    assert shown.tolist() == (255 - CURVE).tolist()
    assert shown.tolist() != (255 - CURVE[::-1]).tolist()
    # Stored 0 is white in MONOCHROME1.
    assert shown[0] == 255


# ── TC-VOI-05 ────────────────────────────────────────────────────────────────

def test_TC_VOI_05_monochrome1_window_still_reflected():
    """AC-071-3: a MONOCHROME1 window is shown as before: reflected through
    the inversion, so the stored window shows the stored range it names."""
    ds = _image(RAMP, "MONOCHROME1")
    ds.WindowCenter, ds.WindowWidth = 16, 32
    prepared = prepare_image(ds)
    assert prepared.voi is None
    assert prepared.wc == 63 - 16
    shown = _displayed(ds).ravel()
    assert shown[0] == 255 and shown[32] == 0      # stored 0 white, 32 on black


# ── TC-VOI-06 ────────────────────────────────────────────────────────────────

def _enhanced(frames=2, per_frame=None, shared=None):
    ds = ds_monochrome2(frames=frames)
    if shared is not None:
        ds.SharedFunctionalGroupsSequence = Sequence([shared])
    if per_frame is not None:
        ds.PerFrameFunctionalGroupsSequence = Sequence(per_frame)
    return ds


def _group(**sequences):
    group = Dataset()
    for keyword, item in sequences.items():
        setattr(group, keyword, Sequence([item]))
    return group


def test_TC_VOI_06_voi_lut_in_a_per_frame_functional_group():
    """AC-071-4: a VOI LUT Sequence inside the first frame's Frame VOI LUT
    Sequence is used, for every frame."""
    voi = Dataset()
    voi.VOILUTSequence = Sequence([_lut_item(CURVE, bits=8)])
    ds = _enhanced(per_frame=[_group(FrameVOILUTSequence=voi),
                              _group(FrameVOILUTSequence=Dataset())])
    prepared = prepare_image(ds)
    assert prepared.voi is not None
    assert len(prepared.frames) == 2
    assert _displayed(ds).ravel().tolist() == CURVE.tolist()


def test_TC_VOI_06b_window_in_the_shared_group_wins_over_per_frame():
    """AC-071-4: the shared group is read before the per-frame groups."""
    shared_voi = Dataset()
    shared_voi.WindowCenter, shared_voi.WindowWidth = 20, 10
    frame_voi = Dataset()
    frame_voi.WindowCenter, frame_voi.WindowWidth = 50, 30
    ds = _enhanced(shared=_group(FrameVOILUTSequence=shared_voi),
                   per_frame=[_group(FrameVOILUTSequence=frame_voi)] * 2)
    assert (prepare_image(ds).wc, prepare_image(ds).ww) == (20.0, 10.0)
    del ds.SharedFunctionalGroupsSequence
    assert (prepare_image(ds).wc, prepare_image(ds).ww) == (50.0, 30.0)
    ds.WindowCenter, ds.WindowWidth = 5, 7                 # the top level first
    assert (voi_source(ds).wc, voi_source(ds).ww) == (5.0, 7.0)


# ── TC-VOI-07 ────────────────────────────────────────────────────────────────

def test_TC_VOI_07_rescale_in_a_functional_group_is_applied():
    """AC-071-4: an enhanced image's rescale, in the Pixel Value Transformation
    Sequence, is applied, so that its functional-group window (in rescaled
    units) shows what it names."""
    transform = Dataset()
    transform.RescaleSlope, transform.RescaleIntercept = 2, -100
    transform.RescaleType = "US"
    ds = _enhanced(shared=_group(PixelValueTransformationSequence=transform))
    prepared = prepare_image(ds)
    assert prepared.frames[0][0, 0] == -100
    assert prepared.frames[1][0, 1] == 2 * 2 - 100       # frame 2 is ramp + 1
    # A top-level rescale is the image's own and is read first.
    ds.RescaleSlope, ds.RescaleIntercept = 1, 0
    assert prepare_image(ds).frames[0][0, 0] == 0


# ── TC-VOI-08 ────────────────────────────────────────────────────────────────

def test_TC_VOI_08_negative_first_value_mapped():
    """AC-071-5: a first value mapped stored as US 64512 is -1024 when the
    values it maps are signed (a CT in Hounsfield units)."""
    ds = _image(RAMP)
    ds.RescaleSlope, ds.RescaleIntercept = 1, -1024
    ds.VOILUTSequence = Sequence([_lut_item(np.arange(64) * 4, first=65536 - 1024)])
    prepared = prepare_image(ds)
    assert prepared.voi.first == -1024
    assert _displayed(ds).ravel().tolist() == (np.arange(64) * 4).tolist()


# ── TC-VOI-09 ────────────────────────────────────────────────────────────────

def test_TC_VOI_09_lut_data_as_ow_words():
    """AC-071-5: LUT Data stored as OW words reads as the same table."""
    ds = _image(RAMP)
    ds.VOILUTSequence = Sequence([_lut_item(CURVE * 256, bits=16, ow=True)])
    prepared = prepare_image(ds)
    assert prepared.voi.data.tolist() == (CURVE * 256).tolist()
    assert prepared.ww == 65535.0


# ── TC-VOI-10 ────────────────────────────────────────────────────────────────

def test_TC_VOI_10_a_short_lut_is_not_used(caplog):
    """AC-071-5: a LUT with fewer entries than it declares is not used: the
    image is shown with its own range, and the log says why."""
    ds = _image(RAMP)
    ds.VOILUTSequence = Sequence([_lut_item(CURVE[:10], entries=64)])
    with caplog.at_level("WARNING"):
        prepared = prepare_image(ds)
    assert prepared.voi is None
    assert (prepared.wc, prepared.ww) == (31.5, 63.0)
    assert "VOI LUT not used" in caplog.text


# ── TC-VOI-11 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("dtype", [np.uint8, np.uint16, np.int16, np.int32, np.float32])
def test_TC_VOI_11_folded_lut_gives_the_same_bytes(dtype):
    """AC-071-1: the VOI LUT folded into the window's code table gives the
    bytes that applying it pixel by pixel does, MONOCHROME1's mirror too."""
    rng = np.random.default_rng(71)
    arr = rng.integers(0, 200, size=(16, 16)).astype(dtype)
    for lut in (VoiLut(20, (np.arange(150) * 3).astype(np.int32), 449),
                VoiLut(20, (np.arange(150) * 3).astype(np.int32), 449, mirror=199.0)):
        expected = window_to_uint8(lut.apply(arr).astype(np.float32), 200, 300)
        assert np.array_equal(window_to_uint8(arr, 200, 300, lut), expected)


# ── TC-VOI-12 ────────────────────────────────────────────────────────────────

def test_TC_VOI_12_sliders_window_the_lut_output_and_reset_returns(qtbot):
    """AC-071-2: the sliders move a window over the LUT's output; Reset goes
    back to the window that spans it; the export renders what is shown."""
    ds = _image(RAMP)
    ds.VOILUTSequence = Sequence([_lut_item(CURVE, bits=8)])
    p = _panel(qtbot)
    p.load_dataset(ds)
    assert p.window_level() == (127.5, 255.0)
    p._set_window_level(124, 248)
    assert p.window_level() == (124.0, 248.0)
    full = _grey(p.frame_image(0)).ravel()
    assert full[-1] == 255 and full[0] == 0
    p._set_window_level(60, 40)                            # a narrow window on 40 … 80
    narrow = _grey(p.frame_image(0)).ravel()
    assert narrow[CURVE.tolist().index(36)] == 0           # LUT 36 is below 40
    assert narrow[-1] == 255
    p.reset_view()
    assert p.window_level() == (127.5, 255.0)


# ── TC-VOI-13 ────────────────────────────────────────────────────────────────

def test_TC_VOI_13_actual_size_shows_one_pixel_a_point(qtbot):
    """AC-071-6: actual size shows a small image unscaled, below its fitted
    size; the zoom tool zooms on from there; Fit goes back."""
    p = _panel(qtbot)
    p.load_dataset(_image(RAMP))
    fitted = p._image_label.size()
    assert fitted.width() > 8
    p.show_actual_size()
    assert p.actual_size
    assert p._image_label.pixmap().size() == QSize(8, 8)
    assert p.zoom < panelmod.MIN_ZOOM
    at_one = p.zoom
    p.set_zoom(at_one * 1.25)                               # from where it is
    assert not p.actual_size
    assert p.zoom == pytest.approx(at_one * 1.25)
    p.set_zoom(0.0001)                                      # no further out
    assert p.zoom == pytest.approx(at_one * 1.25)
    p.show_actual_size()
    p.fit_to_window()
    assert (p.zoom, p.actual_size) == (1.0, False)
    assert p._image_label.size() == fitted
    p.show_actual_size()
    p.reset_view()
    assert (p.zoom, p.actual_size) == (1.0, False)


def test_TC_VOI_13b_actual_size_of_a_large_image_follows_resizes(qtbot):
    """AC-071-6: a large image at actual size is drawn at its own size, of
    which the viewport's part is shown pixel for pixel, past MAX_ZOOM when
    that is what it takes; it stays at actual size as the panel resizes."""
    big = np.tile(np.arange(8000, dtype=np.uint16) % 256, (40, 1))   # 8000 × 40
    p = _panel(qtbot, (300, 300))
    p.load_dataset(_image(big))
    p.show_actual_size()
    assert p._drawn_size == QSize(8000, 40)
    assert p.zoom > panelmod.MAX_ZOOM
    shown = p._image_label.pixmap()
    assert shown.width() == p._scroll.viewport().width()
    # Pixel for pixel: one column per stored value, no blending between them.
    row = _grey(shown.toImage().convertToFormat(shown.toImage().Format.Format_Grayscale8))[20]
    steps = np.diff(row.astype(int))
    assert set(np.unique(steps)) <= {1, -255}
    p.resize(500, 300)
    QApplication.processEvents()
    assert p.actual_size and p._drawn_size == QSize(8000, 40)


# ── TC-VOI-14 ────────────────────────────────────────────────────────────────

def test_TC_VOI_14_view_menu_commands(qtbot, tmp_path, iso_settings):
    """AC-071-7: View carries Fit to Window (Ctrl+0) and Actual Size (Ctrl+1),
    which act on the active slot's image."""
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1400, 800)
    a.show()
    qtbot.waitExposed(a)
    path = tmp_path / "a.dcm"
    ds_monochrome2().save_as(str(path), enforce_file_format=False)
    a.load_file(str(path))
    qtbot.waitUntil(lambda: not a._loading, timeout=5000)
    assert a.actual_size_action.shortcut().toString() == "Ctrl+1"
    assert a.fit_action.shortcut().toString() == "Ctrl+0"
    a.actual_size_action.trigger()
    assert a.image_panel.actual_size
    a.fit_action.trigger()
    assert not a.image_panel.actual_size and a.image_panel.zoom == 1.0
