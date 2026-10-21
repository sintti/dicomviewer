"""PDF pages drawn by PDFium, one at a time, within limits (Unit / Widget).

The viewer moved from PyMuPDF (AGPL-3.0) to pypdfium2 (BSD-3-Clause /
Apache-2.0), and with it to drawing pages only when they are shown, with a cap
on the pages offered and on the pixels one page may take (audit P1 item 8).

TC-PDF-01 .. TC-PDF-05.
"""

from __future__ import annotations

import numpy as np
import pytest
from pydicom.dataelem import DataElement

from dicomviewer.render import pdf as pdfmod
from dicomviewer.render.pdf import PdfPages, page_render_scale
from dicomviewer.ui.image_panel import DicomImagePanel
from factory import ENCAPSULATED_PDF_SOP, ds_min

pytestmark = pytest.mark.usefixtures("qapp")


def _pdf(pages=1, size=(200, 200), content=b""):
    """A PDF of *pages* pages of *size* points, each drawing *content*."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>"]
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(pages))
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {pages} >>".encode())
    for i in range(pages):
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {size[0]} {size[1]}] "
            f"/Contents {4 + 2 * i} 0 R >>".encode())
        objects.append(f"<< /Length {len(content)} >>\nstream\n".encode()
                       + content + b"\nendstream")
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref}\n%%EOF").encode()
    return bytes(out)


def _ds(pdf_bytes):
    ds = ds_min()
    ds.SOPClassUID = ENCAPSULATED_PDF_SOP
    ds.file_meta.MediaStorageSOPClassUID = ENCAPSULATED_PDF_SOP
    ds.MIMETypeOfEncapsulatedDocument = "application/pdf"
    ds.add(DataElement(0x00420011, "OB", pdf_bytes))
    return ds


# ── TC-PDF-01 ────────────────────────────────────────────────────────────────

def test_TC_PDF_01_pages_are_rgb_in_rgb_order():
    """A red page renders red: PDFium's BGR is asked for as RGB."""
    red = _pdf(content=b"1 0 0 rg 0 0 200 200 re f")
    frame = PdfPages(red)[0]
    assert frame.shape == (400, 400, 3) and frame.dtype == np.uint8
    assert tuple(frame[200, 200]) == (255, 0, 0)


# ── TC-PDF-02 ────────────────────────────────────────────────────────────────

def test_TC_PDF_02_pages_are_drawn_only_when_shown(qtbot, monkeypatch):
    drawn = []
    real = PdfPages.render
    monkeypatch.setattr(PdfPages, "render",
                        lambda self, i: (drawn.append(i), real(self, i))[1])
    panel = DicomImagePanel()
    qtbot.addWidget(panel)
    panel.load_dataset(_ds(_pdf(pages=50)))
    assert panel._frame_label.text() == "Frame 1 / 50"
    assert drawn == [0]                         # opening draws the first page only
    panel._next_frame()
    panel._next_frame()
    assert drawn == [0, 1, 2]


# ── TC-PDF-03 ────────────────────────────────────────────────────────────────

def test_TC_PDF_03_a_long_document_offers_the_first_pages_and_says_so(
        qtbot, monkeypatch):
    monkeypatch.setattr(pdfmod, "MAX_PDF_PAGES", 5)
    pages = PdfPages(_pdf(pages=12))
    assert (len(pages), pages.page_count) == (5, 12)
    with pytest.raises(IndexError):
        pages[5]
    panel = DicomImagePanel()
    qtbot.addWidget(panel)
    panel.load_dataset(_ds(_pdf(pages=12)))
    assert panel._frame_label.text() == "Frame 1 / 5 (of 12 pages)"


# ── TC-PDF-04 ────────────────────────────────────────────────────────────────

def test_TC_PDF_04_an_oversized_page_is_drawn_within_the_pixel_budget():
    """A 1 KB PDF can declare a 200-inch page: at 2x that is ~830 MB of RGB."""
    assert page_render_scale(200, 200) == 2.0
    side = 200 * 72                                    # 200 inches, in points
    scale = page_render_scale(side, side)
    assert (side * scale) ** 2 <= pdfmod.MAX_PAGE_PIXELS * 1.0001
    frame = PdfPages(_pdf(size=(side, side)))[0]
    assert frame.shape[0] * frame.shape[1] <= pdfmod.MAX_PAGE_PIXELS * 1.01
    with pytest.raises(ValueError):
        page_render_scale(0, 100)


# ── TC-PDF-05 ────────────────────────────────────────────────────────────────

def test_TC_PDF_05_every_pdfium_call_holds_one_lock(monkeypatch):
    """PDFium is not thread-safe: opening (loading thread) and drawing (UI
    thread) never overlap, and the lock makes sure they cannot."""
    held = []

    class _Spy:
        def __enter__(self):
            held.append("in")

        def __exit__(self, *exc):
            held.append("out")

    monkeypatch.setattr(pdfmod, "_PDFIUM_LOCK", _Spy())
    pages = PdfPages(_pdf(pages=2))
    pages[1]
    pages.close()
    assert held == ["in", "out"] * 3
