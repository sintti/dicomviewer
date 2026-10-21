"""SRS-045 — export the encapsulated PDF and the displayed frames (Unit / Widget / Integration).

Covers the three File → Export commands: when each is offered, what each
writes, and the rules every export holds to -- never the open DICOM file,
never a half-written file, pixels only in a PNG, and a record of what was
written and where that is as safe to send as the rest of the log.

The file dialogs are stubbed per test rather than through ``qfd``, because
several cases need the default the command *offered* as well as the answer.

TC-EXP-01 .. TC-EXP-23.
"""

from __future__ import annotations

import os
import struct
import sys

import numpy as np
import pytest
from pydicom.dataelem import DataElement
from pydicom.dataset import Dataset
from PySide6.QtGui import QAction, QImage
from PySide6.QtWidgets import QFileDialog, QMessageBox

from dicomviewer.app import export as exportmod
from dicomviewer.app.window import DicomViewerApp
from dicomviewer.core import export as coremod
from dicomviewer.core.export import (
    frame_file_name, frame_file_names, write_bytes_atomically,
)
from dicomviewer.diagnostics import configure_logging, recent_problems, reset_logging
from dicomviewer.render.pdf import encapsulated_pdf_bytes
from factory import (
    ENCAPSULATED_PDF_SOP, _minimal_pdf, ds_encap_pdf, ds_min, ds_monochrome1, ds_monochrome2, ds_rgb,
)

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")

EXPORT_LABELS = (
    "Export Document as &PDF…",
    "Export &Frame as PNG…",
    "Export &All Frames as PNG…",
)


# ── helpers ──────────────────────────────────────────────────────────────────

def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    return a


def _open(qtbot, ds, tmp_path, name="scan.dcm"):
    path = tmp_path / name
    ds.save_as(str(path), enforce_file_format=False)
    a = _app(qtbot)
    a.load_file(str(path))
    return a, path


def _enabled(app):
    return (app.export_pdf_action.isEnabled(),
            app.export_frame_action.isEnabled(),
            app.export_frames_action.isEnabled())


class _Dialogs:
    """Stubbed file dialogs: fixed answers, and a record of what was offered."""

    def __init__(self, monkeypatch):
        self.save_answer = ""
        self.folder_answer = ""
        self.offered: list[str] = []
        monkeypatch.setattr(QFileDialog, "getSaveFileName",
                            staticmethod(self._save))
        monkeypatch.setattr(QFileDialog, "getExistingDirectory",
                            staticmethod(self._folder))

    def _save(self, parent, caption, default="", filters=""):
        self.offered.append(default)
        return (str(self.save_answer), "")

    def _folder(self, parent, caption, default=""):
        self.offered.append(default)
        return str(self.folder_answer)


@pytest.fixture
def dialogs(monkeypatch):
    return _Dialogs(monkeypatch)


@pytest.fixture
def problem_log(tmp_path):
    """Capture the session's log and problem record into a temp directory."""
    state = configure_logging(directory=tmp_path / "logs", force=True)
    yield state
    reset_logging()


def _messages():
    return [problem.message for problem in recent_problems()]


def _gray8(image: QImage) -> np.ndarray:
    image = image.convertToFormat(QImage.Format.Format_Grayscale8)
    w, h, bpl = image.width(), image.height(), image.bytesPerLine()
    raw = np.frombuffer(bytes(image.constBits())[:h * bpl], dtype=np.uint8)
    return raw.reshape(h, bpl)[:, :w].copy()


def _rgb8(image: QImage) -> np.ndarray:
    image = image.convertToFormat(QImage.Format.Format_RGB888)
    w, h, bpl = image.width(), image.height(), image.bytesPerLine()
    raw = np.frombuffer(bytes(image.constBits())[:h * bpl], dtype=np.uint8)
    return raw.reshape(h, bpl)[:, :w * 3].reshape(h, w, 3).copy()


def _png_chunks(data: bytes) -> list[bytes]:
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    chunks, pos = [], 8
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        chunks.append(kind)
        pos += 12 + length
    return chunks


def _pdf_ds(data: bytes, declared: int | None = None) -> Dataset:
    ds = Dataset()
    ds.SOPClassUID = ENCAPSULATED_PDF_SOP
    ds.MIMETypeOfEncapsulatedDocument = "application/pdf"
    ds.add(DataElement(0x00420011, "OB", data))
    if declared is not None:
        ds.EncapsulatedDocumentLength = declared
    return ds


def _odd_pdf() -> bytes:
    """A real PDF of odd length, so a written DICOM file has to pad it."""
    pdf = _minimal_pdf(1)
    return pdf if len(pdf) % 2 else pdf + b"\n"


# ── TC-EXP-01 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("mode", ["1", None])
def test_TC_EXP_01_commands_exist_in_both_modes_disabled_until_open(
        qtbot, editing_env, mode):
    """AC-045-1: all three commands exist in an editing and a read-only
    session, and none is enabled before a file is open."""
    editing_env(mode)
    a = _app(qtbot)
    texts = {act.text() for act in a.findChildren(QAction)}
    assert set(EXPORT_LABELS) <= texts
    assert _enabled(a) == (False, False, False)


# ── TC-EXP-02 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("build,expected", [
    (lambda: ds_min(), (False, False, False)),
    (lambda: ds_monochrome2(), (False, True, False)),
    (lambda: ds_monochrome2(frames=3), (False, True, True)),
    (lambda: ds_rgb(), (False, True, False)),
    (lambda: ds_encap_pdf(pages=1), (True, True, False)),
    (lambda: ds_encap_pdf(pages=3), (True, True, True)),
    (lambda: ds_encap_pdf(payload="corrupt"), (True, False, False)),
    (lambda: ds_encap_pdf(payload="not_pdf"), (False, False, False)),
    (lambda: ds_encap_pdf(payload="empty"), (False, False, False)),
], ids=["no-pixels", "mono", "multiframe", "rgb", "pdf-1", "pdf-3",
        "pdf-corrupt", "pdf-not-pdf", "pdf-empty"])
def test_TC_EXP_02_each_command_is_offered_when_there_is_something_for_it(
        qtbot, tmp_path, build, expected):
    """AC-045-2, AC-045-5: the PDF command follows the document, the frame
    commands follow what the Image tab is showing."""
    a, _ = _open(qtbot, build(), tmp_path)
    assert _enabled(a) == expected


# ── TC-EXP-03 ────────────────────────────────────────────────────────────────

def test_TC_EXP_03_pdf_export_is_the_document_byte_for_byte(
        qtbot, tmp_path, dialogs):
    """AC-045-3: an odd-length document, padded on disk, exports exactly as it
    was encapsulated, using Encapsulated Document Length."""
    pdf = _odd_pdf()
    ds = ds_encap_pdf()
    ds.EncapsulatedDocument = pdf
    ds.EncapsulatedDocumentLength = len(pdf)
    a, _ = _open(qtbot, ds, tmp_path)
    assert len(bytes(a._dataset.EncapsulatedDocument)) == len(pdf) + 1

    out = tmp_path / "report.pdf"
    dialogs.save_answer = out
    a.export_pdf()
    assert out.read_bytes() == pdf
    assert dialogs.offered == [str(tmp_path / "scan.pdf")]


# ── TC-EXP-04 ────────────────────────────────────────────────────────────────

def test_TC_EXP_04_pad_after_final_eof_is_dropped_without_a_declared_length(
        qtbot, tmp_path, dialogs):
    """AC-045-3: with no Encapsulated Document Length, the single NUL a
    writer added after the final %%EOF is removed."""
    pdf = _odd_pdf()
    ds = ds_encap_pdf()
    ds.EncapsulatedDocument = pdf
    a, _ = _open(qtbot, ds, tmp_path)

    out = tmp_path / "report.pdf"
    dialogs.save_answer = out
    a.export_pdf()
    assert out.read_bytes() == pdf


@pytest.mark.parametrize("data", [
    b"%PDF-1.4\nbody\n%%EOF\nX\x00",     # the NUL does not follow %%EOF
    b"%PDF-1.4\nbody\n%%EOF\n\x00\x00",  # two NULs: not a single pad
    b"%PDF-1.4\nbody\n%%EOF\n",          # nothing to drop
    b"%PDF-1.4\nbod\n%%EOF\x00",         # odd length: never padded
], ids=["nul-not-after-eof", "two-nuls", "no-nul", "odd-length"])
def test_TC_EXP_04b_nothing_else_is_ever_removed(data):
    """AC-045-3: only the one pad byte is ever dropped."""
    assert encapsulated_pdf_bytes(_pdf_ds(data)) == data


# ── TC-EXP-05 ────────────────────────────────────────────────────────────────

def test_TC_EXP_05_declared_length_is_honoured_and_an_overlong_one_recorded(
        problem_log):
    """AC-045-4: a declared length within the value trims to it; one beyond it
    exports the value whole and is recorded as a problem."""
    data = b"%PDF-1.4\nbody\n%%EOF\n\x00\x00\x00"
    assert encapsulated_pdf_bytes(_pdf_ds(data, declared=20)) == data[:20]
    assert recent_problems() == []

    assert encapsulated_pdf_bytes(_pdf_ds(data, declared=999)) == data
    assert any("declares 999 bytes" in m for m in _messages())


# ── TC-EXP-06 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("data,exported", [
    (b"\xef\xbb\xbf%PDF-1.7\n%%EOF\n", True),
    (b" " * 1000 + b"%PDF-1.7\n", True),
    (b" " * 1100 + b"%PDF-1.7\n", False),
    (b"PK\x03\x04 a zip, not a pdf", False),
], ids=["bom", "within-1k", "beyond-1k", "zip"])
def test_TC_EXP_06_the_pdf_signature_must_appear_in_the_first_kilobyte(
        data, exported):
    """AC-045-2: a PDF header anywhere in the first 1024 bytes counts."""
    result = encapsulated_pdf_bytes(_pdf_ds(data))
    assert (result is not None) is exported


def test_TC_EXP_06b_a_dataset_that_is_not_an_encapsulated_pdf_has_none():
    """AC-045-2: no encapsulated PDF, nothing to export."""
    assert encapsulated_pdf_bytes(ds_monochrome2()) is None
    assert encapsulated_pdf_bytes(ds_min()) is None


# ── TC-EXP-07 ────────────────────────────────────────────────────────────────

def test_TC_EXP_07_a_pdf_that_will_not_render_still_exports(
        qtbot, tmp_path, dialogs):
    """AC-045-2: rendering failed, the bytes are still what the file holds."""
    a, _ = _open(qtbot, ds_encap_pdf(payload="corrupt"), tmp_path)
    assert a.image_panel.frame_count() == 0

    out = tmp_path / "report.pdf"
    dialogs.save_answer = out
    a.export_pdf()
    assert out.read_bytes() == b"%PDF-1.4\n%corrupted-not-a-real-pdf"


# ── TC-EXP-08 ────────────────────────────────────────────────────────────────

@pytest.mark.medical_correctness
@pytest.mark.parametrize("build", [ds_monochrome2, ds_monochrome1],
                         ids=["MONOCHROME2", "MONOCHROME1"])
def test_TC_EXP_08_grayscale_png_is_the_displayed_frame(
        qtbot, tmp_path, dialogs, build):
    """AC-045-6: full resolution, 8-bit grayscale, the current window and
    inversion applied -- pixel for pixel what the display renders."""
    ds = build()
    a, _ = _open(qtbot, ds, tmp_path)
    a.image_panel._wc_slider.setValue(20)
    a.image_panel._ww_slider.setValue(30)

    out = tmp_path / "frame.png"
    dialogs.save_answer = out
    a.export_frame()

    img = QImage(str(out))
    assert (img.width(), img.height()) == (ds.Columns, ds.Rows)
    assert img.format() == QImage.Format.Format_Grayscale8
    shown = _gray8(a.image_panel._pixmaps[0].toImage())
    assert np.array_equal(_gray8(img), shown)
    # And not trivially so: the window is doing something.
    assert shown.min() == 0 and shown.max() == 255


# ── TC-EXP-09 ────────────────────────────────────────────────────────────────

def test_TC_EXP_09_colour_png_is_the_displayed_frame(qtbot, tmp_path, dialogs):
    """AC-045-6: a colour frame exports as 8-bit RGB, unchanged."""
    a, _ = _open(qtbot, ds_rgb(), tmp_path)
    out = tmp_path / "frame.png"
    dialogs.save_answer = out
    a.export_frame()

    img = QImage(str(out))
    rgb = _rgb8(img)
    assert rgb.shape == (8, 8, 3)
    assert (rgb[..., 0] == 200).all() and (rgb[..., 1:] == 0).all()


# ── TC-EXP-10 ────────────────────────────────────────────────────────────────

def test_TC_EXP_10_pdf_pages_export_as_rendered(qtbot, tmp_path, dialogs):
    """AC-045-5, AC-045-6: a rendered PDF page is a frame like any other."""
    a, _ = _open(qtbot, ds_encap_pdf(pages=1), tmp_path)
    out = tmp_path / "page.png"
    dialogs.save_answer = out
    a.export_frame()

    img = QImage(str(out))
    frame = a.image_panel._raw_frames[0]
    assert (img.height(), img.width()) == frame.shape[:2]
    assert np.array_equal(_rgb8(img), frame)


# ── TC-EXP-11 ────────────────────────────────────────────────────────────────

def test_TC_EXP_11_the_frame_on_screen_is_the_one_exported(
        qtbot, tmp_path, dialogs):
    """AC-045-7: the current frame, offered under its number in the DICOM
    file's folder."""
    a, _ = _open(qtbot, ds_monochrome2(frames=3), tmp_path)
    a.image_panel._next_frame()
    out = tmp_path / "frame.png"
    dialogs.save_answer = out
    a.export_frame()

    assert dialogs.offered == [str(tmp_path / "scan_frame002.png")]
    assert np.array_equal(_gray8(QImage(str(out))),
                          _gray8(a.image_panel._pixmaps[1].toImage()))


def test_TC_EXP_11b_a_single_frame_is_offered_under_the_file_name(
        qtbot, tmp_path, dialogs):
    """AC-045-7: one frame, no number."""
    a, _ = _open(qtbot, ds_monochrome2(), tmp_path, name="retina.dcm")
    a.export_frame()          # cancelled: the answer is empty
    assert dialogs.offered == [str(tmp_path / "retina.png")]


# ── TC-EXP-12 ────────────────────────────────────────────────────────────────

def test_TC_EXP_12_all_frames_are_written_numbered_in_order(
        qtbot, tmp_path, dialogs):
    """AC-045-8: one PNG per frame, numbered from one, each its own frame."""
    a, _ = _open(qtbot, ds_monochrome2(frames=3), tmp_path)
    out = tmp_path / "frames"
    out.mkdir()
    dialogs.folder_answer = out
    a.export_all_frames()

    assert dialogs.offered == [str(tmp_path)]
    names = sorted(os.listdir(out))
    assert names == ["scan_frame001.png", "scan_frame002.png", "scan_frame003.png"]
    for i, name in enumerate(names):
        assert np.array_equal(_gray8(QImage(str(out / name))),
                              _gray8(a.image_panel._pixmaps[i].toImage()))


# ── TC-EXP-13 ────────────────────────────────────────────────────────────────

def test_TC_EXP_13_frame_numbers_pad_to_sort_in_order():
    """AC-045-7, AC-045-8: at least three digits, more when the count needs."""
    assert frame_file_names("s", 12)[11] == "s_frame012.png"
    assert frame_file_names("s", 1000)[0] == "s_frame0001.png"
    assert frame_file_name("s", 0, 1) == "s.png"
    assert frame_file_name("s", 4, 5) == "s_frame005.png"


# ── TC-EXP-14 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("answer,replaced", [
    (QMessageBox.StandardButton.Cancel, False),
    (QMessageBox.StandardButton.Yes, True),
])
def test_TC_EXP_14_existing_frame_files_are_replaced_only_when_confirmed(
        qtbot, tmp_path, dialogs, qmb, answer, replaced):
    """AC-045-8: one question for the set; Cancel writes nothing at all."""
    a, _ = _open(qtbot, ds_monochrome2(frames=3), tmp_path)
    out = tmp_path / "frames"
    out.mkdir()
    (out / "scan_frame002.png").write_bytes(b"old")
    calls = qmb(answer)
    dialogs.folder_answer = out
    a.export_all_frames()

    assert [c[0] for c in calls] == ["question"]
    assert "1 of the 3" in calls[0][1][2]
    if replaced:
        assert len(os.listdir(out)) == 3
        assert (out / "scan_frame002.png").read_bytes()[:4] == b"\x89PNG"
    else:
        assert os.listdir(out) == ["scan_frame002.png"]
        assert (out / "scan_frame002.png").read_bytes() == b"old"


# ── TC-EXP-15 ────────────────────────────────────────────────────────────────

def test_TC_EXP_15_a_png_carries_pixels_and_nothing_else(
        qtbot, tmp_path, dialogs):
    """AC-045-9: no text chunks, and no element value anywhere in the file."""
    ds = ds_monochrome2()
    ds.PatientName = "Unmistakable^Name"
    ds.PatientID = "PID-8472-UNIQUE"
    a, _ = _open(qtbot, ds, tmp_path)
    out = tmp_path / "frame.png"
    dialogs.save_answer = out
    a.export_frame()

    data = out.read_bytes()
    chunks = _png_chunks(data)
    assert not {b"tEXt", b"zTXt", b"iTXt", b"eXIf"} & set(chunks)
    assert b"Unmistakable" not in data and b"PID-8472" not in data


# ── TC-EXP-16 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("build,command", [
    (lambda: ds_encap_pdf(), "export_pdf"),
    (lambda: ds_monochrome2(), "export_frame"),
], ids=["pdf", "frame"])
def test_TC_EXP_16_the_open_file_is_never_an_export_target(
        qtbot, tmp_path, dialogs, qmb, problem_log, build, command):
    """AC-045-10: the command refuses, says so, records it, writes nothing."""
    a, path = _open(qtbot, build(), tmp_path)
    before = path.read_bytes()
    calls = qmb()
    dialogs.save_answer = path
    getattr(a, command)()

    assert path.read_bytes() == before
    assert [c[0] for c in calls] == ["warning"]
    assert any("Export refused" in m for m in _messages())


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need privileges")
def test_TC_EXP_16b_a_frame_file_that_is_the_open_file_refuses_the_set(
        qtbot, tmp_path, dialogs, qmb, problem_log):
    """AC-045-10: a frame name that resolves to the open file -- here through
    a link -- refuses the whole set before any frame is written."""
    a, path = _open(qtbot, ds_monochrome2(frames=2), tmp_path)
    before = path.read_bytes()
    out = tmp_path / "frames"
    out.mkdir()
    (out / "scan_frame002.png").symlink_to(path)
    calls = qmb()
    dialogs.folder_answer = out
    a.export_all_frames()

    assert path.read_bytes() == before
    assert os.listdir(out) == ["scan_frame002.png"]
    assert [c[0] for c in calls] == ["warning"]
    assert any("Export refused" in m for m in _messages())


# ── TC-EXP-17 ────────────────────────────────────────────────────────────────

def test_TC_EXP_17_a_failed_write_leaves_the_target_as_it_was(
        qtbot, tmp_path, dialogs, qmb, problem_log, monkeypatch):
    """AC-045-11: nothing half-written, no temp file, reported and recorded."""
    a, _ = _open(qtbot, ds_encap_pdf(), tmp_path)
    out = tmp_path / "report.pdf"
    out.write_bytes(b"previous export")

    def _fail(src, dst):
        raise OSError("disk full")
    monkeypatch.setattr(coremod.os, "replace", _fail)
    calls = qmb()
    dialogs.save_answer = out
    a.export_pdf()

    assert out.read_bytes() == b"previous export"
    assert not [n for n in os.listdir(tmp_path) if n.startswith(".export-")]
    assert [c[0] for c in calls] == ["critical"]
    assert any("Could not export document" in m for m in _messages())


# ── TC-EXP-18 ────────────────────────────────────────────────────────────────

def test_TC_EXP_18_all_frames_stops_at_the_first_failure_and_says_how_far(
        qtbot, tmp_path, dialogs, qmb, monkeypatch):
    """AC-045-11: a partial set is never passed off as a complete one."""
    a, _ = _open(qtbot, ds_monochrome2(frames=3), tmp_path)
    out = tmp_path / "frames"
    out.mkdir()
    real = exportmod.write_bytes_atomically
    written = []

    def _second_fails(path, data):
        if len(written) == 1:
            raise OSError("disk full")
        real(path, data)
        written.append(path)
    monkeypatch.setattr(exportmod, "write_bytes_atomically", _second_fails)
    calls = qmb()
    dialogs.folder_answer = out
    a.export_all_frames()

    assert os.listdir(out) == ["scan_frame001.png"]
    assert [c[0] for c in calls] == ["critical"]
    assert "frame 2 of 3; 1 written" in calls[0][1][2]


# ── TC-EXP-19 ────────────────────────────────────────────────────────────────

def test_TC_EXP_19_cancelling_a_dialog_writes_nothing(qtbot, tmp_path, dialogs):
    """AC-045-12: every command, cancelled, leaves the folder as it was."""
    a, _ = _open(qtbot, ds_encap_pdf(pages=3), tmp_path)
    before = sorted(os.listdir(tmp_path))
    a.export_pdf()
    a.export_frame()
    a.export_all_frames()
    assert len(dialogs.offered) == 3
    assert sorted(os.listdir(tmp_path)) == before


# ── TC-EXP-20 ────────────────────────────────────────────────────────────────

def test_TC_EXP_20_read_only_session_exports_and_changes_nothing(
        qtbot, tmp_path, dialogs, editing_env):
    """AC-045-1, AC-045-13: exporting is not editing -- it works read-only,
    and neither the dataset nor the file it came from is touched."""
    editing_env(None)
    a, path = _open(qtbot, ds_encap_pdf(pages=2), tmp_path)
    assert not a.editing_enabled
    before = path.read_bytes()
    elements = len(a._dataset)

    dialogs.save_answer = tmp_path / "report.pdf"
    a.export_pdf()
    dialogs.save_answer = tmp_path / "page.png"
    a.export_frame()
    out = tmp_path / "pages"
    out.mkdir()
    dialogs.folder_answer = out
    a.export_all_frames()

    assert (tmp_path / "report.pdf").exists() and (tmp_path / "page.png").exists()
    assert len(os.listdir(out)) == 2
    assert path.read_bytes() == before
    assert len(a._dataset) == elements and not a._modified
    assert not a.windowTitle().startswith("•")


# ── TC-EXP-21 ────────────────────────────────────────────────────────────────

def test_TC_EXP_21_what_was_written_is_logged_without_the_path(
        qtbot, tmp_path, dialogs, problem_log, monkeypatch):
    """AC-045-12: a log line per export, the path as its digest; the status
    bar names the file."""
    monkeypatch.delenv("DICOMVIEWER_LOG_PATHS", raising=False)
    a, _ = _open(qtbot, ds_encap_pdf(), tmp_path)
    out = tmp_path / "report-for-review.pdf"
    dialogs.save_answer = out
    a.export_pdf()

    for handler in problem_log.handlers:
        handler.flush()
    text = problem_log.log_path.read_text()
    line = next(l for l in text.splitlines() if "Exported the encapsulated PDF" in l)
    assert "<path:" in line and "report-for-review" not in line
    assert a.status_bar.currentMessage() == "Exported report-for-review.pdf"


# ── TC-EXP-22 ────────────────────────────────────────────────────────────────

@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes")
def test_TC_EXP_22_a_new_export_gets_an_ordinary_file_mode(tmp_path):
    """AC-045-11: the temp file's 0600 does not leak into the export."""
    umask = os.umask(0o022)
    try:
        target = tmp_path / "new.pdf"
        write_bytes_atomically(str(target), b"%PDF-")
        assert target.stat().st_mode & 0o777 == 0o644

        target.chmod(0o640)
        write_bytes_atomically(str(target), b"%PDF-1")
        assert target.stat().st_mode & 0o777 == 0o640
    finally:
        os.umask(umask)



# ── TC-EXP-23 ────────────────────────────────────────────────────────────────

def test_TC_EXP_23_closing_the_file_withdraws_the_exports(qtbot, tmp_path, qmb):
    """Closing a file (Discard at the Unsaved Changes prompt, since #6) leaves
    nothing to export, so nothing is offered."""
    a, _ = _open(qtbot, ds_encap_pdf(pages=2), tmp_path)
    assert a.export_pdf_action.isEnabled() and a.export_frames_action.isEnabled()
    a._modified = True
    qmb(QMessageBox.StandardButton.Discard)
    a._confirm_discard_if_modified()
    assert a._dataset is None
    assert not a.export_pdf_action.isEnabled()
    assert not a.export_frame_action.isEnabled()
    assert not a.export_frames_action.isEnabled()
