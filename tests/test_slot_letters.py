"""SRS-057 — slot letters on the file strip's previews (Widget / Integration).

TC-LETTER-01 .. TC-LETTER-06. Isolated QSettings scope (``iso_settings``).
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from dicomviewer.ui import file_strip as stripmod
from dicomviewer.ui import theme as themes
from dicomviewer.app.window import DicomViewerApp
from factory import ds_monochrome2

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")


def _app(qtbot, layout=2):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1400, 800)
    a.show()
    qtbot.waitExposed(a)
    a.set_slot_layout(layout)
    return a


def _folder(tmp_path, count=4, name="study"):
    folder = tmp_path / name
    folder.mkdir(exist_ok=True)
    paths = []
    for i in range(count):
        path = folder / f"s{i}.dcm"
        ds_monochrome2().save_as(str(path), enforce_file_format=False)
        paths.append(str(path))
    return paths


def _load(a, qtbot, path):
    a.load_file(path)
    qtbot.waitUntil(lambda: not a._loading, timeout=5000)


def _letters(a):
    return {p.path.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]: p.letters
            for p in a.file_strip.previews if p.letters}


def _both_open(a, qtbot, paths, first=0, second=2):
    a_slot, b_slot = a.slots[:2]
    _load(a, qtbot, paths[first])
    a.activate_slot(b_slot)
    _load(a, qtbot, paths[second])
    return a_slot, b_slot


# ── TC-LETTER-01 ─────────────────────────────────────────────────────────────

def test_TC_LETTER_01_previews_carry_their_slot_letters(qtbot, tmp_path):
    """AC-057-1: the preview of a file in a slot carries that slot's letter."""
    paths = _folder(tmp_path)
    a = _app(qtbot)
    _both_open(a, qtbot, paths)
    assert _letters(a) == {"s0.dcm": ("A",), "s2.dcm": ("B",)}
    preview = a.file_strip.previews[2]
    assert "In slot B" in preview.accessibleDescription()


# ── TC-LETTER-02 ─────────────────────────────────────────────────────────────

def test_TC_LETTER_02_a_file_in_both_slots_shows_both(qtbot, tmp_path):
    """AC-057-2: both letters, in slot order."""
    paths = _folder(tmp_path)
    a = _app(qtbot)
    _both_open(a, qtbot, paths, first=1, second=1)
    assert _letters(a) == {"s1.dcm": ("A", "B")}
    assert "In slot A and B" in a.file_strip.previews[1].accessibleDescription()


# ── TC-LETTER-03 ─────────────────────────────────────────────────────────────

def test_TC_LETTER_03_ring_follows_the_active_slot(qtbot, tmp_path):
    """AC-057-3: the highlighted preview is the active slot's file."""
    paths = _folder(tmp_path)
    a = _app(qtbot)
    a_slot, b_slot = _both_open(a, qtbot, paths)
    active = lambda: [p.path for p in a.file_strip.previews if p.active]
    assert active() == [paths[2]]
    a.activate_slot(a_slot)
    assert active() == [paths[0]]
    a.activate_slot(b_slot)
    assert active() == [paths[2]]


# ── TC-LETTER-04 ─────────────────────────────────────────────────────────────

def test_TC_LETTER_04_letters_follow_files_and_layout(qtbot, tmp_path):
    """AC-057-4: a new file moves its slot's letter; one slot shows none."""
    paths = _folder(tmp_path)
    a = _app(qtbot)
    _both_open(a, qtbot, paths)
    _load(a, qtbot, paths[3])                       # into B, the active slot
    assert _letters(a) == {"s0.dcm": ("A",), "s3.dcm": ("B",)}
    a.set_slot_layout(1)
    assert _letters(a) == {}
    a.set_slot_layout(2)
    assert _letters(a) == {"s0.dcm": ("A",), "s3.dcm": ("B",)}

    # A file from another folder: that folder's strip badges what it holds.
    other = _folder(tmp_path, count=2, name="other")
    a.activate_slot(a.slots[1])                     # one slot made A active
    _load(a, qtbot, other[1])
    assert _letters(a) == {"s1.dcm": ("B",)}
    a.activate_slot(a.slots[0])
    assert _letters(a) == {"s0.dcm": ("A",)}


# ── TC-LETTER-05 ─────────────────────────────────────────────────────────────

def test_TC_LETTER_05_badge_is_drawn_in_the_theme(qtbot, tmp_path):
    """AC-057-5: a btn-bg badge at the picture's top left, in both themes."""
    paths = _folder(tmp_path)
    a = _app(qtbot)
    _both_open(a, qtbot, paths)
    preview = a.file_strip.previews[0]
    picture_left = (preview.width() - stripmod.PREVIEW_SIZE) // 2
    for theme_id in ("dark", "light"):
        a.set_theme(theme_id)
        QApplication.processEvents()
        image = preview.grab().toImage()
        x = picture_left + 3 + 2           # inside the badge, clear of its text
        y = 8 + 3 + 2
        assert image.pixelColor(x, y).name() == themes.color("btn-bg").name()
    plain = a.file_strip.previews[1].grab().toImage()
    assert plain.pixelColor(picture_left + 5, 13).name() != themes.color("btn-bg").name()


# ── TC-LETTER-06 ─────────────────────────────────────────────────────────────

def test_TC_LETTER_06_reopened_window_watches_slot_clicks_again(qtbot):
    """AC-057-6: closed and shown again (the Dock, on macOS), clicks activate."""
    a = _app(qtbot)
    seen = []
    a.eventFilter = lambda watched, event: seen.append(event.type()) or False
    a.close()
    QApplication.instance().sendEvent(a.slots[0], QEvent(QEvent.Type.User))
    assert QEvent.Type.User not in seen
    a.show()
    QApplication.instance().sendEvent(a.slots[0], QEvent(QEvent.Type.User))
    assert QEvent.Type.User in seen
    del a.eventFilter
