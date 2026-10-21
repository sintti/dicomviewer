"""TEST_CASES §3.3 — Rendering math (Unit; QApplication for QPixmap, no widget).

``array_to_qpixmap(arr, wc, ww, is_color)`` — main.py.

TC-A2P-01 .. TC-A2P-10.
"""

from __future__ import annotations

import numpy as np
import pytest
from PySide6.QtGui import QImage

from pydicom import Dataset

from dicomviewer.compat import apply_modality_lut
from dicomviewer.render.pixmap import apply_rescale, array_to_qpixmap, window_to_uint8

pytestmark = pytest.mark.usefixtures("qapp")


def _gray_readback(pixmap):
    """Return a (H, W) list-of-lists of the 8-bit luma from a grayscale pixmap."""
    img = pixmap.toImage()
    w, h = img.width(), img.height()
    return [[img.pixelColor(x, y).red() for x in range(w)] for y in range(h)]


# ── TC-A2P-01 ────────────────────────────────────────────────────────────────

def test_TC_A2P_01_windowing_endpoints_and_clamping():
    """TC-A2P-01 — grayscale windowing endpoints and clamping (AC-026-3)."""
    wc, ww = 1000, 400
    arr = np.array([[800, 1000, 1200, 600, 1400]], dtype=np.int16)
    px = array_to_qpixmap(arr, wc, ww, False)
    row = _gray_readback(px)[0]
    assert row[0] == 0                      # wc - ww/2  -> 0
    assert row[2] == 255                    # wc + ww/2  -> 255
    assert row[1] in (126, 127, 128)        # midpoint   -> ~127/128
    assert row[3] == 0                      # below range, clamped
    assert row[4] == 255                    # above range, clamped


# ── TC-A2P-02 ────────────────────────────────────────────────────────────────

def test_TC_A2P_02_zero_width_no_divide_by_zero():
    """TC-A2P-02 — zero width: divisor floored at 1, valid pixmap, no exception (AC-026-4, M5)."""
    arr = np.array([[500, 500, 500]], dtype=np.int16)
    px = array_to_qpixmap(arr, 500, 0, False)
    assert not px.isNull()
    assert (px.width(), px.height()) == (3, 1)
    assert _gray_readback(px)[0] == [0, 0, 0]


# ── TC-A2P-03 ────────────────────────────────────────────────────────────────

def test_TC_A2P_03_rgb_branch_keeps_channel_order():
    """TC-A2P-03 — 3-channel array takes the RGB branch and keeps channel order (AC-023-3/AC-024-5)."""
    arr = np.zeros((4, 6, 3), dtype=np.uint8)
    arr[0, 0] = (255, 0, 0)
    arr[0, 1] = (0, 255, 0)
    arr[0, 2] = (0, 0, 255)
    px = array_to_qpixmap(arr, 0, 1, True)
    assert (px.width(), px.height()) == (6, 4)      # W x H
    img = px.toImage()
    assert (img.pixelColor(0, 0).red(), img.pixelColor(0, 0).green(),
            img.pixelColor(0, 0).blue()) == (255, 0, 0)
    assert (img.pixelColor(1, 0).red(), img.pixelColor(1, 0).green(),
            img.pixelColor(1, 0).blue()) == (0, 255, 0)
    assert (img.pixelColor(2, 0).red(), img.pixelColor(2, 0).green(),
            img.pixelColor(2, 0).blue()) == (0, 0, 255)


# ── TC-A2P-04 ────────────────────────────────────────────────────────────────

@pytest.mark.medical_correctness
def test_TC_A2P_04_single_channel_on_colour_branch():
    """TC-A2P-04 — single-channel array + is_color=True. The colour branch must reject it."""
    arr = np.zeros((4, 6), dtype=np.uint8)
    with pytest.raises(Exception):
        array_to_qpixmap(arr, 0, 1, True)


# ── TC-A2P-05 ────────────────────────────────────────────────────────────────

def test_TC_A2P_05_output_dimensions_match_input():
    """TC-A2P-05 — output pixmap dimensions match input for both branches (AC-023-1)."""
    gray = array_to_qpixmap(np.zeros((30, 40), dtype=np.int16), 0, 1, False)
    rgb = array_to_qpixmap(np.zeros((30, 40, 3), dtype=np.uint8), 0, 1, True)
    assert (gray.width(), gray.height()) == (40, 30)
    assert (rgb.width(), rgb.height()) == (40, 30)


# ── TC-A2P-06 (non-gating perf guard) ────────────────────────────────────────

class _SpyArray(np.ndarray):
    dtypes: list = []

    def astype(self, dtype, *a, **k):
        type(self).dtypes.append(np.dtype(dtype))
        return np.ndarray.astype(self, dtype, *a, **k)


def test_TC_A2P_06_float32_intermediates_perf_guard():
    """TC-A2P-06 — float32, not float64, intermediates. Guards against float64 intermediates.

    A float frame is windowed in float32. An integer frame of up to 16 bits is
    not cast at all: it is windowed through a lookup table (audit P2 item 13).
    """
    _SpyArray.dtypes = []
    arr = np.zeros((512, 512), dtype=np.float64).view(_SpyArray)
    array_to_qpixmap(arr, 1000, 400, False)
    assert np.dtype(np.float32) in _SpyArray.dtypes
    assert np.dtype(np.float64) not in _SpyArray.dtypes

    _SpyArray.dtypes = []
    arr = np.zeros((512, 512), dtype=np.int16).view(_SpyArray)
    array_to_qpixmap(arr, 1000, 400, False)
    assert _SpyArray.dtypes == []


# ── TC-A2P-07 .. 09 : lookup-table windowing and integer rescale (audit P2 item 13)

def _reference_window(arr, wc, ww):
    """The per-pixel float32 windowing the lookup table replaces."""
    lo, hi = wc - ww / 2.0, wc + ww / 2.0
    scale = np.float32(255.0 / max(hi - lo, 1))
    return np.clip((arr.astype(np.float32) - np.float32(lo)) * scale, 0, 255).astype(np.uint8)


@pytest.mark.parametrize("dtype", [np.uint8, np.int8, np.uint16, np.int16])
@pytest.mark.parametrize("wc,ww", [(40.0, 400.0), (-500.0, 1.0), (1000.5, 0.0), (0.0, 70000.0)])
def test_TC_A2P_07_lookup_table_gives_the_same_bytes(dtype, wc, ww):
    """TC-A2P-07 — the table path is a speed-up only: every byte is unchanged."""
    info = np.iinfo(dtype)
    arr = np.random.default_rng(7).integers(info.min, info.max, (61, 67), dtype=dtype,
                                            endpoint=True)
    assert np.array_equal(window_to_uint8(arr, wc, ww), _reference_window(arr, wc, ww))


def _rescale_ds(slope, intercept):
    ds = Dataset()
    ds.RescaleSlope = slope
    ds.RescaleIntercept = intercept
    return ds


@pytest.mark.parametrize("dtype,low,high,slope,intercept,expected", [
    (np.uint16, 0, 4095, 1, -1024, np.int16),         # 12-bit CT
    (np.int16, -1000, 1000, 2, 0, np.int16),
    (np.uint16, 0, 65535, 1, 0, np.uint16),           # identity: returned as it is
    (np.uint16, 0, 65535, 16, -1024, np.int32),       # 65535 * 16 needs 32 bits
    (np.int16, -32768, 32767, 1, -1024, np.int32),    # max - min would overflow int16
])
def test_TC_A2P_08_integral_rescale_stays_integer_and_exact(
        dtype, low, high, slope, intercept, expected):
    """TC-A2P-08 — same values as pydicom's float64 rescale, in an integer type."""
    arr = np.random.default_rng(8).integers(low, high, (40, 40), dtype=dtype,
                                            endpoint=True)
    ds = _rescale_ds(slope, intercept)
    got = apply_rescale(arr, ds)
    assert got.dtype == expected
    assert np.array_equal(got, apply_modality_lut(arr, ds))
    if expected is not dtype:
        assert int(got.max()) - int(got.min()) == int((got.max() - got).max())   # no overflow


@pytest.mark.parametrize("ds_kwargs,arr", [
    (dict(slope=1, intercept=-1024), np.arange(16, dtype=np.float32)),
    (dict(slope=0.5, intercept=0), np.arange(16, dtype=np.int32)),
])
def test_TC_A2P_09_other_rescales_go_to_pydicom(ds_kwargs, arr):
    """TC-A2P-09 — float data, and 32-bit integers with a fractional rescale,
    are pydicom's, unchanged; and an integer-rescaled CT renders exactly as
    its float64 version did."""
    ds = _rescale_ds(ds_kwargs["slope"], ds_kwargs["intercept"])
    got = apply_rescale(arr, ds)
    expected = apply_modality_lut(arr, ds)
    assert got.dtype == expected.dtype and np.array_equal(got, expected)

    ct = np.random.default_rng(9).integers(0, 4096, (33, 35), dtype=np.uint16)
    ct_ds = _rescale_ds(1, -1024)
    fast = array_to_qpixmap(apply_rescale(ct, ct_ds), 40.0, 400.0, False).toImage()
    slow = array_to_qpixmap(apply_modality_lut(ct, ct_ds), 40.0, 400.0, False).toImage()
    assert fast == slow


# ── TC-A2P-10 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("dtype", [np.uint8, np.uint16, np.int16])
@pytest.mark.parametrize("slope,intercept", [(0.5, 0), (1, -0.5), (2.5, -1024.25)])
def test_TC_A2P_10_fractional_rescale_is_float32(dtype, slope, intercept):
    """TC-A2P-10 — a fractional rescale of 8/16-bit data is float32 (audit P2
    item 14): half of pydicom's float64, and the same values to float32 precision."""
    info = np.iinfo(dtype)
    arr = np.random.default_rng(10).integers(info.min, info.max, (40, 40), dtype=dtype,
                                             endpoint=True)
    ds = _rescale_ds(slope, intercept)
    got = apply_rescale(arr, ds)
    assert got.dtype == np.float32
    np.testing.assert_allclose(got, apply_modality_lut(arr, ds), rtol=1e-6, atol=1e-3)
