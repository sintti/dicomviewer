"""Frame windowing and numpy-to-QPixmap conversion."""

import math
from collections import OrderedDict

import numpy as np
from pydicom.multival import MultiValue

from PySide6.QtGui import QPixmap, QImage

from dicomviewer.compat import apply_color_lut, apply_modality_lut


def window_value(v) -> float | None:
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


def palette_to_rgb8(arr: np.ndarray, ds) -> np.ndarray:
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


def colour_to_uint8(arr: np.ndarray, ds) -> np.ndarray:
    """Scale colour samples wider than 8 bits onto 0..255.

    Cast straight to uint8, a 16-bit sample keeps only its low byte, which
    paints as noise. Integer samples are scaled from their Bits Stored range,
    rounded exactly; float samples from their own maximum.
    """
    if arr.dtype == np.uint8:
        return arr
    if arr.dtype.kind in "iu":
        try:
            bits = int(getattr(ds, "BitsStored", 0)) or arr.dtype.itemsize * 8
        except (TypeError, ValueError):
            bits = arr.dtype.itemsize * 8
        bits = max(1, min(bits, arr.dtype.itemsize * 8, 32))
        peak = (1 << bits) - 1
        wide = np.clip(arr, 0, peak).astype(np.uint64)
        return ((wide * 255 + peak // 2) // peak).astype(np.uint8)
    peak = float(np.nanmax(arr)) if arr.size else 0.0
    scale = 255.0 / peak if peak > 0 else 0.0
    return np.clip(np.nan_to_num(arr.astype(np.float32)) * scale, 0, 255).astype(np.uint8)


#: How much rendered frame data one series keeps for revisiting. Frames past it
#: are dropped least recently viewed first and rendered again if they come back,
#: so scrolling a long cine holds a few hundred megabytes, not every frame.
FRAME_CACHE_BUDGET_BYTES = 256 << 20


def _pixmap_bytes(pixmap: QPixmap) -> int:
    return pixmap.width() * pixmap.height() * max(pixmap.depth(), 8) // 8


class FramePixmaps:
    """Lazily windowed, per-frame pixmap cache.

    Windowing and encoding a frame is the expensive part of the display path, so
    frames are rendered on first access and kept, up to FRAME_CACHE_BUDGET_BYTES;
    past it the least recently viewed frames are dropped, though never the one
    just asked for. A window/level change replaces the whole cache, which means
    only the frame actually on screen is re-rendered rather than every frame in
    the series on every slider tick.

    Behaves as a read-only sequence of QPixmap so callers can index it directly.
    """

    def __init__(self, frames: list[np.ndarray], wc: float, ww: float, is_color: bool,
                 voi=None):
        self._frames = frames
        self._wc = wc
        self._ww = ww
        self._is_color = is_color
        self._voi = voi
        self._cache: OrderedDict[int, QPixmap] = OrderedDict()
        self._bytes = 0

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
            self._frames[index], self._wc, self._ww, self._is_color, self._voi)
        self._cache[index] = pixmap
        self._bytes += _pixmap_bytes(pixmap)
        while self._bytes > FRAME_CACHE_BUDGET_BYTES and len(self._cache) > 1:
            _, dropped = self._cache.popitem(last=False)
            self._bytes -= _pixmap_bytes(dropped)
        return pixmap


def apply_rescale(arr: np.ndarray, ds) -> np.ndarray:
    """The Modality LUT (Rescale Slope/Intercept), in the smallest type that holds it.

    pydicom returns float64 for any rescale, even slope 1 and intercept 0: eight
    bytes a pixel, and no lookup-table windowing. On integer data instead:

    - a whole-number slope and intercept give whole-number results, computed
      exactly in the smallest signed integer type that holds them, the
      intermediate product and the MONOCHROME1 inversion (max - value) too;
    - a fractional one is computed in float32, which holds every value of a
      16-bit pixel exactly and is ample for an image windowed to 8 bits.

    Each is worked in one output buffer. A Modality LUT Sequence, float pixel
    data, or 32-bit integers with a fractional rescale go to pydicom unchanged.
    """
    if (arr.dtype.kind not in "iu" or arr.size == 0 or "ModalityLUTSequence" in ds
            or "RescaleSlope" not in ds or "RescaleIntercept" not in ds):
        return apply_modality_lut(arr, ds)
    slope = window_value(ds.RescaleSlope)
    intercept = window_value(ds.RescaleIntercept)
    if slope is None or intercept is None or slope == 0:
        return apply_modality_lut(arr, ds)

    if slope.is_integer() and intercept.is_integer():
        slope, intercept = int(slope), int(intercept)
        if slope == 1 and intercept == 0:
            return arr
        low, high = int(arr.min()), int(arr.max())
        products = (low * slope, high * slope)
        ends = sorted(p + intercept for p in products)
        for dtype in (np.int16, np.int32):
            info = np.iinfo(dtype)
            if (all(info.min <= v <= info.max for v in (low, high, *products, *ends))
                    and ends[1] - ends[0] <= info.max):
                out = arr.astype(dtype)
                # Every value fits by the checks above, so the unsafe casts
                # back into the output type cannot wrap.
                np.multiply(out, slope, out=out, casting="unsafe")
                np.add(out, intercept, out=out, casting="unsafe")
                return out
        return apply_modality_lut(arr, ds)

    if arr.dtype.itemsize <= 2:
        out = arr.astype(np.float32)
        out *= np.float32(slope)
        out += np.float32(intercept)
        return out
    return apply_modality_lut(arr, ds)


def _window_float(arr: np.ndarray, lo: float, scale: np.float32) -> np.ndarray:
    # float32 is ample for an 8-bit result; one buffer, worked on in place.
    out = arr.astype(np.float32)
    out -= np.float32(lo)
    out *= scale
    np.clip(out, 0, 255, out=out)
    return out.astype(np.uint8)


def _window_scale(wc: float, ww: float) -> tuple[float, np.float32]:
    lo = wc - ww / 2.0
    hi = wc + ww / 2.0
    return lo, np.float32(255.0 / max(hi - lo, 1))


def window_pixels(arr: np.ndarray, wc: float, ww: float, voi=None) -> np.ndarray:
    """A few values through the VOI LUT and the window, as
    :func:`window_to_uint8` maps them, without its table over every code.

    The arithmetic is the table's, value by value, so a value comes out as
    the same grey it is drawn in: the pixel probe reads it this way (SRS-077).
    """
    lo, scale = _window_scale(wc, ww)
    if voi is not None:
        arr = voi.apply(arr)
    return _window_float(arr, lo, scale)


def window_to_uint8(arr: np.ndarray, wc: float, ww: float, voi=None) -> np.ndarray:
    """Map a grayscale frame through the window onto 0..255.

    With a *voi* (a :class:`dicomviewer.render.voi.VoiLut`) the frame goes
    through the VOI LUT first, and the window is over the LUT's output.

    Integer frames of up to 16 bits go through a lookup table over every value
    their type can hold: windowing 65,536 codes and indexing with them is about
    four times faster on a large frame than windowing every pixel, and gives
    the same bytes, since each code is windowed by the same float32 arithmetic.
    The VOI LUT is folded into that table, so it costs nothing per pixel.
    """
    lo, scale = _window_scale(wc, ww)
    if arr.dtype.kind in "iu" and arr.dtype.itemsize <= 2:
        unsigned = np.dtype(f"u{arr.dtype.itemsize}")
        codes = np.arange(1 << (8 * arr.dtype.itemsize), dtype=unsigned)
        codes = codes.view(arr.dtype)
        if voi is not None:
            codes = voi.apply(codes)
        lut = _window_float(codes, lo, scale)
        return lut[arr.view(unsigned)]
    if voi is not None:
        arr = voi.apply(arr)
    return _window_float(arr, lo, scale)


def array_to_qpixmap(arr: np.ndarray, wc: float, ww: float, is_color: bool,
                     voi=None) -> QPixmap:
    """Convert a numpy frame array to a QPixmap applying window/level for grayscale."""
    return QPixmap.fromImage(array_to_qimage(arr, wc, ww, is_color, voi))


def array_to_qimage(arr: np.ndarray, wc: float, ww: float, is_color: bool,
                    voi=None) -> QImage:
    """Convert a numpy frame array to an 8-bit QImage, windowed if grayscale.

    The image owns its pixels. Grayscale frames come back as ``Format_Grayscale8``
    and colour frames as ``Format_RGB888``, which is what an exported PNG keeps:
    a pixmap would have been converted to the screen's 32-bit format on the way.
    """
    if is_color:
        arr8 = np.ascontiguousarray(arr.astype(np.uint8, copy=False))
        h, w = arr8.shape[:2]
        if arr8.ndim != 3 or arr8.shape[2] != 3:
            raise ValueError(
                f"colour frame must be (H, W, 3), got shape {arr8.shape}")
        img = QImage(arr8.data, w, h, w * 3, QImage.Format.Format_RGB888)
    else:
        arr8 = np.ascontiguousarray(window_to_uint8(arr, wc, ww, voi))
        h, w = arr8.shape
        img = QImage(arr8.data, w, h, w, QImage.Format.Format_Grayscale8)

    # The QImage only borrows arr8's memory; the copy is what owns its pixels.
    return img.copy()
