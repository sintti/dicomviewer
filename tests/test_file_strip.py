"""SRS-049 — the file strip (Widget / Integration).

TC-STRIP-01 .. TC-STRIP-09. Isolated QSettings scope (``iso_settings``).
"""

from __future__ import annotations

import os
import time

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton

from dicomviewer.app.window import DicomViewerApp
from dicomviewer.ui import file_strip as stripmod
from dicomviewer.ui.file_strip import FilePreview, FileStrip, ThumbnailWorker
from factory import ds_min, ds_monochrome2, ds_rgb

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")


def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1300, 760)
    a.show()
    return a


def _folder(tmp_path, names, make=ds_monochrome2, sub="study"):
    folder = tmp_path / sub
    folder.mkdir(exist_ok=True)
    for name in names:
        make().save_as(str(folder / name), enforce_file_format=False)
    return folder


def _open(app, qtbot, path):
    app.load_file(str(path))
    qtbot.waitUntil(lambda: not app._loading, timeout=5000)


def _made(app):
    return all(p.has_image or p.failed for p in app.file_strip.previews)


# ── TC-STRIP-01 ──────────────────────────────────────────────────────────────

def test_TC_STRIP_01_one_preview_per_file_in_order(qtbot, tmp_path):
    """AC-049-1."""
    a = _app(qtbot)
    assert a.file_strip.previews == []
    assert a.file_strip.height() >= stripmod.STRIP_HEIGHT
    names = ["s2.dcm", "s10.dcm", "s1.dcm"]
    folder = _folder(tmp_path, names)
    _open(a, qtbot, folder / "s2.dcm")
    assert [os.path.basename(p.path) for p in a.file_strip.previews] == [
        "s1.dcm", "s2.dcm", "s10.dcm"]
    assert a.file_strip.previews == [
        p for p in a.file_strip.previews if isinstance(p, QAbstractButton)]
    # Above the header strip, below the title bar.
    strip_top = a.file_strip.mapTo(a, a.file_strip.rect().topLeft()).y()
    assert strip_top == a.title_bar.height()
    assert a.file_strip.y() < a.header_strip.y()


# ── TC-STRIP-02 ──────────────────────────────────────────────────────────────

def test_TC_STRIP_02_preview_names_itself(qtbot, tmp_path):
    """AC-049-2: size, accessible name, tooltip, markup shown as written."""
    a = _app(qtbot)
    from dicomviewer.ui.plain_text import might_be_rich_text
    name = "<b>x.dcm"
    assert might_be_rich_text(name)
    folder = _folder(tmp_path, [name])
    _open(a, qtbot, folder / name)
    preview = a.file_strip.previews[0]
    assert preview.accessibleName() == name
    # Escaped, not rendered: the tooltip does not itself read as markup.
    assert "&lt;b&gt;" in preview.toolTip()
    assert preview.width() == stripmod.PREVIEW_WIDTH
    assert preview.focusPolicy() == Qt.FocusPolicy.StrongFocus


# ── TC-STRIP-03 ──────────────────────────────────────────────────────────────

def test_TC_STRIP_03_picture_from_pixel_data_off_the_ui_thread(qtbot, tmp_path, monkeypatch):
    """AC-049-3."""
    a = _app(qtbot)
    folder = _folder(tmp_path, ["a.dcm", "b.dcm"])
    _open(a, qtbot, folder / "a.dcm")
    qtbot.waitUntil(lambda: _made(a), timeout=5000)
    image = a.file_strip.previews[1]._image
    assert image is not None
    assert image.width() == image.height() == stripmod.PREVIEW_SIZE * 2
    assert image.devicePixelRatio() == 2
    # A gradient, not a flat fill: the picture came from the pixels.
    assert image.pixelColor(image.width() // 2, 2) != image.pixelColor(
        image.width() // 2, image.height() - 3)

    # Slow pictures do not hold up opening a file: the preview waits empty.
    import threading
    gate = threading.Event()
    monkeypatch.setattr(stripmod, "thumbnail_for_path",
                        lambda path, size: gate.wait(10) and None)
    other = _folder(tmp_path, ["c.dcm", "d.dcm", "e.dcm"], sub="other")
    started = time.monotonic()
    _open(a, qtbot, other / "c.dcm")
    assert time.monotonic() - started < 3.0
    assert not any(p.has_image or p.failed for p in a.file_strip.previews)
    gate.set()
    a.file_strip.stop()


# ── TC-STRIP-04 ──────────────────────────────────────────────────────────────

def test_TC_STRIP_04_nearest_the_open_file_first():
    """AC-049-4."""
    worker = ThumbnailWorker(0, [f"{i}" for i in range(7)], 4, 68)
    assert worker._order == [4, 3, 5, 2, 6, 1, 0]


# ── TC-STRIP-05 ──────────────────────────────────────────────────────────────

def test_TC_STRIP_05_unreadable_or_imageless_file_marked(qtbot, tmp_path):
    """AC-049-5."""
    a = _app(qtbot)
    folder = _folder(tmp_path, ["a.dcm", "c.dcm"])
    ds_min().save_as(str(folder / "b.dcm"), enforce_file_format=False)   # no pixels
    (folder / "d.dcm").write_bytes(b"not dicom at all")
    _open(a, qtbot, folder / "a.dcm")
    qtbot.waitUntil(lambda: _made(a), timeout=5000)
    flags = {os.path.basename(p.path): p.failed for p in a.file_strip.previews}
    assert flags == {"a.dcm": False, "b.dcm": True, "c.dcm": False, "d.dcm": True}


# ── TC-STRIP-06 ──────────────────────────────────────────────────────────────

def test_TC_STRIP_06_ring_follows_the_open_file(qtbot, tmp_path):
    """AC-049-6."""
    a = _app(qtbot)
    folder = _folder(tmp_path, ["s1.dcm", "s2.dcm", "s3.dcm"])
    _open(a, qtbot, folder / "s2.dcm")

    def active():
        return [os.path.basename(p.path) for p in a.file_strip.previews if p.active]

    assert active() == ["s2.dcm"]
    a._navigate(+1)
    assert active() == ["s3.dcm"]
    a._navigate(-1)
    a._navigate(-1)
    assert active() == ["s1.dcm"]
    assert a.file_strip.current_index == 0
    _open(a, qtbot, folder / "s3.dcm")          # any other route
    assert active() == ["s3.dcm"]
    assert a.file_strip.previews[2].accessibleDescription() == "Open file"


# ── TC-STRIP-07 ──────────────────────────────────────────────────────────────

def test_TC_STRIP_07_activating_a_preview_opens_the_file(qtbot, tmp_path, qmb):
    """AC-049-7: by click and by keyboard, through the guarded route."""
    a = _app(qtbot)
    folder = _folder(tmp_path, ["s1.dcm", "s2.dcm", "s3.dcm"])
    _open(a, qtbot, folder / "s1.dcm")

    qtbot.mouseClick(a.file_strip.previews[2], Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: a.current_file == str(folder / "s3.dcm"), timeout=5000)

    preview = a.file_strip.previews[1]
    preview.setFocus()
    QTest.keyClick(preview, Qt.Key.Key_Space)
    qtbot.waitUntil(lambda: a.current_file == str(folder / "s2.dcm"), timeout=5000)

    # Guarded: with unsaved edits, switching asks first and Cancel stays put.
    qmb(QMessageBox_Cancel())
    a._modified = True
    qtbot.mouseClick(a.file_strip.previews[0], Qt.MouseButton.LeftButton)
    assert a.current_file == str(folder / "s2.dcm")
    a._modified = False


def QMessageBox_Cancel():
    from PySide6.QtWidgets import QMessageBox
    return QMessageBox.StandardButton.Cancel


# ── TC-STRIP-08 ──────────────────────────────────────────────────────────────

def test_TC_STRIP_08_same_folder_keeps_previews_other_folder_replaces(
        qtbot, tmp_path, monkeypatch):
    """AC-049-8."""
    calls = []
    real = stripmod.thumbnail_for_path
    monkeypatch.setattr(stripmod, "thumbnail_for_path",
                        lambda path, size: (calls.append(path), real(path, size))[1])
    a = _app(qtbot)
    folder = _folder(tmp_path, ["s1.dcm", "s2.dcm", "s3.dcm"])
    _open(a, qtbot, folder / "s1.dcm")
    qtbot.waitUntil(lambda: _made(a), timeout=5000)
    first = a.file_strip.previews
    made = len(calls)
    assert made == 3

    a._navigate(+1)
    a._navigate(+1)
    assert a.file_strip.previews == first               # the same widgets
    assert len(calls) == made                           # nothing read again

    other = _folder(tmp_path, ["t1.dcm", "t2.dcm"], sub="other")
    _open(a, qtbot, other / "t1.dcm")
    assert [os.path.basename(p.path) for p in a.file_strip.previews] == [
        "t1.dcm", "t2.dcm"]
    qtbot.waitUntil(lambda: _made(a), timeout=5000)


# ── TC-STRIP-09 ──────────────────────────────────────────────────────────────

def test_TC_STRIP_09_scrolled_into_view_and_stopped_on_close(qtbot, tmp_path):
    """AC-049-9, AC-049-10."""
    a = _app(qtbot)
    names = [f"s{i:03d}.dcm" for i in range(40)]
    folder = _folder(tmp_path, names, make=ds_min)
    _open(a, qtbot, folder / "s035.dcm")
    strip = a.file_strip
    qtbot.waitUntil(lambda: strip.horizontalScrollBar().maximum() > 0, timeout=5000)
    active = strip.previews[35]

    def in_view():
        shown = active.geometry().translated(-strip.horizontalScrollBar().value(), 0)
        return strip.viewport().rect().contains(shown)

    qtbot.waitUntil(in_view, timeout=5000)

    a.close()
    assert strip._workers == []
