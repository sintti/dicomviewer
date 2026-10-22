"""A small picture of a file, for the file strip. Touches no widget.

Runs on a worker thread, so it uses :class:`QImage` and never :class:`QPixmap`,
which Qt allows only on the UI thread.
"""

from __future__ import annotations

import numpy as np
import pydicom

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter

from dicomviewer.render.pixmap import array_to_qimage
from dicomviewer.ui.image_panel import prepare_image


def thumbnail_for_path(path: str, size: int, scale: int = 2) -> QImage | None:
    """The first frame of the DICOM file at *path*, as a *size* square on black.

    Drawn at ``size * scale`` pixels with that device pixel ratio, so it is
    sharp on a high-density screen. ``None`` when the file cannot be read or
    has no image to show: the strip marks it rather than leave it blank.
    """
    try:
        ds = pydicom.dcmread(path, force=True)
        prepared = prepare_image(ds)
    except Exception:
        return None
    if prepared.message is not None or not prepared.frames:
        return None
    try:
        frame = np.asarray(prepared.frames[0])
        image = array_to_qimage(frame, prepared.wc, prepared.ww, prepared.is_color)
    except Exception:
        return None

    side = size * scale
    scaled = image.scaled(side, side, Qt.AspectRatioMode.KeepAspectRatio,
                          Qt.TransformationMode.SmoothTransformation)
    square = QImage(side, side, QImage.Format.Format_RGB32)
    square.fill(Qt.GlobalColor.black)
    painter = QPainter(square)
    painter.drawImage((side - scaled.width()) // 2,
                      (side - scaled.height()) // 2, scaled)
    painter.end()
    square.setDevicePixelRatio(scale)
    return square
