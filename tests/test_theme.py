"""SRS-047 — colour themes (Widget / Integration).

TC-THEME-01 .. TC-THEME-09. Isolated QSettings scope (``iso_settings``).
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

import pytest
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QWidget

from dicomviewer.app.window import DicomViewerApp
from dicomviewer.ui import theme as themes
from factory import ds_nested_sq

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")

TOKENS = Path(__file__).resolve().parent.parent / "aidocs" / "design" / "tokens.json"


def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    return a


@pytest.fixture(autouse=True)
def _restore_default_theme():
    """Leave the application in the default theme for the tests after these."""
    yield
    themes.apply_theme(QApplication.instance(), themes.theme_named(None))


# ── TC-THEME-01 ──────────────────────────────────────────────────────────────

def test_TC_THEME_01_default_is_dark(qtbot):
    """AC-047-1."""
    a = _app(qtbot)
    assert a.theme.id == "dark"
    assert a.theme_actions["dark"].isChecked()
    assert QApplication.instance().palette().window().color() == QColor("#191a1b")


# ── TC-THEME-02 ──────────────────────────────────────────────────────────────

def test_TC_THEME_02_view_menu_switches_exclusively(qtbot):
    """AC-047-2."""
    a = _app(qtbot)
    assert [act.text() for act in a.theme_actions.values()] == [
        "Dark 2026", "Quiet Light"]
    a.theme_actions["light"].trigger()
    assert a.theme.id == "light"
    assert a.theme_actions["light"].isChecked()
    assert not a.theme_actions["dark"].isChecked()
    assert QApplication.instance().palette().window().color() == QColor("#f2f2f2")
    assert "#705697" in QApplication.instance().styleSheet()


# ── TC-THEME-03 ──────────────────────────────────────────────────────────────

def test_TC_THEME_03_toolbar_toggle(qtbot):
    """AC-047-3."""
    a = _app(qtbot)
    toggle = a.theme_toggle_action
    assert not toggle.icon().isNull()
    assert toggle.text() == "Switch to Quiet Light"
    assert toggle.toolTip() == "Switch to Quiet Light"
    dark_icon = toggle.icon().pixmap(16, 16).toImage()
    toggle.trigger()
    assert a.theme.id == "light"
    assert toggle.text() == "Switch to Dark 2026"
    assert toggle.icon().pixmap(16, 16).toImage() != dark_icon   # moon, not sun
    toggle.trigger()
    assert a.theme.id == "dark"


# ── TC-THEME-04 ──────────────────────────────────────────────────────────────

def test_TC_THEME_04_choice_remembered(qtbot):
    """AC-047-4."""
    a = _app(qtbot)
    a.set_theme("light")
    assert a.settings.value(themes.THEME_SETTING) == "light"
    b = _app(qtbot)
    assert b.theme.id == "light"
    assert b.theme_actions["light"].isChecked()

    b.settings.setValue(themes.THEME_SETTING, "sepia")
    c = _app(qtbot)
    assert c.theme.id == "dark"


# ── TC-THEME-05 ──────────────────────────────────────────────────────────────

def test_TC_THEME_05_tokens_match_design_system():
    """AC-047-5: every token the theme holds has the design system's value."""
    design = json.loads(TOKENS.read_text(encoding="utf-8"))
    values = {t["name"]: t["value"] for t in design["color"]["tokens"]}
    for theme in themes.THEMES.values():
        for name, value in theme.colors.items():
            assert name in values, name
            assert value.lower() == values[name][theme.id].lower(), (theme.id, name)
    assert [t["id"] for t in design["color"]["themes"]][0] == themes.DEFAULT_THEME


# ── TC-THEME-06 ──────────────────────────────────────────────────────────────

def test_TC_THEME_06_viewport_black_in_both_themes(qtbot):
    """AC-047-6."""
    a = _app(qtbot)
    assert a.image_panel._scroll.objectName() == themes.VIEWPORT
    assert a._sector_panel.objectName() == themes.VIEWPORT
    for theme in themes.THEMES.values():
        a.set_theme(theme.id)
        assert theme["viewport"] == "#000000"
        sheet = QApplication.instance().styleSheet()
        assert re.search(r"#viewport[^{]*\{ background: #000000; \}", sheet)
        grey = QColor(theme["overlay-fg"])
        assert grey.red() == grey.green() == grey.blue()


# ── TC-THEME-07 ──────────────────────────────────────────────────────────────

def test_TC_THEME_07_dimmed_rows_follow_switch(qtbot):
    """AC-047-7: Item rows and the placeholder are recoloured in place."""
    a = _app(qtbot)
    placeholder = a.tag_tree.invisibleRootItem().child(0)
    a.set_theme("light")
    assert placeholder.foreground(0).color() == QColor(themes.LIGHT["fg-muted"])

    a.tag_tree.populate(ds_nested_sq(1))
    item_rows = [it for it in a.tag_tree.findItems(
        "Item", _contains_recursive()) if it.text(0).startswith("Item ")]
    assert item_rows
    a.set_theme("dark")
    for row in item_rows:
        assert row.foreground(0).color() == QColor(themes.DARK["fg-muted"])


def _contains_recursive():
    from PySide6.QtCore import Qt
    return Qt.MatchFlag.MatchContains | Qt.MatchFlag.MatchRecursive


# ── TC-THEME-08 ──────────────────────────────────────────────────────────────

def test_TC_THEME_08_switch_logged(qtbot, caplog):
    """AC-047-8."""
    a = _app(qtbot)
    with caplog.at_level(logging.INFO):
        a.set_theme("light")
    assert any("Theme: Quiet Light" in r.getMessage() for r in caplog.records)


# ── TC-THEME-09 ──────────────────────────────────────────────────────────────

def test_TC_THEME_09_no_widget_styles_itself(qtbot):
    """AC-047-9: the application style sheet is the only one."""
    a = _app(qtbot)
    a.tag_tree.populate(ds_nested_sq(1))
    styled = [w for w in a.findChildren(QWidget) if w.styleSheet()]
    assert styled == []
