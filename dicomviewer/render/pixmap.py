"""Frame windowing and numpy-to-QPixmap conversion."""

import math
from collections import OrderedDict

import numpy as np
from pydicom.multival import MultiValue

from PyQt6.QtGui import QPixmap, QImage

from dicomviewer.compat import apply_color_lut, apply_modality_lut


def _window_value(v) -> float | None:
    """First usable number from a WindowCenter/WindowWidth attribute, else None.

    Multi-valued windows are DICOM MultiValue/list; a bare ``str`` is not a
    conformant value here, so it is rejected rather than parsed (taking its first
    character, as an ``__iter__`` check would) or silently mis-read.
    """
    if isinstance(v, (MultiValue, list, tuple)):
        v = v[0] if len(v) else None
    if v is None or isinstance(v, (str, bytes)):
        return None
    try:
        number = float(v)
    except (TypeError, ValueError):
        return None
    # A NaN or infinite window cannot place the sliders; the caller falls back
    # to the image's own range instead.
    return number if math.isfinite(number) else None


def _palette_to_rgb8(arr: np.ndarray, ds) -> np.ndarray:
    """Expand PALETTE COLOR indices to an 8-bit RGB frame via the dataset's LUT."""
    rgb = apply_color_lut(arr, ds)
    if rgb.dtype == np.uint8:
        return rgb
    # 16-bit LUT entries. The descriptor's declared bit depth is unreliable in the
    # wild (files declare 16 while only populating the low byte), so scale by the
    # LUT's actual peak, which is correct for both conventions.
    peak = int(rgb.max()) if rgb.size else 0
    if peak > 255:
        rgb = rgb.astype(np.float32) * (255.0 / peak)
    return rgb.astype(np.uint8)


#: Most memory the rendered frames of one image may hold. Stepping through a
#: long multi-frame series keeps the frames it has shown, so going back is
#: instant, but only up to this; the least recently shown go first.
MAX_CACHED_PIXMAP_BYTES = 256 * 1024 * 1024


def _pixmap_bytes(pixmap: QPixmap) -> int:
    return pixmap.width() * pixmap.height() * max(pixmap.depth(), 8) // 8


class _FramePixmaps:
    """Lazily windowed, per-frame pixmap cache.

    Windowing and encoding a frame is the expensive part of the display path, so
    frames are rendered on first access and kept. A window/level change replaces
    the whole cache, which means only the frame actually on screen is re-rendered
    rather than every frame in the series on every slider tick.

    The cache holds at most ``MAX_CACHED_PIXMAP_BYTES``, dropping the least
    recently shown frames first, and always keeps the one just rendered.

    Behaves as a read-only sequence of QPixmap so callers can index it directly.
    """

    def __init__(self, frames: list[np.ndarray], wc: float, ww: float, is_color: bool,
                 invert_pivot=None):
        self._frames = frames
        self._wc = wc
        self._ww = ww
        self._is_color = is_color
        self._invert_pivot = invert_pivot
        self._cache: OrderedDict[int, QPixmap] = OrderedDict()
        self._cached_bytes = 0

    def __len__(self) -> int:
        return len(self._frames)

    def __getitem__(self, index: int) -> QPixmap:
        if index < 0:
            index += len(self._frames)
        if not 0 <= index < len(self._frames):
            raise IndexError(index)
        pixmap = self._cache.get(index)
        if pixmap is not None:
            self._cache.move_to_end(index)
            return pixmap
        pixmap = array_to_qpixmap(
            self._frames[index], self._wc, self._ww, self._is_color,
            self._invert_pivot)
        self._cache[index] = pixmap
        self._cached_bytes += _pixmap_bytes(pixmap)
        while self._cached_bytes > MAX_CACHED_PIXMAP_BYTES and len(self._cache) > 1:
            _, evicted = self._cache.popitem(last=False)
            self._cached_bytes -= _pixmap_bytes(evicted)
        return pixmap


def apply_rescale(arr: np.ndarray, ds) -> np.ndarray:
    """The Modality LUT (Rescale Slope/Intercept), kept in integers when it can be.

    pydicom returns float64 for any rescale, even slope 1 and intercept 0, which
    is eight bytes a pixel and rules out the lookup-table windowing below. A
    whole-number slope and intercept on integer data give whole-number results,
    so those are computed exactly in the smallest signed integer type that holds
    them. (The MONOCHROME1 inversion needs no room here: it is applied while
    windowing, in a wider type, not to these values.)
    Everything else -- a fractional rescale, a Modality LUT Sequence, float
    pixel data -- goes to pydicom unchanged.
    """
    if (arr.dtype.kind not in "iu" or "ModalityLUTSequence" in ds
            or "RescaleSlope" not in ds or "RescaleIntercept" not in ds):
        return apply_modality_lut(arr, ds)
    slope = _window_value(ds.RescaleSlope)
    intercept = _window_value(ds.RescaleIntercept)
    if (slope is None or intercept is None or slope == 0
            or not slope.is_integer() or not intercept.is_integer()):
        return apply_modality_lut(arr, ds)
    if arr.size == 0:
        return apply_modality_lut(arr, ds)
    slope, intercept = int(slope), int(intercept)
    if slope == 1 and intercept == 0:
        return arr
    ends = sorted((int(arr.min()) * slope + intercept,
                   int(arr.max()) * slope + intercept))
    for dtype in (np.int16, np.int32):
        info = np.iinfo(dtype)
        if info.min <= ends[0] and ends[1] <= info.max:
            wide = arr.astype(np.int64 if dtype is np.int32 else np.int32)
            wide *= slope
            wide += intercept
            return wide.astype(dtype)
    return apply_modality_lut(arr, ds)


def _window_float(arr: np.ndarray, lo: float, scale: np.float32) -> np.ndarray:
    # float32 is ample for an 8-bit result; one buffer, worked on in place.
    out = arr.astype(np.float32)
    out -= np.float32(lo)
    out *= scale
    np.clip(out, 0, 255, out=out)
    return out.astype(np.uint8)


def inverted(arr: np.ndarray, pivot) -> np.ndarray:
    """``pivot - arr``, the MONOCHROME1 inversion, without overflowing.

    Integer data is widened first: ``max - min`` of a signed 16-bit image can
    need 17 bits. Float data keeps its type, as the inversion always did.
    """
    if arr.dtype.kind in "iu":
        return np.int64(pivot) - arr.astype(np.int64)
    return arr.dtype.type(pivot) - arr


def window_to_uint8(arr: np.ndarray, wc: float, ww: float,
                    invert_pivot=None) -> np.ndarray:
    """Map a grayscale frame through the window onto 0..255.

    Integer frames of up to 16 bits go through a lookup table over every value
    their type can hold: windowing 65,536 codes and indexing with them is about
    four times faster on a large frame than windowing every pixel, and gives
    the same bytes, since each code is windowed by the same float32 arithmetic.

    With *invert_pivot*, the frame holds MONOCHROME1 stored values and each is
    windowed as ``invert_pivot - value``. Inverting here rather than in the
    decoded data means the image is never held twice: on the table path the
    inversion is applied to the 65,536 codes, otherwise to one frame at a time
    while it is drawn.
    """
    lo = wc - ww / 2.0
    hi = wc + ww / 2.0
    scale = np.float32(255.0 / max(hi - lo, 1))
    if arr.dtype.kind in "iu" and arr.dtype.itemsize <= 2:
        unsigned = np.dtype(f"u{arr.dtype.itemsize}")
        codes = np.arange(1 << (8 * arr.dtype.itemsize), dtype=unsigned).view(arr.dtype)
        if invert_pivot is not None:
            codes = inverted(codes, invert_pivot)
        lut = _window_float(codes, lo, scale)
        return lut[arr.view(unsigned)]
    if invert_pivot is not None:
        arr = inverted(arr, invert_pivot)
    return _window_float(arr, lo, scale)


def array_to_qpixmap(arr: np.ndarray, wc: float, ww: float, is_color: bool,
                     invert_pivot=None) -> QPixmap:
    """Convert a numpy frame array to a QPixmap applying window/level for grayscale.

    *invert_pivot* is the MONOCHROME1 inversion's reference; see
    :func:`window_to_uint8`.
    """
    if is_color:
        arr8 = np.ascontiguousarray(arr.astype(np.uint8, copy=False))
        h, w = arr8.shape[:2]
        if arr8.ndim != 3 or arr8.shape[2] != 3:
            raise ValueError(
                f"colour frame must be (H, W, 3), got shape {arr8.shape}")
        img = QImage(arr8.data, w, h, w * 3, QImage.Format.Format_RGB888)
    else:
        arr8 = np.ascontiguousarray(window_to_uint8(arr, wc, ww, invert_pivot))
        h, w = arr8.shape
        img = QImage(arr8.data, w, h, w, QImage.Format.Format_Grayscale8)

    # The QImage only borrows arr8's memory; the copy gives the pixmap its own.
    return QPixmap.fromImage(img.copy())
