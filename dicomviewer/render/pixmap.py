"""Frame windowing and numpy-to-QPixmap conversion."""

import numpy as np
from pydicom.multival import MultiValue

from PyQt6.QtGui import QPixmap, QImage

from dicomviewer.compat import apply_color_lut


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
        return float(v)
    except (TypeError, ValueError):
        return None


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


class _FramePixmaps:
    """Lazily windowed, per-frame pixmap cache.

    Windowing and encoding a frame is the expensive part of the display path, so
    frames are rendered on first access and kept. A window/level change replaces
    the whole cache, which means only the frame actually on screen is re-rendered
    rather than every frame in the series on every slider tick.

    Behaves as a read-only sequence of QPixmap so callers can index it directly.
    """

    def __init__(self, frames: list[np.ndarray], wc: float, ww: float, is_color: bool):
        self._frames = frames
        self._wc = wc
        self._ww = ww
        self._is_color = is_color
        self._cache: dict[int, QPixmap] = {}

    def __len__(self) -> int:
        return len(self._frames)

    def __getitem__(self, index: int) -> QPixmap:
        if index < 0:
            index += len(self._frames)
        if not 0 <= index < len(self._frames):
            raise IndexError(index)
        pixmap = self._cache.get(index)
        if pixmap is None:
            pixmap = array_to_qpixmap(
                self._frames[index], self._wc, self._ww, self._is_color)
            self._cache[index] = pixmap
        return pixmap


def array_to_qpixmap(arr: np.ndarray, wc: float, ww: float, is_color: bool) -> QPixmap:
    """Convert a numpy frame array to a QPixmap applying window/level for grayscale."""
    return QPixmap.fromImage(array_to_qimage(arr, wc, ww, is_color))


def array_to_qimage(arr: np.ndarray, wc: float, ww: float, is_color: bool) -> QImage:
    """Convert a numpy frame array to an 8-bit QImage, windowed if grayscale.

    The image owns its pixels. Grayscale frames come back as ``Format_Grayscale8``
    and colour frames as ``Format_RGB888``, which is what an exported PNG keeps:
    a pixmap would have been converted to the screen's 32-bit format on the way.
    """
    if is_color:
        arr8 = np.ascontiguousarray(arr.astype(np.uint8))
        h, w = arr8.shape[:2]
        if arr8.ndim != 3 or arr8.shape[2] != 3:
            raise ValueError(
                f"colour frame must be (H, W, 3), got shape {arr8.shape}")
        img = QImage(arr8.tobytes(), w, h, w * 3, QImage.Format.Format_RGB888)
    else:
        lo = wc - ww / 2.0
        hi = wc + ww / 2.0
        # float32 is ample for an 8-bit result and halves the intermediate buffers.
        scale = np.float32(255.0 / max(hi - lo, 1))
        arr_f = np.clip((arr.astype(np.float32) - np.float32(lo)) * scale, 0, 255)
        arr8 = np.ascontiguousarray(arr_f.astype(np.uint8))
        h, w = arr8.shape
        img = QImage(arr8.tobytes(), w, h, w, QImage.Format.Format_Grayscale8)

    # The QImage above borrows a temporary buffer; the copy is what owns it.
    return img.copy()
