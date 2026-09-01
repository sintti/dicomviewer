"""TEST_CASES §3.3 — Rendering math (Unit; QApplication for QPixmap, no widget).

``array_to_qpixmap(arr, wc, ww, is_color)`` — main.py.

TC-A2P-01 .. TC-A2P-06.
"""

from __future__ import annotations

import numpy as np
import pytest
from PyQt6.QtGui import QImage

from main import array_to_qpixmap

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
@pytest.mark.xfail(strict=True, reason="SRS-024 Known deviation 2 / finding M2: a single-channel "
                   "array on the colour branch is painted as grayscale indices instead of being "
                   "rejected. Target after fix: the function raises/rejects.")
def test_TC_A2P_04_single_channel_on_colour_branch():
    """TC-A2P-04 — single-channel array + is_color=True. Asserts the post-fix target; xfail today."""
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


@pytest.mark.xfail(strict=True, reason="finding P3 (non-functional, Phase 7, not release-gating): "
                   "grayscale windowing casts to float64. Target after fix: np.float32.")
def test_TC_A2P_06_float32_intermediates_perf_guard():
    """TC-A2P-06 — float32, not float64, intermediates. Asserts the post-fix target; xfail today."""
    _SpyArray.dtypes = []
    arr = np.zeros((512, 512), dtype=np.int16).view(_SpyArray)
    array_to_qpixmap(arr, 1000, 400, False)
    assert np.dtype(np.float32) in _SpyArray.dtypes
    assert np.dtype(np.float64) not in _SpyArray.dtypes
