"""SRS-061 — the explorer panel (Widget / Integration).

TC-EXPL-01 .. TC-EXPL-06. Isolated QSettings scope (``iso_settings``).
"""

from __future__ import annotations

import os

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from dicomviewer.app.window import (
    EXPLORER_ROOT_SETTING, EXPLORER_SHOWN_SETTING, DicomViewerApp,
)
from dicomviewer.ui import explorer as explmod
from dicomviewer.ui import theme as themes
from factory import ds_monochrome2

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")


def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1400, 800)
    a.show()
    qtbot.waitExposed(a)
    return a


def _settle(qtbot):
    qtbot.wait(20)
    QApplication.processEvents()


def _study(tmp_path):
    """study/ with s1 (a, b), s2 (c), an empty s3, and things not to show."""
    study = tmp_path / "study"
    for folder, names in (("s1", ("a.dcm", "b.dcm")), ("s2", ("c.dcm",)), ("s3", ())):
        (study / folder).mkdir(parents=True)
        for name in names:
            ds_monochrome2().save_as(str(study / folder / name), enforce_file_format=False)
    (study / "s1" / "notes.txt").write_text("not DICOM")
    (study / "s1" / ".hidden.dcm").write_bytes(b"")
    (study / ".cache").mkdir()
    return study


def _load(a, qtbot, path):
    a.load_file(str(path))
    qtbot.waitUntil(lambda: not a._loading, timeout=5000)
    _settle(qtbot)


def _rows(a):
    """(depth, text, expanded, selected) for every row read so far."""
    rows = []

    def walk(item, depth):
        if item.data(0, explmod.PATH_ROLE) is None:
            return
        rows.append((depth, item.text(0), item.isExpanded(), item.isSelected()))
        for i in range(item.childCount()):
            walk(item.child(i), depth + 1)

    tree = a.explorer.tree
    for i in range(tree.topLevelItemCount()):
        walk(tree.topLevelItem(i), 0)
    return rows


def _selected(a):
    return [text for _, text, _, selected in _rows(a) if selected]


def _item(a, name):
    return next(item for item in a.explorer._items() if item.text(0) == name)


def _click(a, item):
    tree = a.explorer.tree
    rect = tree.visualItemRect(item)
    QTest.mouseClick(tree.viewport(), Qt.MouseButton.LeftButton,
                     Qt.KeyboardModifier.NoModifier, rect.center())


def _choose(monkeypatch, folder):
    monkeypatch.setattr(QFileDialog, "getExistingDirectory",
                        staticmethod(lambda *a, **k: str(folder)))


# ── TC-EXPL-01 ───────────────────────────────────────────────────────────────

def test_TC_EXPL_01_opens_from_the_rail_and_the_title_bar(qtbot):
    """AC-061-1: closed at first; the rail button and the toggle open and close it."""
    a = _app(qtbot)
    assert not a.explorer_shown and not a.explorer.isVisible()
    assert not a.explorer_button.isChecked() and not a.explorer_toggle_action.isChecked()
    actions = a.title_bar.actions()
    assert actions.index(a.explorer_toggle_action) + 1 == actions.index(a.tags_toggle_action)
    assert a.explorer_button.accessibleName() == "Explorer" and a.explorer_button.toolTip()

    strip_x = a.file_strip.mapTo(a, QPoint(0, 0)).x()
    a.explorer_button.click()
    _settle(qtbot)
    assert a.explorer.isVisible() and a.explorer_toggle_action.isChecked()
    assert a.explorer.width() == themes.SIDE_PANEL_WIDTH == 248
    left = a.explorer.mapTo(a, a.explorer.rect().topLeft())
    assert left.x() == a.activity_rail.width()
    assert left.y() == a.activity_rail.mapTo(a, a.activity_rail.rect().topLeft()).y()
    assert a.file_strip.mapTo(a, QPoint(0, 0)).x() == strip_x + 248

    a.explorer_button.click()                   # pressed again: closes
    _settle(qtbot)
    assert not a.explorer.isVisible() and not a.explorer_toggle_action.isChecked()
    a.explorer_toggle_action.trigger()
    assert a.explorer.isVisible() and a.explorer_button.isChecked()
    assert a.settings.value(EXPLORER_SHOWN_SETTING, type=bool)
    a.close()

    again = _app(qtbot)
    assert again.explorer_shown and again.explorer_button.isChecked()


# ── TC-EXPL-02 ───────────────────────────────────────────────────────────────

def test_TC_EXPL_02_current_folder_open_active_file_highlighted(qtbot, tmp_path, monkeypatch):
    """AC-061-2: the open file's folder unfolded, the file selected, following
    the file and the active slot."""
    study = _study(tmp_path)
    a = _app(qtbot)
    _choose(monkeypatch, study)
    a.explorer.open_button.click()
    a.set_explorer_shown(True)
    _load(a, qtbot, study / "s1" / "b.dcm")
    assert _rows(a) == [
        (0, "STUDY", True, False),
        (1, "s1", True, False),
        (2, "a.dcm", False, False),
        (2, "b.dcm", False, True),
        (1, "s2", False, False),
        (1, "s3", False, False),
    ]
    _load(a, qtbot, study / "s1" / "a.dcm")
    assert _selected(a) == ["a.dcm"]

    a.set_slot_layout(2)
    a.activate_slot(a.slots[1])
    _load(a, qtbot, study / "s2" / "c.dcm")
    assert _selected(a) == ["c.dcm"] and _item(a, "s2").isExpanded()
    a.activate_slot(a.slots[0])
    assert _selected(a) == ["a.dcm"]

    # Closed, it is not kept up to date; opened, it catches up.
    a.set_explorer_shown(False)
    a.activate_slot(a.slots[1])
    a.set_explorer_shown(True)
    assert _selected(a) == ["c.dcm"]


# ── TC-EXPL-03 ───────────────────────────────────────────────────────────────

def test_TC_EXPL_03_only_folders_given_access_to(qtbot, tmp_path, monkeypatch):
    """AC-061-3: the chosen folder and the open file's, nothing above them."""
    study = _study(tmp_path)
    a = _app(qtbot)
    a.set_explorer_shown(True)
    assert a.explorer.tree.topLevelItemCount() == 0         # nothing given yet
    _load(a, qtbot, study / "s1" / "a.dcm")
    # A file opened: its folder, not the folders around it.
    assert [r[1] for r in _rows(a)] == ["S1", "a.dcm", "b.dcm"]
    paths = [item.data(0, explmod.PATH_ROLE) for item in a.explorer._items()]
    assert all(p.startswith(str(study / "s1")) for p in paths)
    assert not any(name in "".join(paths) for name in ("notes.txt", ".hidden", ".cache"))

    _choose(monkeypatch, study / "s2")
    a.explorer.open_button.click()
    assert a.settings.value(EXPLORER_ROOT_SETTING) == str(study / "s2")
    # The open file lies outside the chosen folder, so its folder stays too.
    assert [(d, t) for d, t, *_ in _rows(a)] == [
        (0, "S2"), (1, "c.dcm"), (0, "S1"), (1, "a.dcm"), (1, "b.dcm")]
    _load(a, qtbot, study / "s2" / "c.dcm")
    assert [(d, t) for d, t, *_ in _rows(a)] == [(0, "S2"), (1, "c.dcm")]
    a.close()

    again = _app(qtbot)
    again.set_explorer_shown(True)
    assert again.explorer.root == str(study / "s2")
    assert [r[1] for r in _rows(again)] == ["S2", "c.dcm"]


# ── TC-EXPL-04 ───────────────────────────────────────────────────────────────

def test_TC_EXPL_04_choosing_a_file_elsewhere_refreshes_the_strip(qtbot, tmp_path, monkeypatch):
    """AC-061-4: a click on a file opens it; another folder's fills the strip."""
    study = _study(tmp_path)
    a = _app(qtbot)
    _choose(monkeypatch, study)
    a.explorer.open_button.click()
    a.set_explorer_shown(True)
    _load(a, qtbot, study / "s1" / "a.dcm")
    assert [os.path.basename(p) for p in (q.path for q in a.file_strip.previews)] == ["a.dcm", "b.dcm"]

    s2 = _item(a, "s2")
    _click(a, s2)                                   # a folder unfolds
    assert s2.isExpanded() and [s2.child(i).text(0) for i in range(s2.childCount())] == ["c.dcm"]
    _click(a, s2.child(0))
    qtbot.waitUntil(lambda: not a._loading, timeout=5000)
    _settle(qtbot)
    assert a.current_file == str(study / "s2" / "c.dcm")
    assert [os.path.basename(p) for p in (q.path for q in a.file_strip.previews)] == ["c.dcm"]
    assert _selected(a) == ["c.dcm"]
    _click(a, _item(a, "s2"))                       # and folds again
    assert not _item(a, "s2").isExpanded()

    # Return on a highlighted file opens it too.
    tree = a.explorer.tree
    tree.setCurrentItem(_item(a, "b.dcm"))
    tree.setFocus()
    qtbot.keyClick(tree, Qt.Key.Key_Return)
    qtbot.waitUntil(lambda: not a._loading, timeout=5000)
    assert a.current_file == str(study / "s1" / "b.dcm")


# ── TC-EXPL-05 ───────────────────────────────────────────────────────────────

def test_TC_EXPL_05_refresh_reads_again_and_keeps_what_was_open(qtbot, tmp_path, monkeypatch):
    """AC-061-5: a new file appears; the folders unfolded stay unfolded."""
    study = _study(tmp_path)
    a = _app(qtbot)
    _choose(monkeypatch, study)
    a.explorer.open_button.click()
    a.set_explorer_shown(True)
    _load(a, qtbot, study / "s1" / "a.dcm")
    _item(a, "s2").setExpanded(True)
    ds_monochrome2().save_as(str(study / "s3" / "d.dcm"), enforce_file_format=False)
    (study / "s4").mkdir()
    a.explorer.refresh_button.click()
    names = [r[1] for r in _rows(a)]
    assert "s4" in names
    assert _item(a, "s2").isExpanded() and _item(a, "s1").isExpanded()
    assert not _item(a, "s3").isExpanded()          # read when unfolded
    _item(a, "s3").setExpanded(True)
    assert "d.dcm" in [r[1] for r in _rows(a)]
    assert _selected(a) == ["a.dcm"]


# ── TC-EXPL-06 ───────────────────────────────────────────────────────────────

def test_TC_EXPL_06_drawn_in_the_theme(qtbot, tmp_path):
    """AC-061-6: rail-fg, rail-fg-on when open with the accent bar; the
    selected row in the selection colour."""
    study = _study(tmp_path)
    a = _app(qtbot)
    _load(a, qtbot, study / "s1" / "a.dcm")
    button = a.explorer_button
    for theme_id in ("dark", "light"):
        a.set_theme(theme_id)
        theme = themes.THEMES[theme_id]
        for shown, ink in ((False, "rail-fg"), (True, "rail-fg-on")):
            a.set_explorer_shown(shown)
            _settle(qtbot)
            image = button.grab().toImage()
            inks = {image.pixelColor(x, y).name() for x in range(image.width())
                    for y in range(image.height()) if image.pixelColor(x, y).alpha() == 255}
            assert theme[ink].lower() in inks
            bar = image.pixelColor(0, image.height() // 2).name()
            assert (bar == theme["accent"].lower()) == shown
        tree = a.explorer.tree
        rect = tree.visualItemRect(_item(a, "a.dcm"))
        shot = tree.viewport().grab().toImage()
        assert shot.pixelColor(rect.right() - 4, rect.center().y()).name() == \
            theme["selection"].lower()
