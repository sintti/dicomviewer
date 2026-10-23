"""Ordinary images and PDFs, opened beside the scans (redesign step 24).

A folder that holds a study often holds its report as a PDF and photos as
JPEG or PNG. They are read here into the frames the image panel shows a
scan with: an image as one RGB frame, a PDF as its pages, each drawn when
reached (:class:`~dicomviewer.render.pdf.PdfPages`). Both are colour, so
the panel offers no window/level for them. Touches no widget: an image is
read with :class:`QImageReader` and :class:`QImage`, which Qt allows off
the UI thread.
"""

from __future__ import annotations

import os

import numpy as np
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage, QImageReader, QPainter

from dicomviewer.core.paths import PDF, file_kind
from dicomviewer.render.limits import MAX_DECODED_BYTES
from dicomviewer.render.pdf import PdfPages
from dicomviewer.ui.image_panel import PreparedImage

#: A PDF's signature, anywhere in its first kilobyte (ISO 32000-1, annex H).
_PDF_SIGNATURE = b"%PDF-"


def type_label(path: str, pages: int | None = None) -> str:
    """What the file is, as the status bar and slot header say it: "PNG
    image", "PDF document, 3 pages"."""
    ext = os.path.splitext(path)[1].lstrip(".").upper()
    ext = {"JPG": "JPEG", "TIF": "TIFF"}.get(ext, ext)
    if file_kind(path) == PDF:
        if pages is None:
            return "PDF document"
        return f"PDF document, {pages:,} page{'' if pages == 1 else 's'}"
    return f"{ext} image"


def _reader(path: str) -> QImageReader:
    reader = QImageReader(path)
    reader.setAutoTransform(True)           # a photo upright, as its EXIF says
    size = reader.size()
    if size.isValid() and size.width() * size.height() * 4 > MAX_DECODED_BYTES:
        raise ValueError(f"This image is {size.width():,} × {size.height():,} pixels, "
                         "more than this viewer opens.")
    return reader


def _rgb(image: QImage) -> np.ndarray:
    """*image* as an (H, W, 3) uint8 array, transparency on white."""
    if image.hasAlphaChannel():
        flat = QImage(image.size(), QImage.Format.Format_RGB32)
        flat.fill(Qt.GlobalColor.white)
        painter = QPainter(flat)
        painter.drawImage(0, 0, image)
        painter.end()
        image = flat
    image = image.convertToFormat(QImage.Format.Format_RGB888)
    height, width = image.height(), image.width()
    rows = np.frombuffer(image.constBits(), np.uint8).reshape(height, image.bytesPerLine())
    return rows[:, :width * 3].reshape(height, width, 3).copy()


def read_image(path: str, fit: int | None = None) -> np.ndarray:
    """The image at *path* as RGB, its longer side at most *fit* if given;
    raises with the reason if it cannot be read."""
    reader = _reader(path)
    size = reader.size()
    if fit and size.isValid() and max(size.width(), size.height()) > fit:
        scaled = size.scaled(QSize(fit, fit), Qt.AspectRatioMode.KeepAspectRatio)
        reader.setScaledSize(scaled)
    image = reader.read()
    if image.isNull():
        raise ValueError(f"The image could not be read: {reader.errorString()}")
    return _rgb(image)


def read_pdf(path: str) -> PdfPages:
    """The PDF at *path*, its pages drawn when asked for; raises if it is not one."""
    with open(path, "rb") as handle:
        data = handle.read()
    if _PDF_SIGNATURE not in data[:1024]:
        raise ValueError("This file is not a PDF.")
    return PdfPages(data)


def prepare_plain_file(path: str):
    """The image or PDF at *path* as the image panel shows it; raises if it
    cannot be read at all, as a DICOM file that cannot be read does."""
    if file_kind(path) == PDF:
        pages = read_pdf(path)
        if not len(pages):
            return PreparedImage(is_color=True, message="PDF contains no renderable pages.")
        return PreparedImage(frames=pages, is_color=True, is_pdf=True,
                             frame_word="Page")
    return PreparedImage(frames=[read_image(path)], is_color=True)


def plain_preview(path: str, side: int) -> np.ndarray:
    """A small picture of the image, or of the PDF's first page, its longer
    side about *side* pixels."""
    if file_kind(path) == PDF:
        return read_pdf(path).render(0, fit=side)
    return read_image(path, fit=side)
