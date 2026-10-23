"""Encapsulated-PDF detection, extraction and page rasterisation.

Detection, extraction and rendering are kept free of Qt and of any widget state; the image
panel owns the error messaging and does the display.
"""

import math
import threading

import numpy as np
import pypdfium2 as pdfium   # PDFium, the engine Chrome renders PDFs with

from dicomviewer.diagnostics import get_logger

log = get_logger(__name__)

# 2× for crisp rendering.
_RENDER_SCALE = 2.0


def is_encapsulated_pdf(ds) -> bool:
    """Return True if the dataset is an encapsulated PDF DICOM."""
    # Standard Encapsulated PDF Storage SOP Class UID
    sop = str(getattr(ds, "SOPClassUID", ""))
    if sop == "1.2.840.10008.5.1.4.1.1.104.1":
        return True
    # Fallback: check MIME type tag (0042,0012)
    mime = str(getattr(ds, "MIMETypeOfEncapsulatedDocument", "")).lower()
    if "pdf" in mime:
        return True
    # Fallback: check raw encapsulated document magic bytes
    doc = getattr(ds, "EncapsulatedDocument", None)
    if doc is not None:
        try:
            return bytes(doc)[:4] == b"%PDF"
        except Exception:
            pass
    return False


# PDF readers accept the header anywhere in the first kilobyte (ISO 32000-1,
# annex H), and some writers do put a byte-order mark or whitespace before it.
_PDF_SIGNATURE = b"%PDF-"
_SIGNATURE_WINDOW = 1024


def encapsulated_pdf_bytes(ds) -> bytes | None:
    """The encapsulated PDF exactly as it was put into the dataset, else None.

    None when the dataset is not an encapsulated PDF, carries no document, or
    carries one that does not look like a PDF at all -- there is nothing to
    export in any of those, and a ``.pdf`` that is not one would be a worse
    answer than a command that is not offered. A document that merely fails
    to render is still returned: the bytes are what they are, and another
    reader may do better with them than PDFium did.

    DICOM pads an odd-length value to even with one NUL, so the stored value
    may be a byte longer than the document. Encapsulated Document Length
    (0042,0015) says where the document ends when it is present; when it is
    not, a single NUL after the final ``%%EOF`` is taken to be that pad.
    """
    if not is_encapsulated_pdf(ds):
        return None
    try:
        data = bytes(ds.EncapsulatedDocument)
    except Exception:
        return None
    if _PDF_SIGNATURE not in data[:_SIGNATURE_WINDOW]:
        return None

    declared = _declared_length(ds)
    if declared is not None:
        if declared > len(data):
            log.warning("Encapsulated Document Length declares %d bytes but "
                        "the document carries %d; exporting what is there",
                        declared, len(data))
            return data
        return data[:declared]

    if len(data) % 2 == 0 and data.endswith(b"\x00"):
        body = data[:-1].rstrip(b"\r\n")
        if body.endswith(b"%%EOF"):
            return data[:-1]
    return data


def _declared_length(ds) -> int | None:
    """Encapsulated Document Length as a positive int, or None if unusable."""
    try:
        value = int(ds.EncapsulatedDocumentLength)
    except Exception:
        return None
    return value if value > 0 else None


#: Pages offered from one document. Pages are rendered only when shown, so a
#: long report costs nothing until it is read; the cap is against a crafted
#: page count, which would otherwise size the frame list and navigation.
MAX_PDF_PAGES = 1000

#: Pixels one rendered page may have. A page is drawn at _RENDER_SCALE unless
#: that would exceed this, and smaller if so: a 1 KB PDF can declare a page
#: 200 inches square, which at 2x is gigabytes of RGB. 40 million is an A4
#: page at about 750 dpi.
MAX_PAGE_PIXELS = 40_000_000

#: PDFium is not thread-safe. A document is opened on the window's loading
#: thread and its pages rendered on the UI thread -- never at the same time,
#: but every call into PDFium takes this lock so that it never can be.
_PDFIUM_LOCK = threading.RLock()


def page_render_scale(width_pt: float, height_pt: float) -> float:
    """The scale a page is drawn at: _RENDER_SCALE, or less to fit MAX_PAGE_PIXELS."""
    if not (width_pt > 0 and height_pt > 0):
        raise ValueError(f"page has no area ({width_pt} x {height_pt} pt)")
    area = width_pt * height_pt
    if area * _RENDER_SCALE ** 2 <= MAX_PAGE_PIXELS:
        return _RENDER_SCALE
    return math.sqrt(MAX_PAGE_PIXELS / area)


class PdfPages:
    """The pages of a PDF as RGB frames, each rendered when first asked for.

    Behaves as a read-only sequence of ``(H, W, 3)`` uint8 arrays, so the image
    panel and export treat it as they treat decoded frames. Nothing is cached
    here: the panel keeps the pixmaps it has drawn, within its own budget.
    """

    def __init__(self, pdf_bytes: bytes):
        with _PDFIUM_LOCK:
            self._doc = pdfium.PdfDocument(pdf_bytes)
            #: Pages the document has, which may be more than are offered.
            self.page_count = len(self._doc)
        self._offered = min(self.page_count, MAX_PDF_PAGES)

    def __len__(self) -> int:
        return self._offered

    def __getitem__(self, index: int) -> np.ndarray:
        if index < 0:
            index += self._offered
        if not 0 <= index < self._offered:
            raise IndexError(index)
        return self.render(index)

    def render(self, index: int, fit: int | None = None) -> np.ndarray:
        """Draw page *index* (0-based), its longer side at most *fit* pixels
        if given; raises if PDFium cannot."""
        with _PDFIUM_LOCK:
            page = self._doc[index]
            try:
                scale = page_render_scale(*page.get_size())
                if fit:
                    scale = min(scale, fit / max(page.get_size()))
                bitmap = page.render(scale=scale, rev_byteorder=True)   # RGB
                return np.ascontiguousarray(bitmap.to_numpy()[..., :3]).copy()
            finally:
                page.close()

    def close(self) -> None:
        with _PDFIUM_LOCK:
            self._doc.close()
