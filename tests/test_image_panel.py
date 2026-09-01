"""TEST_CASES §3.6 — DicomImagePanel (Widget).

Headless QApplication. ``load_dataset`` is driven with synthetic datasets;
display geometry / pixels are read back from ``panel._pixmaps`` (full-res
renders), ``panel._raw_frames`` (post-decode, post-inversion frame arrays) and
``panel._image_label``.

Cases whose spec fixture needs a decoded-array shape or attribute type that a
real pydicom Dataset will not round-trip (rank-pathology, a bare-``str``
WindowCenter) are driven with a lightweight ``_FakeDS`` exposing exactly the
attributes ``load_dataset`` reads — the code path under test is unchanged.

TC-IMG-01 .. TC-IMG-56.
"""

from __future__ import annotations

import hashlib

import numpy as np
import pytest
from pydicom.dataelem import DataElement

import main
from main import DicomImagePanel
from factory import (
    _apply_pixels,
    ds_encap_pdf,
    ds_min,
    ds_monochrome1,
    ds_monochrome2,
    ds_multiframe_gray,
    ds_palette,
    ds_rgb,
    ds_wl,
    ds_ybr,
)

pytestmark = pytest.mark.usefixtures("qapp")


# ── helpers ──────────────────────────────────────────────────────────────────

class _FakeDS:
    """Minimal stand-in exposing only what ``load_dataset`` reads via getattr."""

    def __init__(self, arr, **attrs):
        self._arr = arr
        for k, v in attrs.items():
            setattr(self, k, v)

    @property
    def pixel_array(self):
        if isinstance(self._arr, Exception):
            raise self._arr
        return self._arr


def _mono(arr, photometric="MONOCHROME2", bits=16):
    ds = ds_min()
    ds.SOPClassUID = "1.2.840.10008.5.1.4.1.1.7"
    _apply_pixels(ds, arr.astype({8: np.uint8, 16: np.uint16}[bits]),
                  photometric, bits=bits)
    return ds


def _readback(pixmap):
    img = pixmap.toImage()
    w, h = img.width(), img.height()
    return img, w, h


def _lum(pixmap, x, y):
    return pixmap.toImage().pixelColor(x, y).red()


def _img_hash(pixmap):
    img = pixmap.toImage()
    return hashlib.md5(img.bits().asstring(img.sizeInBytes())).hexdigest()


def _panel(qtbot, size=(400, 400)):
    p = DicomImagePanel()
    qtbot.addWidget(p)
    p.resize(*size)
    return p


def _hidden(w):
    return w.isHidden()


# ── TC-IMG-01 ────────────────────────────────────────────────────────────────

def test_TC_IMG_01_grayscale_mono2_single_frame(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_monochrome2(frames=1, bits=16))
    assert not p._image_label.pixmap().isNull()
    assert p._image_label.text() == ""
    assert _hidden(p._nav_widget)            # 1 frame -> nav hidden
    assert not _hidden(p._wl_widget)         # grayscale -> W/L visible


# ── TC-IMG-02 ────────────────────────────────────────────────────────────────

def test_TC_IMG_02_mono1_inversion_direction(qtbot):
    arr = np.linspace(0, 4095, 64).reshape(8, 8)
    ds = _mono(arr, "MONOCHROME1", bits=16)
    p = _panel(qtbot)
    p.load_dataset(ds)
    lo_px = _lum(p._pixmaps[0], 0, 0)        # stored value 0
    hi_px = _lum(p._pixmaps[0], 7, 7)        # stored value 4095
    assert lo_px >= 250                      # low stored -> bright
    assert hi_px <= 5                        # high stored -> dark


# ── TC-IMG-03 ────────────────────────────────────────────────────────────────

def test_TC_IMG_03_rgb_colour_branch_wl_hidden(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_rgb(frames=1))
    assert p._is_color is True
    assert not p._image_label.pixmap().isNull()
    assert _hidden(p._wl_widget)


# ── TC-IMG-04 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("pi", [None, b"MONOCHROME2", " MONOCHROME2 "])
def test_TC_IMG_04_photometric_read_defensively(qtbot, pi):
    arr = np.arange(64, dtype=np.uint16).reshape(8, 8)
    attrs = {} if pi is None else {"PhotometricInterpretation": pi}
    ds = _FakeDS(arr, **attrs)
    p = _panel(qtbot)
    p.load_dataset(ds)                       # must not raise
    assert p._is_color is False
    assert not p._image_label.pixmap().isNull()


# ── TC-IMG-05 ────────────────────────────────────────────────────────────────

def test_TC_IMG_05_pixel_decode_raises_inplace_message(qtbot):
    ds = _FakeDS(RuntimeError("bad decode"))
    p = _panel(qtbot)
    p.load_dataset(ds)                       # AC-023-7: no raise
    assert p._image_label.text().startswith("Cannot render image:")
    assert "bad decode" in p._image_label.text()


# ── TC-IMG-06 ────────────────────────────────────────────────────────────────

def test_TC_IMG_06_no_pixel_data_cannot_render(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_min())
    assert p._image_label.text().startswith("Cannot render image:")
    assert "No image data" not in p._image_label.text()


# ── TC-IMG-07 ────────────────────────────────────────────────────────────────

def test_TC_IMG_07_placeholder_before_any_load(qtbot):
    p = _panel(qtbot)
    assert p._image_label.text() == "Open a DICOM file\nto view its image"
    assert "gray" in p._image_label.styleSheet()


# ── TC-IMG-08 (EXPECTED-FAIL M5) ─────────────────────────────────────────────

@pytest.mark.medical_correctness
@pytest.mark.xfail(
    strict=True,
    reason="SRS-027 Known deviation 1 / finding M5: for MONOCHROME1 the whole-array "
    "inversion 'arr = arr.max() - arr' runs before the dataset WindowCenter/Width "
    "are read, so the device window is applied to inverted values and the image "
    "opens mis-windowed. Target after fix: window is read before inversion (or "
    "inverted alongside the data) so a windowed MONOCHROME1 file renders as the "
    "acquiring device intended — the window-centre pixel renders mid-grey.",
)
def test_TC_IMG_08_mono1_explicit_window_applied_to_stored_values(qtbot):
    arr = np.full((4, 4), 2000, dtype=np.uint16)
    arr[0, 1], arr[0, 2] = 1500, 2500
    ds = _mono(arr, "MONOCHROME1", bits=16)
    ds.WindowCenter = 2000
    ds.WindowWidth = 1000
    p = _panel(qtbot)
    p.load_dataset(ds)
    # Pixel whose stored value equals the window centre must render mid-grey.
    assert _lum(p._pixmaps[0], 0, 0) == pytest.approx(127, abs=4)


# ── TC-IMG-09 ────────────────────────────────────────────────────────────────

def test_TC_IMG_09_mono1_multiframe_inversion_reference_is_whole_max(qtbot):
    f0 = np.linspace(0, 1000, 64).reshape(8, 8)
    f1 = np.linspace(0, 2000, 64).reshape(8, 8)
    f2 = np.linspace(0, 4000, 64).reshape(8, 8)
    arr = np.stack([f0, f1, f2]).astype(np.uint16)
    ds = _mono(arr, "MONOCHROME1", bits=16)
    ds.NumberOfFrames = 3
    p = _panel(qtbot)
    p.load_dataset(ds)
    # frame 0 inverted against the whole-volume max (4000), not its own (1000).
    assert p._raw_frames[0].max() == 4000          # 4000 - 0
    assert p._raw_frames[0].min() == pytest.approx(3000, abs=1)   # 4000 - 1000


# ── TC-IMG-55 ────────────────────────────────────────────────────────────────

@pytest.mark.medical_correctness
def test_TC_IMG_55_mono1_multiframe_direction_correct_every_frame(qtbot):
    f0 = np.linspace(0, 1000, 64).reshape(8, 8)
    f1 = np.linspace(0, 2000, 64).reshape(8, 8)
    f2 = np.linspace(0, 4000, 64).reshape(8, 8)
    arr = np.stack([f0, f1, f2]).astype(np.uint16)
    ds = _mono(arr, "MONOCHROME1", bits=16)
    ds.NumberOfFrames = 3
    p = _panel(qtbot)
    p.load_dataset(ds)
    for i in range(3):
        bright = _lum(p._pixmaps[i], 0, 0)   # frame min stored value
        dark = _lum(p._pixmaps[i], 7, 7)     # frame max stored value
        assert bright > dark


# ── TC-IMG-10 ────────────────────────────────────────────────────────────────

def test_TC_IMG_10_absent_window_auto_from_first_frame(qtbot):
    arr = np.linspace(200, 1200, 64).reshape(8, 8)
    ds = _mono(arr, "MONOCHROME2", bits=16)
    p = _panel(qtbot)
    p.load_dataset(ds)
    assert p._wc == pytest.approx(700)
    assert p._ww == pytest.approx(1000)


# ── TC-IMG-11 ────────────────────────────────────────────────────────────────

def test_TC_IMG_11_both_window_attrs_numeric_used(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_wl(center=40, width=400))
    assert (p._wc, p._ww) == (40.0, 400.0)


# ── TC-IMG-12 ────────────────────────────────────────────────────────────────

def test_TC_IMG_12_multivalued_window_first_value_used(qtbot):
    # pydicom's DS VR rejects a raw int list under RAISE validation; the code
    # path (list(wc)[0]) is exercised with a genuine multi-value attribute.
    arr = np.arange(64, dtype=np.uint16).reshape(8, 8)
    ds = _FakeDS(arr, PhotometricInterpretation="MONOCHROME2",
                 WindowCenter=[40, 60], WindowWidth=[400, 1500])
    p = _panel(qtbot)
    p.load_dataset(ds)
    assert (p._wc, p._ww) == (40.0, 400.0)


# ── TC-IMG-13 ────────────────────────────────────────────────────────────────

def test_TC_IMG_13_non_numeric_window_falls_back_to_derived(qtbot):
    arr = np.linspace(0, 100, 64).reshape(8, 8).astype(np.uint16)
    # "AUTO" is not a valid DS value under RAISE validation; drive the getattr
    # path directly with the non-numeric string.
    ds = _FakeDS(arr, PhotometricInterpretation="MONOCHROME2",
                 WindowCenter="AUTO", WindowWidth="AUTO")
    p = _panel(qtbot)
    p.load_dataset(ds)
    assert p._wc == pytest.approx(50)
    assert p._ww == pytest.approx(100)


# ── TC-IMG-14 (EXPECTED-FAIL M5) ─────────────────────────────────────────────

@pytest.mark.medical_correctness
@pytest.mark.xfail(
    strict=True,
    reason="SRS-027 robustness note / finding M5 (third fault): multi-value is "
    "detected with hasattr(x, '__iter__'), which is True for a bare str, so a "
    "string WindowCenter takes list(wc)[0] -> its first character -> float('1'). "
    "Target after fix: an explicit MultiValue/list check; a bare str triggers the "
    "AC-027-4 fallback and yields the derived window.",
)
def test_TC_IMG_14_string_window_center_takes_multivalue_path(qtbot):
    # A real pydicom DS attribute coerces to DSfloat, which is not iterable; the
    # spec's "plain str" only reaches load_dataset from a non-standard source, so
    # this drives the getattr path directly with a str-valued attribute.
    arr = np.arange(64).reshape(8, 8)
    ds = _FakeDS(arr.astype(np.uint16), PhotometricInterpretation="MONOCHROME2",
                 WindowCenter="128.0", WindowWidth="256.0")
    p = _panel(qtbot)
    p.load_dataset(ds)
    assert p._wc == pytest.approx(31.5)     # derived from ramp 0..63, not 1.0


# ── TC-IMG-15 ────────────────────────────────────────────────────────────────

def test_TC_IMG_15_defaults_only_for_grayscale(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_rgb())
    assert _hidden(p._wl_widget)
    assert p._is_color is True


# ── TC-IMG-16 ────────────────────────────────────────────────────────────────

def test_TC_IMG_16_3d_grayscale_numframes_split_axis0(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_multiframe_gray(5))
    assert len(p._raw_frames) == 5


# ── TC-IMG-17 ────────────────────────────────────────────────────────────────

def test_TC_IMG_17_4d_array_numframes_split_unconditional(qtbot):
    arr = np.zeros((4, 16, 16, 3), dtype=np.uint16)
    ds = _FakeDS(arr, PhotometricInterpretation="MONOCHROME2", NumberOfFrames=4)
    p = _panel(qtbot)
    try:
        p.load_dataset(ds)
    except Exception:
        pass  # rendering a 3-channel frame on the grayscale branch may fail;
              # the split decision (AC-025-3) is what this case checks.
    assert len(p._raw_frames) == 4


# ── TC-IMG-18 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("nf", [None, "X"])
def test_TC_IMG_18_missing_or_nonnumeric_numframes_is_one(qtbot, nf):
    if nf is None:
        ds = ds_monochrome2()
        assert not hasattr(ds, "NumberOfFrames")
    else:
        # "X" is not a valid IS value under RAISE validation.
        arr = np.arange(64, dtype=np.uint16).reshape(8, 8)
        ds = _FakeDS(arr, PhotometricInterpretation="MONOCHROME2", NumberOfFrames="X")
    p = _panel(qtbot)
    p.load_dataset(ds)
    assert len(p._raw_frames) == 1


# ── TC-IMG-19 ────────────────────────────────────────────────────────────────

def test_TC_IMG_19_numframes_one_single_frame(qtbot):
    ds = ds_monochrome2(frames=1)
    ds.NumberOfFrames = 1
    p = _panel(qtbot)
    p.load_dataset(ds)
    assert len(p._raw_frames) == 1


# ── TC-IMG-20 ────────────────────────────────────────────────────────────────

def test_TC_IMG_20_declared_multiframe_2d_array_falls_back_single(qtbot):
    arr = np.zeros((64, 64), dtype=np.uint16)
    ds = _FakeDS(arr, PhotometricInterpretation="MONOCHROME2", NumberOfFrames=3)
    p = _panel(qtbot)
    p.load_dataset(ds)                       # no exception
    assert len(p._raw_frames) == 1


# ── TC-IMG-21 (EXPECTED-FAIL S1) ────────────────────────────────────────────

@pytest.mark.xfail(
    strict=True,
    reason="SRS-025 Known deviation / finding S1: a 1-declared-frame dataset "
    "whose decoded array is 3-D grayscale is not detected as multi-frame, is "
    "passed on as one frame, and the renderer's two-dimension unpack raises "
    "unguarded out of the panel. Target after fix: the rank mismatch is detected "
    "or the render is guarded so the panel shows 'Cannot render image:' and the "
    "load proceeds.",
)
def test_TC_IMG_21_one_declared_frame_3d_array_guarded(qtbot):
    arr = np.zeros((8, 64, 64), dtype=np.uint16)
    ds = _FakeDS(arr, PhotometricInterpretation="MONOCHROME2", NumberOfFrames=1)
    p = _panel(qtbot)
    p.load_dataset(ds)                       # target: does not raise
    assert p._image_label.text().startswith("Cannot render image:")


# ── TC-IMG-22 ────────────────────────────────────────────────────────────────

def test_TC_IMG_22_nav_visible_only_multiframe(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_monochrome2(frames=1))
    assert _hidden(p._nav_widget)
    p.load_dataset(ds_multiframe_gray(3))
    assert not _hidden(p._nav_widget)


# ── TC-IMG-23 ────────────────────────────────────────────────────────────────

def test_TC_IMG_23_frame_indicator_text_1_based(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_multiframe_gray(4))
    assert p._frame_label.text() == "Frame 1 / 4"
    p._next_frame()
    assert p._frame_label.text() == "Frame 2 / 4"


# ── TC-IMG-24 ────────────────────────────────────────────────────────────────

def test_TC_IMG_24_prev_next_enabled_edges(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_multiframe_gray(3))
    assert not p._prev_btn.isEnabled()
    assert p._next_btn.isEnabled()
    p._show_frame(2)
    assert p._prev_btn.isEnabled()
    assert not p._next_btn.isEnabled()


# ── TC-IMG-25 ────────────────────────────────────────────────────────────────

def test_TC_IMG_25_prev_next_shows_adjacent_frame(qtbot):
    frames = np.stack([np.full((8, 8), v, np.uint16) for v in (100, 500, 900)])
    ds = _mono(frames, "MONOCHROME2", bits=16)
    ds.NumberOfFrames = 3
    p = _panel(qtbot)
    p.load_dataset(ds)
    h0 = _img_hash(p._image_label.pixmap())
    p._next_frame()
    h1 = _img_hash(p._image_label.pixmap())
    assert h1 != h0
    assert p._frame_label.text() == "Frame 2 / 3"
    p._prev_frame()
    h2 = _img_hash(p._image_label.pixmap())
    assert h2 == h0
    assert p._frame_label.text() == "Frame 1 / 3"


# ── TC-IMG-26 ────────────────────────────────────────────────────────────────

def test_TC_IMG_26_out_of_range_frame_index_clamped(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_multiframe_gray(3))
    p._show_frame(99)
    assert p._current_frame == 2
    p._show_frame(-5)
    assert p._current_frame == 0


# ── TC-IMG-27 ────────────────────────────────────────────────────────────────

def test_TC_IMG_27_first_frame_displayed_on_load(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_multiframe_gray(3))
    assert p._frame_label.text() == "Frame 1 / 3"
    assert p._current_frame == 0
    assert not p._image_label.pixmap().isNull()


# ── TC-IMG-28 ────────────────────────────────────────────────────────────────

def test_TC_IMG_28_new_load_clears_prior_and_hides_controls(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_multiframe_gray(4))
    p.load_dataset(ds_rgb())
    assert len(p._raw_frames) == 1
    assert _hidden(p._nav_widget)
    assert _hidden(p._wl_widget)
    assert p._wc != 128.0                    # recomputed, not reset to a constant


# ── TC-IMG-29 ────────────────────────────────────────────────────────────────

def test_TC_IMG_29_two_labelled_sliders_with_readouts(qtbot):
    from PyQt6.QtWidgets import QSlider
    from PyQt6.QtCore import Qt
    p = _panel(qtbot)
    p.load_dataset(ds_monochrome2())
    for s in (p._wc_slider, p._ww_slider):
        assert isinstance(s, QSlider)
        assert s.orientation() == Qt.Orientation.Horizontal
    assert p._wc_val_label.text() == str(p._wc_slider.value())
    assert p._ww_val_label.text() == str(p._ww_slider.value())


# ── TC-IMG-30 ────────────────────────────────────────────────────────────────

def test_TC_IMG_30_slider_move_rerenders_and_updates_readout(qtbot):
    arr = np.linspace(0, 4000, 64).reshape(8, 8)
    ds = _mono(arr, "MONOCHROME2", bits=16)
    p = _panel(qtbot)
    p.load_dataset(ds)
    h0 = _img_hash(p._image_label.pixmap())
    new_c = p._wc_slider.value() + 300
    p._wc_slider.setValue(new_c)
    h1 = _img_hash(p._image_label.pixmap())
    assert h1 != h0
    assert p._wc_val_label.text() == str(new_c)
    new_w = p._ww_slider.value() + 200
    p._ww_slider.setValue(new_w)
    h2 = _img_hash(p._image_label.pixmap())
    assert h2 != h1
    assert p._ww_val_label.text() == str(new_w)


# ── TC-IMG-31 ────────────────────────────────────────────────────────────────

def test_TC_IMG_31_initial_slider_positions_do_not_extra_render(qtbot):
    p = DicomImagePanel()
    qtbot.addWidget(p)
    p.resize(400, 400)
    calls = []
    orig = p._rebuild_pixmaps
    p._rebuild_pixmaps = lambda *a, **k: (calls.append(1), orig())[1]
    p.load_dataset(ds_monochrome2())
    assert len(calls) == 1


# ── TC-IMG-32 ────────────────────────────────────────────────────────────────

def test_TC_IMG_32_centre_slider_span(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_wl(center=40, width=400))
    assert (p._wc_slider.minimum(), p._wc_slider.maximum()) == (-1160, 1240)


# ── TC-IMG-33 ────────────────────────────────────────────────────────────────

def test_TC_IMG_33_width_slider_span(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_wl(center=40, width=400))
    assert (p._ww_slider.minimum(), p._ww_slider.maximum()) == (1, 1600)


# ── TC-IMG-34 ────────────────────────────────────────────────────────────────

def test_TC_IMG_34_slider_width_floored_dataset_width_not(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_wl(center=500, width=0))
    assert p._ww == 0.0                      # dataset width passed unfloored
    # Move the slider off its minimum, then down to it, so valueChanged fires.
    p._ww_slider.setValue(p._ww_slider.minimum() + 10)
    p._ww_slider.setValue(p._ww_slider.minimum())
    assert p._ww_slider.minimum() >= 1
    assert p._ww >= 1                        # slider value floored at 1 before use


# ── TC-IMG-35 (EXPECTED-FAIL P1) ────────────────────────────────────────────

@pytest.mark.xfail(
    strict=True,
    reason="SRS-026 limitation / finding P1: a window/level change rebuilds the "
    "pixmap for every frame, not just the visible one. Target after fix: the "
    "pixmap cache is lazy and per-frame; one slider tick triggers exactly one "
    "windowing pass.",
)
def test_TC_IMG_35_wl_change_rewindows_only_visible_frame(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_multiframe_gray(20))
    calls = []
    orig = main.array_to_qpixmap
    main.array_to_qpixmap = lambda *a, **k: (calls.append(1), orig(*a, **k))[1]
    try:
        p._wc_slider.setValue(p._wc_slider.value() + 50)
    finally:
        main.array_to_qpixmap = orig
    assert len(calls) == 1


# ── TC-IMG-36..38 : encapsulated-PDF detection ──────────────────────────────

def test_TC_IMG_36_encap_pdf_detected_by_sop_class():
    assert DicomImagePanel._is_encapsulated_pdf(ds_encap_pdf(pages=1)) is True


def test_TC_IMG_37_encap_pdf_detected_by_mime_substring():
    ds = ds_min()
    ds.MIMETypeOfEncapsulatedDocument = "Application/PDF"
    assert DicomImagePanel._is_encapsulated_pdf(ds) is True


def test_TC_IMG_38_encap_pdf_detected_by_magic_bytes():
    ds = ds_min()
    ds.add(DataElement(0x00420011, "OB", b"%PDF-1.7 rest"))
    assert DicomImagePanel._is_encapsulated_pdf(ds) is True


# ── TC-IMG-39 ────────────────────────────────────────────────────────────────

def test_TC_IMG_39_detection_precedes_pixel_decode(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_encap_pdf(pages=2, with_pixels=True))
    assert len(p._raw_frames) == 2          # PDF pages, pixel data ignored
    assert p._is_color is True


# ── TC-IMG-40 ────────────────────────────────────────────────────────────────

def test_TC_IMG_40_multipage_pdf_one_frame_per_page_2x(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_encap_pdf(pages=3))
    assert len(p._raw_frames) == 3
    assert p._frame_label.text() == "Frame 1 / 3"
    # page MediaBox is 200 pt; rendered at 2x -> ~400 px.
    h, w = p._raw_frames[0].shape[:2]
    assert w == pytest.approx(400, abs=2)
    assert h == pytest.approx(400, abs=2)
    p._next_frame()
    assert p._frame_label.text() == "Frame 2 / 3"


# ── TC-IMG-41 ────────────────────────────────────────────────────────────────

def test_TC_IMG_41_pdf_pages_colour_wl_hidden(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_encap_pdf(pages=1))
    assert _hidden(p._wl_widget)


# ── TC-IMG-42 ────────────────────────────────────────────────────────────────

def test_TC_IMG_42_unextractable_document_message(qtbot):
    ds = ds_encap_pdf(payload="empty")
    # EncapsulatedDocument present but empty bytes -> fitz.open raises; make the
    # extraction itself raise per the spec fixture.
    p = _panel(qtbot)
    p.load_dataset(ds)
    txt = p._image_label.text()
    assert txt.startswith("Cannot extract PDF data:") or txt.startswith("Cannot open PDF:")


# ── TC-IMG-43 ────────────────────────────────────────────────────────────────

def test_TC_IMG_43_non_pdf_data_not_openable_message(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_encap_pdf(payload="not_pdf"))
    assert p._image_label.text().startswith("Cannot open PDF:")


# ── TC-IMG-44 ────────────────────────────────────────────────────────────────

def test_TC_IMG_44_pdf_opens_but_no_pages(qtbot, monkeypatch):
    class _EmptyDoc:
        def __iter__(self):
            return iter(())

        def close(self):
            pass

    monkeypatch.setattr(main.fitz, "open", lambda *a, **k: _EmptyDoc())
    p = _panel(qtbot)
    p.load_dataset(ds_encap_pdf(pages=1))
    assert p._image_label.text() == "PDF contains no renderable pages."


# ── TC-IMG-45 (EXPECTED-FAIL S1) ────────────────────────────────────────────

@pytest.mark.xfail(
    strict=True,
    reason="SRS-029 Known deviation / finding S1: the per-page rasterise loop is "
    "outside any try, so a failure on one page propagates out of load_dataset "
    "and doc.close() is skipped, leaking the MuPDF document and aborting the "
    "rest of the load. Target after fix: per-page failures are caught, the "
    "document is closed on every path, and the panel shows an in-place message.",
)
def test_TC_IMG_45_pdf_page_render_failure_guarded(qtbot, monkeypatch):
    import pymupdf

    real_get_pixmap = pymupdf.Page.get_pixmap
    seen = {"n": 0}

    def flaky(self, *a, **k):
        seen["n"] += 1
        if seen["n"] == 2:
            raise RuntimeError("page 2 boom")
        return real_get_pixmap(self, *a, **k)

    monkeypatch.setattr(pymupdf.Page, "get_pixmap", flaky)
    p = _panel(qtbot)
    p.load_dataset(ds_encap_pdf(pages=3))    # target: does not raise
    assert "PDF" in p._image_label.text() or p._image_label.text().startswith("Cannot")


# ── TC-IMG-46 ────────────────────────────────────────────────────────────────

def test_TC_IMG_46_viewport_fit_aspect_smooth_centred(qtbot, monkeypatch):
    from PyQt6.QtGui import QPixmap
    from PyQt6.QtCore import Qt

    calls = []
    real = QPixmap.scaled

    def spy(self, *a, **k):
        calls.append((a, k))
        return real(self, *a, **k)

    monkeypatch.setattr(QPixmap, "scaled", spy)

    arr = np.zeros((200, 100), dtype=np.uint16)   # H x W, 1:2
    ds = _mono(arr, "MONOCHROME2", bits=16)
    p = _panel(qtbot, size=(300, 300))
    p.show()
    qtbot.waitExposed(p)
    p.load_dataset(ds)

    assert calls, "QPixmap.scaled was never called"
    args = calls[-1][0]
    assert Qt.AspectRatioMode.KeepAspectRatio in args
    assert Qt.TransformationMode.SmoothTransformation in args

    disp = p._image_label.pixmap()
    vp = p._scroll.viewport().size()
    assert disp.width() <= vp.width() and disp.height() <= vp.height()
    assert disp.height() == pytest.approx(2 * disp.width(), abs=2)
    assert p._image_label.alignment() == Qt.AlignmentFlag.AlignCenter


# ── TC-IMG-47 ────────────────────────────────────────────────────────────────

def test_TC_IMG_47_resize_rescales_displayed_frame(qtbot):
    from PyQt6.QtGui import QResizeEvent
    from PyQt6.QtCore import QSize
    p = _panel(qtbot, size=(200, 200))
    p.show()
    qtbot.waitExposed(p)
    p.load_dataset(ds_monochrome2())
    before = p._image_label.pixmap().size()
    p.resize(500, 500)
    p.resizeEvent(QResizeEvent(QSize(500, 500), QSize(200, 200)))
    after = p._image_label.pixmap().size()
    assert after != before


# ── TC-IMG-48 ────────────────────────────────────────────────────────────────

def test_TC_IMG_48_frame_change_redisplays_at_current_viewport(qtbot):
    from PyQt6.QtGui import QResizeEvent
    from PyQt6.QtCore import QSize
    p = _panel(qtbot, size=(200, 200))
    p.show()
    qtbot.waitExposed(p)
    p.load_dataset(ds_multiframe_gray(3))
    p.resize(480, 480)
    p.resizeEvent(QResizeEvent(QSize(480, 480), QSize(200, 200)))
    p._next_frame()
    disp = p._image_label.pixmap().size()
    vp = p._scroll.viewport().size()
    assert disp.width() <= vp.width() and disp.height() <= vp.height()
    assert max(disp.width(), disp.height()) > 200   # scaled to the new viewport


# ── TC-IMG-49 ────────────────────────────────────────────────────────────────

def test_TC_IMG_49_resize_with_no_frame_no_raise(qtbot):
    from PyQt6.QtGui import QResizeEvent
    from PyQt6.QtCore import QSize
    p = _panel(qtbot)
    p.resizeEvent(QResizeEvent(QSize(300, 300), QSize(400, 400)))   # no raise


# ── TC-IMG-50 ────────────────────────────────────────────────────────────────

def test_TC_IMG_50_placeholder_styling_removed_after_frame(qtbot):
    p = _panel(qtbot)
    assert "gray" in p._image_label.styleSheet()
    p.load_dataset(ds_monochrome2())
    assert p._image_label.styleSheet() == ""


# ── TC-IMG-56 ────────────────────────────────────────────────────────────────

def test_TC_IMG_56_ybr_full_classed_colour_wl_hidden(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_ybr())
    assert p._is_color is True
    assert _hidden(p._wl_widget)
    assert not p._image_label.pixmap().isNull()


# ── TC-IMG-51 (EXPECTED-FAIL M3, conditional) ───────────────────────────────

@pytest.mark.medical_correctness
@pytest.mark.xfail(
    reason="SRS-024 Known deviation 1 / finding M3: the YBR->RGB conversion "
    "import path is pydicom-2 only; on pydicom 3 it moved to pydicom.pixels and "
    "the bare 'except: pass' swallows the failure, so false colour is shown with "
    "no message. Target after fix: module-scope import with a pydicom.pixels "
    "fallback, an error shown on failure, and read-back pixels match the RGB "
    "equivalents of the YBR input. Outcome is pydicom-version dependent.",
    strict=False,
)
def test_TC_IMG_51_ybr_to_rgb_conversion_correct(qtbot):
    # YBR_FULL encoding of pure red (255,0,0) is approx (76, 85, 255). If the
    # conversion runs it reads back as red; if it is swallowed the raw YBR bytes
    # render as a blue-ish pixel.
    arr = np.empty((8, 8, 3), dtype=np.uint8)
    arr[..., 0], arr[..., 1], arr[..., 2] = 76, 85, 255
    ds = ds_min()
    _apply_pixels(ds, arr, "YBR_FULL", bits=8, samples=3)
    p = _panel(qtbot)
    p.load_dataset(ds)
    c = p._pixmaps[0].toImage().pixelColor(0, 0)
    assert c.red() > 200 and c.green() < 60 and c.blue() < 60


# ── TC-IMG-54 ────────────────────────────────────────────────────────────────

def test_TC_IMG_54_palette_colour_classed_colour_wl_hidden(qtbot):
    p = _panel(qtbot)
    p.load_dataset(ds_palette())
    assert p._is_color is True
    assert _hidden(p._wl_widget)


# ── TC-IMG-52 (EXPECTED-FAIL M2) ────────────────────────────────────────────

@pytest.mark.medical_correctness
@pytest.mark.xfail(
    strict=True,
    reason="SRS-024 Known deviation 2 / finding M2: the palette colour LUT is "
    "never applied; the 2-D index array falls through array_to_qpixmap to "
    "Format_Grayscale8 so the read-back pixel is the raw palette index as grey, "
    "not the LUT colour. Target after fix: apply_color_lut(arr, ds) runs for "
    "PALETTE COLOR before the renderer and the read-back pixel equals the LUT "
    "colour.",
)
def test_TC_IMG_52_palette_lut_applied(qtbot):
    ds = ds_palette()
    # Red LUT maps index -> pure red ramp; green/blue LUT are zero so index N
    # should render as (N-ish, 0, 0), i.e. clearly not grey.
    n = 256
    ds.RedPaletteColorLookupTableData = np.arange(n, dtype=np.uint16).tobytes()
    ds.GreenPaletteColorLookupTableData = np.zeros(n, dtype=np.uint16).tobytes()
    ds.BluePaletteColorLookupTableData = np.zeros(n, dtype=np.uint16).tobytes()
    p = _panel(qtbot)
    p.load_dataset(ds)
    img = p._pixmaps[0].toImage()
    c = img.pixelColor(7, 7)                 # a high palette index
    assert c.green() == 0 and c.blue() == 0
    assert c.red() != c.green()              # colour, not grey


# ── TC-IMG-53 (EXPECTED-FAIL M1) ────────────────────────────────────────────

@pytest.mark.medical_correctness
@pytest.mark.xfail(
    strict=True,
    reason="SRS-024 Known deviation 3 / SRS-027 deviation 2 / finding M1: "
    "RescaleSlope/RescaleIntercept are never applied, so a CT window "
    "(centre 40, width 400 HU) is applied to raw stored values (~1064) and the "
    "image renders in the wrong value space. Target after fix: slope*arr+intercept "
    "(or apply_modality_lut) is applied once at load, before _raw_frames, so the "
    "window operates in rescaled (Hounsfield) units.",
)
def test_TC_IMG_53_rescale_slope_intercept_applied(qtbot):
    # Stored ramp 0..2048; intercept -1024 -> HU range -1024..1024. A HU window
    # of centre 40 / width 400 covers HU [-160, 240] i.e. stored [864, 1264].
    arr = np.linspace(0, 2048, 64).reshape(8, 8)
    ds = _mono(arr, "MONOCHROME2", bits=16)
    ds.RescaleIntercept = -1024
    ds.RescaleSlope = 1
    ds.WindowCenter = 40
    ds.WindowWidth = 400
    p = _panel(qtbot)
    p.load_dataset(ds)
    # The frame the window is applied to must be in HU space (contains negatives).
    assert p._raw_frames[0].min() < 0
