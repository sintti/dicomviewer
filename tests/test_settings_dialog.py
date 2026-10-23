"""SRS-075 — the Settings window.

TC-SETD-01 .. TC-SETD-10 drive the window over a real main window (Widget /
Integration). The design is ``aidocs/design/improvements/D2-settings-dialog.md``.
"""

from __future__ import annotations

import logging

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from dicomviewer import diagnostics
from dicomviewer.app import settings_store as ss
from dicomviewer.app.window import DicomViewerApp
from dicomviewer.editing import EDITING_ENV
from dicomviewer.ui import theme as themes
from dicomviewer.ui.settings_dialog import CATEGORY_WIDTH, DIALOG_SIZE
from factory import ds_wl

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")


@pytest.fixture(autouse=True)
def _log_preferences(monkeypatch):
    """The log choices are process-wide: put them back after each test."""
    for name in (diagnostics.LOG_LEVEL_ENV, diagnostics.LOG_PATHS_ENV):
        monkeypatch.delenv(name, raising=False)
    root = logging.getLogger(diagnostics.ROOT_LOGGER)
    level, paths = root.level, diagnostics._paths_preferred
    yield
    root.setLevel(level)
    diagnostics._paths_preferred = paths


@pytest.fixture(autouse=True)
def _theme_back():
    yield
    themes.apply_theme(QApplication.instance(), themes.theme_named(themes.DEFAULT_THEME))


def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    a.resize(1300, 850)
    a.show()
    qtbot.waitExposed(a)
    return a


def _open(a, qtbot, tmp_path, name="w.dcm"):
    """A 0..63 ramp whose file gives a window of 30 / 10."""
    path = tmp_path / name
    ds_wl(30, 10).save_as(str(path), enforce_file_format=False)
    a.load_file(str(path))
    qtbot.waitUntil(lambda: not a._loading, timeout=5000)
    QApplication.processEvents()


def _settings(a, qtbot):
    dialog = a.show_settings()
    qtbot.waitExposed(dialog)
    return dialog


# ── TC-SETD-01 ───────────────────────────────────────────────────────────────

def test_TC_SETD_01_opened_three_ways_one_window(qtbot):
    """AC-075-1: File › Settings… (Ctrl+,), the rail's gear; one window, raised."""
    a = _app(qtbot)
    assert a.settings_action.shortcut().toString() == "Ctrl+,"
    assert a.settings_action.menuRole() == a.settings_action.MenuRole.PreferencesRole
    file_menu = a.menuBar().actions()[0].menu()
    assert a.settings_action in file_menu.actions()
    a.settings_action.trigger()
    dialog = a._settings_dialog
    qtbot.waitExposed(dialog)
    assert dialog.windowTitle() == "Settings"
    assert not dialog.isModal()
    assert dialog.size() == DIALOG_SIZE
    assert dialog.list.width() == CATEGORY_WIDTH
    assert dialog.focusWidget() is dialog.search
    dialog.close()
    qtbot.mouseClick(a.settings_button, Qt.MouseButton.LeftButton)
    assert a._settings_dialog is dialog and dialog.isVisible()
    assert a.show_settings() is dialog
    # The rail's gear is at its foot, below every activity.
    assert a.settings_button.toolTip() == "Settings"
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    assert not dialog.isVisible()


# ── TC-SETD-02 ───────────────────────────────────────────────────────────────

def test_TC_SETD_02_categories_and_counts(qtbot):
    """AC-075-2: six categories; each shows how many of its settings changed."""
    a = _app(qtbot)
    dialog = _settings(a, qtbot)
    assert [c.name for c in dialog.categories] == [
        "General", "Appearance", "Viewing", "Editing", "PACS", "Diagnostics"]
    assert all(item.count.text() == "" for item in dialog._items)
    a.store.set(ss.RECENT_LIMIT, 5)
    a.store.set(ss.LOG_PATHS, True)
    counts = {c.name: item.count.text() for c, item in zip(dialog.categories, dialog._items)}
    assert counts["General"] == "1 changed"
    assert counts["Diagnostics"] == "1 changed"
    assert counts["Viewing"] == ""
    dialog.show_category("PACS")
    assert dialog.current_category.name == "PACS"
    assert dialog.restore_button.text() == "Restore PACS defaults"


# ── TC-SETD-03 ───────────────────────────────────────────────────────────────

def test_TC_SETD_03_search(qtbot):
    """AC-075-3: search by label and description; no match says so; cleared,
    the category chosen before comes back."""
    a = _app(qtbot)
    dialog = _settings(a, qtbot)
    dialog.show_category("Appearance")
    QTest.keyClicks(dialog.search, "log")
    assert dialog.visible_categories() == ["Diagnostics"]
    assert dialog.current_category.name == "Diagnostics"
    dialog.search.setText("patient")        # in a description only
    assert dialog.visible_categories() == ["Diagnostics"]
    assert not dialog.rows["log_paths"].isHidden()
    assert dialog.rows["log_detail"].isHidden()
    dialog.search.setText("zzz")
    assert dialog.visible_categories() == []
    assert dialog.pages.currentWidget() is dialog.no_match
    assert dialog.no_match.text() == "No settings match “zzz”."
    assert not dialog.restore_button.isEnabled()
    dialog.search.clear()
    assert len(dialog.visible_categories()) == 6
    assert dialog.current_category.name == "Appearance"
    assert not dialog.rows["log_detail"].isHidden()


# ── TC-SETD-04 ───────────────────────────────────────────────────────────────

def test_TC_SETD_04_changes_apply_at_once(qtbot):
    """AC-075-4: a change takes effect at once, through the same path as the
    menus; a change made elsewhere shows in the open window."""
    a = _app(qtbot)
    dialog = _settings(a, qtbot)
    light = next(t.id for t in themes.THEMES.values() if t.id != a.theme.id)
    dialog.rows["theme"]._radios[light].click()
    assert a.theme.id == light
    assert a.theme_actions[light].isChecked()
    assert a.store.get(ss.THEME) == light
    dialog.rows["tools_side"]._radios[ss.LEFT].click()
    assert a.tools_side == ss.LEFT
    # From a menu, the open window follows.
    a.set_tools_side(ss.RIGHT)
    assert dialog.rows["tools_side"]._radios[ss.RIGHT].isChecked()
    a.set_theme(themes.DEFAULT_THEME)
    assert dialog.rows["theme"]._radios[themes.DEFAULT_THEME].isChecked()
    # The PACS session timeout restarts a running idle timer at its new length.
    a._pacs_idle.start(60_000)
    dialog.rows["pacs_minutes"].control.setValue(7)
    assert a.store.get(ss.PACS_SESSION_MINUTES) == 7
    assert a._pacs_idle.interval() == 7 * 60_000
    a._pacs_idle.stop()


# ── TC-SETD-05 ───────────────────────────────────────────────────────────────

def test_TC_SETD_05_recent_files(qtbot, tmp_path):
    """AC-075-4: the recent-files limit caps the menu without losing what is
    kept, so raising it again gives the files back; Clear empties it."""
    a = _app(qtbot)
    paths = [str(tmp_path / f"{n}.dcm") for n in range(10)]
    a.store.set(ss.RECENT_FILES, paths)
    a._update_recent_menu()
    dialog = _settings(a, qtbot)
    spin = dialog.rows["recent_limit"].control
    for _ in range(5):                      # as a stray wheel would
        spin.stepDown()
    assert a.store.get(ss.RECENT_LIMIT) == 5
    assert a._get_recent() == paths[:5]
    assert [x.data() for x in a.recent_menu.actions()] == paths[:5]
    for _ in range(5):
        spin.stepUp()
    assert a._get_recent() == paths
    assert len(a.recent_menu.actions()) == 10
    # Opening a file while the limit is low keeps the rest behind it.
    spin.setValue(3)
    new = str(tmp_path / "new.dcm")
    a._add_to_recent(new)
    assert a._get_recent() == [new] + paths[:2]
    spin.setValue(20)
    assert a._get_recent() == [new] + paths
    spin.setValue(0)
    assert a._get_recent() == []
    assert [x.text() for x in a.recent_menu.actions()] == ["(No recent files)"]
    spin.setValue(10)
    qtbot.mouseClick(dialog.rows["clear_recent"].control, Qt.MouseButton.LeftButton)
    assert a.store.get(ss.RECENT_FILES) == []
    spin.setValue(20)
    assert a._get_recent() == []


# ── TC-SETD-06 ───────────────────────────────────────────────────────────────

def test_TC_SETD_06_changed_reset_and_restore(qtbot):
    """AC-075-5: a changed row shows the bar, the default in words and Reset;
    Reset and the footer's Restore put the defaults back."""
    a = _app(qtbot)
    dialog = _settings(a, qtbot)
    row = dialog.rows["recent_limit"]
    assert not row.property("changed")
    assert row.reset_button.isHidden()
    row.control.setValue(4)
    assert row.property("changed") is True
    assert not row.reset_button.isHidden()
    assert "Changed from the default. Default: 10 files." in row.description.text()
    qtbot.mouseClick(row.reset_button, Qt.MouseButton.LeftButton)
    assert a.store.get(ss.RECENT_LIMIT) == 10
    assert not row.property("changed")
    assert row.description.text() == "How many files File › Open Recent lists."
    # Restore defaults: only the category shown.
    a.store.set(ss.LOG_DETAIL, ss.LOG_DETAILED)
    a.store.set(ss.LOG_PATHS, True)
    a.store.set(ss.RESTORE_SESSION, False)
    dialog.show_category("Diagnostics")
    qtbot.mouseClick(dialog.restore_button, Qt.MouseButton.LeftButton)
    assert a.store.get(ss.LOG_DETAIL) == ss.LOG_NORMAL
    assert a.store.get(ss.LOG_PATHS) is False
    assert a.store.get(ss.RESTORE_SESSION) is False


# ── TC-SETD-07 ───────────────────────────────────────────────────────────────

def test_TC_SETD_07_environment_locks_a_row(qtbot, monkeypatch, editing_env):
    """AC-075-6: a setting its environment variable decides is shown locked,
    with the variable named; the stored choice is kept for when it is not set."""
    monkeypatch.setenv(diagnostics.LOG_LEVEL_ENV, "warning")
    a = _app(qtbot)
    a.store.set(ss.LOG_DETAIL, ss.LOG_DETAILED)
    dialog = _settings(a, qtbot)
    row = dialog.rows["log_detail"]
    assert not any(r.isEnabled() for r in row.value_widgets())
    assert not row.lock.isHidden()
    assert row.reset_button.isHidden()
    assert row.description.text() == (
        f"Set by {diagnostics.LOG_LEVEL_ENV} for this session. Your choice "
        "applies when it is not set.")
    assert row._radios[ss.LOG_DETAILED].isChecked()           # the choice kept
    assert logging.getLogger(diagnostics.ROOT_LOGGER).level != logging.DEBUG
    dialog.show_category("Diagnostics")
    dialog.restore_defaults()
    assert a.store.get(ss.LOG_DETAIL) == ss.LOG_DETAILED       # not reset

    paths = dialog.rows["log_paths"]
    assert paths.control.isEnabled() and paths.lock.isHidden()
    monkeypatch.setenv(diagnostics.LOG_PATHS_ENV, "1")
    paths.refresh()
    assert not paths.control.isEnabled() and not paths.lock.isHidden()

    # Editing, by DICOMVIEWER_EDITING (set for every test by the fixtures).
    editing = dialog.rows["editing"]
    assert not editing.control.isEnabled()
    assert EDITING_ENV in editing.description.text()


def test_TC_SETD_07b_editing_unlocked(qtbot, editing_env):
    """AC-075-4: without the variable, the row is File › Enable Editing."""
    editing_env(None)
    a = _app(qtbot)
    dialog = _settings(a, qtbot)
    row = dialog.rows["editing"]
    assert row.control.isEnabled() and row.lock.isHidden()
    row.control.setChecked(not a.editing_enabled)
    assert a.editing_enabled == row.control.isChecked()
    assert a.editing_action.isChecked() == a.editing_enabled
    a.set_editing_enabled(not a.editing_enabled)
    assert row.control.isChecked() == a.editing_enabled


# ── TC-SETD-08 ───────────────────────────────────────────────────────────────

def test_TC_SETD_08_viewing_applies_to_the_next_image(qtbot, tmp_path):
    """AC-075-7: the initial window and size on open apply from the next
    image on, in every slot; what is on screen keeps its view."""
    a = _app(qtbot)
    _open(a, qtbot, tmp_path)
    panel = a.active_slot.image_panel
    assert panel.window_level() == pytest.approx((30, 10))
    assert not panel.actual_size
    dialog = _settings(a, qtbot)
    dialog.rows["initial_window"]._radios[ss.WINDOW_FULL_RANGE].click()
    dialog.rows["open_size"]._radios[ss.SIZE_ACTUAL].click()
    assert panel.window_level() == pytest.approx((30, 10))   # unchanged
    assert not panel.actual_size
    _open(a, qtbot, tmp_path, "w2.dcm")
    assert panel.window_level() == pytest.approx((31.5, 63))
    assert panel.actual_size
    # A slot added later opens the same way.
    a.set_slot_layout(2)
    assert a.slots[1].image_panel.full_range_on_open
    assert a.slots[1].image_panel.actual_size_on_open
    # Back to the defaults.
    dialog.show_category("Viewing")
    dialog.restore_defaults()
    _open(a, qtbot, tmp_path, "w3.dcm")
    assert panel.window_level() == pytest.approx((30, 10))
    assert not panel.actual_size


# ── TC-SETD-09 ───────────────────────────────────────────────────────────────

def test_TC_SETD_09_log_preferences(qtbot):
    """AC-075-8: log detail and paths apply at once, unless the environment
    decides them."""
    a = _app(qtbot)
    dialog = _settings(a, qtbot)
    root = logging.getLogger(diagnostics.ROOT_LOGGER)
    dialog.rows["log_detail"]._radios[ss.LOG_DETAILED].click()
    assert root.level == logging.DEBUG
    dialog.rows["log_detail"]._radios[ss.LOG_NORMAL].click()
    assert root.level == diagnostics.DEFAULT_LEVEL
    assert not diagnostics.paths_are_logged()
    dialog.rows["log_paths"].control.setChecked(True)
    assert diagnostics.paths_are_logged()
    dialog.rows["log_paths"].control.setChecked(False)
    assert not diagnostics.paths_are_logged()


def test_TC_SETD_09b_environment_wins(monkeypatch):
    """AC-075-8: the variables, when set, decide over the preferences."""
    monkeypatch.setenv(diagnostics.LOG_PATHS_ENV, "0")
    diagnostics.set_log_preferences(paths=True)
    assert not diagnostics.paths_are_logged()
    monkeypatch.setenv(diagnostics.LOG_PATHS_ENV, " ")       # blank is unset
    assert diagnostics.paths_are_logged()
    root = logging.getLogger(diagnostics.ROOT_LOGGER)
    root.setLevel(logging.WARNING)
    monkeypatch.setenv(diagnostics.LOG_LEVEL_ENV, "warning")
    diagnostics.set_log_preferences(detailed=True)
    assert root.level == logging.WARNING


# ── TC-SETD-10 ───────────────────────────────────────────────────────────────

def test_TC_SETD_10_restore_session_off(qtbot):
    """AC-075-9: with Restore window and slot layout off, the next window opens
    at the design's size and layout, and a later one with it on as left."""
    first = _app(qtbot)
    first.resize(900, 650)
    first.set_slot_layout(2)
    first.close()
    first.store.set(ss.RESTORE_SESSION, False)
    second = DicomViewerApp()
    qtbot.addWidget(second)
    assert second.slot_layout == 1
    assert (second.width(), second.height()) == (1400, 800)
    assert second.store.get(ss.LAYOUT) == 2                  # kept, not used
    second.store.set(ss.RESTORE_SESSION, True)
    third = DicomViewerApp()
    qtbot.addWidget(third)
    assert third.slot_layout == 2


# ── TC-SETD-11 ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("theme_id", sorted(themes.THEMES))
def test_TC_SETD_11_controls_are_drawn_in_each_theme(qtbot, theme_id):
    """AC-075-10: an unchecked check box, a radio button and a spin box show
    their edges in either theme, enabled or locked."""
    a = _app(qtbot)
    a.set_theme(theme_id)
    dialog = _settings(a, qtbot)
    dialog.show_category("Diagnostics")
    QApplication.processEvents()

    def shows(widget, token):
        """Whether *widget* has a pixel of *token*'s colour, give or take
        the antialiasing of a round edge."""
        want = themes.color(token)
        image = widget.grab().toImage()
        return any(
            abs(c.red() - want.red()) + abs(c.green() - want.green())
            + abs(c.blue() - want.blue()) <= 30
            for c in (image.pixelColor(x, y)
                      for x in range(image.width()) for y in range(image.height())))

    box = dialog.rows["log_paths"].control
    assert not box.isChecked()
    assert shows(box, "border-strong")
    assert shows(dialog.rows["log_detail"]._radios[ss.LOG_DETAILED], "border-strong")
    dialog.show_category("General")
    QApplication.processEvents()
    assert shows(dialog.rows["recent_limit"].control, "border-strong")
    box.setChecked(True)
    assert shows(box, "btn-bg")


# ── TC-SETD-12 ───────────────────────────────────────────────────────────────

def test_TC_SETD_12_rows_grow_with_their_words(qtbot):
    """AC-075-10: at the window's smallest, a row is as tall as its wrapped
    words, also once a change has added to them; nothing scrolls across."""
    a = _app(qtbot)
    dialog = _settings(a, qtbot)
    dialog.resize(dialog.minimumSize())
    assert dialog.width() <= 700 and dialog.height() <= 440
    for category in ("General", "Diagnostics"):
        dialog.show_category(category)
        a.store.set(ss.RESTORE_SESSION, False)
        a.store.set(ss.LOG_PATHS, True)
        a.store.set(ss.RECENT_LIMIT, 4)
        for _ in range(3):
            QApplication.processEvents()
        page = dialog.pages.currentWidget()
        assert not page.horizontalScrollBar().isVisible()
        for widget in dialog._page_rows[dialog.list.currentRow()]:
            for label in (widget.label, widget.description):
                assert label.height() >= label.heightForWidth(label.width())
            assert widget.geometry().right() <= page.viewport().width()
            assert widget.reset_button.isHidden() or (
                widget.reset_button.geometry().right() <= widget.width())
