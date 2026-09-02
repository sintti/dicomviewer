"""Encapsulated-PDF detection and page rasterisation.

Detection and rendering are kept free of Qt and of any widget state; the image
panel owns the error messaging and does the display.
"""

import numpy as np
import fitz  # PyMuPDF – PDF rendering

# 2× for crisp rendering.
_RENDER_SCALE = 2.0


def _is_encapsulated_pdf(ds) -> bool:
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


def render_pdf_frames(pdf_bytes: bytes) -> tuple[list[np.ndarray], list[int]]:
    """Rasterise every page of *pdf_bytes* to an RGB frame.

    Returns the rendered frames and the 1-based numbers of the pages that could
    not be rendered. Opening failures propagate to the caller, which reports
    them; a per-page failure is collected instead, because a partially rendered
    document would silently misnumber the frames.
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")

    frames: list[np.ndarray] = []
    failed: list[int] = []
    scale = fitz.Matrix(_RENDER_SCALE, _RENDER_SCALE)
    try:
        for number, page in enumerate(doc, start=1):
            try:
                pix = page.get_pixmap(matrix=scale, alpha=False)
                arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
                    pix.h, pix.w, 3)
            except Exception:
                failed.append(number)
                continue
            frames.append(arr.copy())
    finally:
        doc.close()      # never leak the MuPDF document, whatever happens above

    return frames, failed
