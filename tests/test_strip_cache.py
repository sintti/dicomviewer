"""SRS-051 — long folders and the preview cache (Widget / Integration).

TC-LONG-01 .. TC-LONG-07. Isolated QSettings scope (``iso_settings``).
"""

from __future__ import annotations

import threading
import time

import pytest
from PySide6.QtGui import QImage

from dicomviewer.app.window import DicomViewerApp
from dicomviewer.ui import file_strip as stripmod
from dicomviewer.ui.file_strip import FileStrip, ThumbnailCache
from factory import ds_monochrome2

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")


def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1300, 760)
    a.show()
    return a


def _folder(tmp_path, count, sub="study"):
    folder = tmp_path / sub
    folder.mkdir(exist_ok=True)
    ds = ds_monochrome2()
    for i in range(count):
        ds.save_as(str(folder / f"s{i:03d}.dcm"), enforce_file_format=False)
    return folder


def _open(app, qtbot, path):
    app.load_file(str(path))
    qtbot.waitUntil(lambda: not app._loading, timeout=5000)


@pytest.fixture
def reads(monkeypatch):
    """Every path the strip's worker reads, in order."""
    calls: list[str] = []
    lock = threading.Lock()
    real = stripmod.thumbnail_for_path

    def counting(path, size):
        with lock:
            calls.append(path)
        return real(path, size)

    monkeypatch.setattr(stripmod, "thumbnail_for_path", counting)
    return calls


def _settled(strip):
    """Every preview in range has its picture, and no worker is running."""
    first, last = strip.visible_range()
    return (not strip._workers and not strip._refresh_timer.isActive()
            and all(p.made for p in strip.previews[first:last + 1]))


# ── TC-LONG-01 ───────────────────────────────────────────────────────────────

def test_TC_LONG_01_pictures_only_for_squares_in_view(qtbot, tmp_path, reads):
    """AC-051-1: the squares in view and a few either side; no others are read."""
    a = _app(qtbot)
    folder = _folder(tmp_path, 120)
    _open(a, qtbot, folder / "s060.dcm")
    strip = a.file_strip
    qtbot.waitUntil(lambda: _settled(strip), timeout=10000)
    first, last = strip.visible_range()
    assert first <= 60 <= last
    in_view = (strip.viewport().width() // (stripmod.PREVIEW_WIDTH + stripmod.ROW_SPACING))
    assert last - first + 1 <= in_view + 2 * stripmod.LOOKAHEAD + 2
    made = [i for i, p in enumerate(strip.previews) if p.made]
    assert made == list(range(first, last + 1))
    assert sorted(set(reads)) == [strip.previews[i].path for i in made]


# ── TC-LONG-02 ───────────────────────────────────────────────────────────────

def test_TC_LONG_02_scrolling_makes_the_new_squares_and_lets_go_of_the_old(
        qtbot, tmp_path, reads):
    """AC-051-2."""
    a = _app(qtbot)
    folder = _folder(tmp_path, 120)
    _open(a, qtbot, folder / "s000.dcm")
    strip = a.file_strip
    qtbot.waitUntil(lambda: _settled(strip), timeout=10000)
    start_first, start_last = strip.visible_range()
    assert start_first == 0

    strip.horizontalScrollBar().setValue(strip.horizontalScrollBar().maximum())
    qtbot.waitUntil(lambda: strip.visible_range()[1] == 119 and _settled(strip),
                    timeout=10000)
    assert strip.previews[119].made
    # The first squares are out of range: their pictures are let go.
    assert not any(p.made for p in strip.previews[start_first:start_last + 1])


# ── TC-LONG-03 ───────────────────────────────────────────────────────────────

def test_TC_LONG_03_a_picture_is_made_once(qtbot, tmp_path, reads):
    """AC-051-3: scrolling back, and coming back to the folder, reads nothing."""
    a = _app(qtbot)
    folder = _folder(tmp_path, 120)
    _open(a, qtbot, folder / "s000.dcm")
    strip = a.file_strip
    bar = strip.horizontalScrollBar()
    qtbot.waitUntil(lambda: _settled(strip), timeout=10000)
    bar.setValue(bar.maximum())
    qtbot.waitUntil(lambda: strip.visible_range()[1] == 119 and _settled(strip),
                    timeout=10000)
    assert len(reads) == len(set(reads))
    read_before = len(reads)

    bar.setValue(0)
    qtbot.waitUntil(lambda: strip.visible_range()[0] == 0 and _settled(strip),
                    timeout=10000)
    assert strip.previews[0].made
    assert len(reads) == read_before

    other = _folder(tmp_path, 2, sub="other")
    _open(a, qtbot, other / "s000.dcm")
    qtbot.waitUntil(lambda: _settled(strip), timeout=10000)
    read_before = len(reads)
    _open(a, qtbot, folder / "s000.dcm")
    qtbot.waitUntil(lambda: _settled(strip), timeout=10000)
    assert strip.previews[0].made
    assert len(reads) == read_before


# ── TC-LONG-04 ───────────────────────────────────────────────────────────────

def test_TC_LONG_04_cache_keeps_the_most_recent():
    """AC-051-4: bounded, least recently used first out; no picture is kept too."""
    cache = ThumbnailCache(capacity=2)
    picture = QImage(4, 4, QImage.Format.Format_RGB32)
    assert cache.get("a") is ThumbnailCache.MISSING
    cache.put("a", picture)
    cache.put("b", None)                     # read, and nothing to show
    assert cache.get("b") is None
    assert cache.get("a") is picture         # "a" is now the most recent
    cache.put("c", picture)
    assert "b" not in cache
    assert "a" in cache and "c" in cache
    assert len(cache) == 2
    assert stripmod.CACHE_SIZE * (stripmod.PREVIEW_SIZE * 2) ** 2 * 4 < 40 * 2**20


# ── TC-LONG-05 ───────────────────────────────────────────────────────────────

def test_TC_LONG_05_counter_shows_n_of_N(qtbot, tmp_path):
    """AC-051-5."""
    a = _app(qtbot)
    strip = a.file_strip
    assert a.nav_label is strip.counter
    assert strip.counter.isHidden()
    assert strip.counter.parent() is strip          # not in the title bar
    folder = _folder(tmp_path, 3)
    _open(a, qtbot, folder / "s001.dcm")
    assert strip.counter.isVisible()
    assert strip.counter.text() == "2 / 3"
    a._navigate(+1)
    assert strip.counter.text() == "3 / 3"
    # At the strip's right end, beside the previews rather than over them.
    assert strip.counter.geometry().left() >= strip.viewport().geometry().right()
    assert strip.counter.geometry().right() <= strip.rect().right()


# ── TC-LONG-06 ───────────────────────────────────────────────────────────────

def test_TC_LONG_06_unreadable_file_marked_and_not_read_again(qtbot, tmp_path, reads):
    """AC-051-6."""
    a = _app(qtbot)
    folder = _folder(tmp_path, 60)
    (folder / "s001.dcm").write_bytes(b"not dicom at all")
    _open(a, qtbot, folder / "s000.dcm")
    strip = a.file_strip
    bar = strip.horizontalScrollBar()
    qtbot.waitUntil(lambda: _settled(strip), timeout=10000)
    assert strip.previews[1].failed
    bar.setValue(bar.maximum())
    qtbot.waitUntil(lambda: strip.visible_range()[1] == 59 and _settled(strip),
                    timeout=10000)
    assert not strip.previews[1].made
    bar.setValue(0)
    qtbot.waitUntil(lambda: strip.visible_range()[0] == 0 and _settled(strip),
                    timeout=10000)
    assert strip.previews[1].failed
    assert reads.count(str(folder / "s001.dcm")) == 1


# ── TC-LONG-07 ───────────────────────────────────────────────────────────────

def test_TC_LONG_07_two_thousand_files_build_quickly(qtbot, tmp_path, reads):
    """AC-051-7: the row is built at once, and only the squares in view are read."""
    strip = FileStrip()
    qtbot.addWidget(strip)
    strip.resize(1200, 120)
    strip.show()
    paths = [str(tmp_path / f"s{i:04d}.dcm") for i in range(2000)]   # none exist
    started = time.monotonic()
    strip.set_files(paths, 1000)
    elapsed = time.monotonic() - started
    assert len(strip.previews) == 2000
    assert elapsed < 2.0
    qtbot.waitUntil(lambda: _settled(strip), timeout=10000)
    first, last = strip.visible_range()
    assert first <= 1000 <= last
    assert len(set(reads)) == last - first + 1
    strip.stop()
