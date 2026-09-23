"""Encapsulated-PDF detection, extraction and page rasterisation.

Detection, extraction and rendering are kept free of Qt and of any widget state; the image
panel owns the error messaging and does the display.
"""

import numpy as np
import fitz  # PyMuPDF – PDF rendering

from dicomviewer.diagnostics import get_logger

log = get_logger(__name__)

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
    reader may do better with them than PyMuPDF did.

    DICOM pads an odd-length value to even with one NUL, so the stored value
    may be a byte longer than the document. Encapsulated Document Length
    (0042,0015) says where the document ends when it is present; when it is
    not, a single NUL after the final ``%%EOF`` is taken to be that pad.
    """
    if not _is_encapsulated_pdf(ds):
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
