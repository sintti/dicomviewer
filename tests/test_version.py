"""SRS-039 — release identity (Unit / Widget / Integration).

Covers the version constant itself, the diagnostics block built from it, the
About dialog that surfaces it, the Help menu entry that opens the dialog, and
the two places outside the application that must not restate the version: the
``--version`` command line and the macOS bundle's Info.plist.

TC-VER-01 .. TC-VER-12.
"""

from __future__ import annotations

import importlib
import re

import pytest
from PySide6.QtGui import QAction, QGuiApplication
from PySide6.QtWidgets import QMenu

import dicomviewer
from dicomviewer.app.main import _requests_version
from dicomviewer.app.window import DicomViewerApp
from dicomviewer.ui.about_dialog import AboutDialog
from dicomviewer.version import (
    APP_NAME, VERSION_INFO, __version__, build_environment, diagnostics_text,
    packaging_kind, version_string,
)
from packaging_meta import setup_kwargs


# ── TC-VER-01 ────────────────────────────────────────────────────────────────

def test_TC_VER_01_version_is_dotted_numeric():
    """AC-039-1 — the constant is a dotted numeric release identifier."""
    assert re.fullmatch(r"\d+(\.\d+)+", __version__)


# ── TC-VER-02 ────────────────────────────────────────────────────────────────

def test_TC_VER_02_version_info_matches_version_string():
    """AC-039-1 — VERSION_INFO is the same release, parsed for comparison."""
    assert VERSION_INFO == tuple(int(part) for part in __version__.split("."))
    assert all(isinstance(part, int) for part in VERSION_INFO)


# ── TC-VER-03 ────────────────────────────────────────────────────────────────

def test_TC_VER_03_package_reexports_version():
    """AC-039-2 — ``dicomviewer.__version__`` is the same object."""
    assert dicomviewer.__version__ == __version__


# ── TC-VER-04 ────────────────────────────────────────────────────────────────

def test_TC_VER_04_version_string_names_product_and_release():
    """AC-039-2 — the human-readable identity carries both name and version."""
    assert version_string() == f"{APP_NAME} {__version__}"


# ── TC-VER-05 ────────────────────────────────────────────────────────────────

def test_TC_VER_05_build_environment_reports_every_field():
    """AC-039-3 — the diagnostics record names the build and its dependencies."""
    environment = build_environment()
    for key in ("Application", "Packaging", "Python", "OS", "Qt", "PySide6",
                "pydicom", "numpy", "pypdfium2", "PDFium"):
        assert environment[key]
    assert environment["Application"] == version_string()
    # The suite runs from a checkout, never a frozen build.
    assert packaging_kind() == "source"


# ── TC-VER-06 ────────────────────────────────────────────────────────────────

def test_TC_VER_06_missing_dependency_is_reported_not_raised(monkeypatch):
    """AC-039-4 — an unimportable dependency costs its own row, not the report."""
    real_import_module = importlib.import_module

    def _fail_pydicom(name, *args, **kwargs):
        if name == "pydicom":
            raise ImportError("simulated")
        return real_import_module(name, *args, **kwargs)

    monkeypatch.setattr(
        "dicomviewer.version.importlib.import_module", _fail_pydicom)

    environment = build_environment()
    assert environment["pydicom"] == "not installed"
    assert environment["Python"]           # the rest of the report survives


# ── TC-VER-07 ────────────────────────────────────────────────────────────────

def test_TC_VER_07_diagnostics_text_is_key_value_lines():
    """AC-039-3 — the clipboard block is one ``Key: value`` line per field."""
    lines = diagnostics_text().splitlines()
    assert lines == [f"{k}: {v}" for k, v in build_environment().items()]
    assert any(__version__ in line for line in lines)


# ── TC-VER-08 ────────────────────────────────────────────────────────────────

def test_TC_VER_08_about_dialog_shows_version_and_diagnostics(qtbot):
    """AC-039-5 — About states the version and shows the environment block."""
    dialog = AboutDialog()
    qtbot.addWidget(dialog)

    assert __version__ in dialog.version_label.text()
    assert APP_NAME in dialog.windowTitle()
    assert "Python: " in dialog.diagnostics.toPlainText()


# ── TC-VER-09 ────────────────────────────────────────────────────────────────

def test_TC_VER_09_copy_diagnostics_puts_block_on_clipboard(qtbot):
    """AC-039-6 — Copy Diagnostics fills the clipboard with the same text."""
    dialog = AboutDialog()
    qtbot.addWidget(dialog)

    QGuiApplication.clipboard().clear()
    dialog.copy_button.click()

    assert QGuiApplication.clipboard().text() == dialog.diagnostics.toPlainText()


# ── TC-VER-10 ────────────────────────────────────────────────────────────────

@pytest.mark.usefixtures("iso_settings")
def test_TC_VER_10_help_menu_opens_about(qtbot, monkeypatch):
    """AC-039-5 — the window carries a Help entry that opens the dialog."""
    window = DicomViewerApp()
    qtbot.addWidget(window)

    titles = [menu.title() for menu in window.menuBar().findChildren(QMenu)]
    assert "&Help" in titles

    action = next(a for a in window.findChildren(QAction)
                  if a.text() == f"About {APP_NAME}")
    assert action.menuRole() == QAction.MenuRole.AboutRole

    opened = []
    monkeypatch.setattr(
        "dicomviewer.app.window.AboutDialog",
        lambda parent=None: type("Stub", (), {"exec": lambda self: opened.append(True)})(),
    )
    action.trigger()
    assert opened == [True]


# ── TC-VER-11 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("argv,expected", [
    (["main.py", "--version"], True),
    (["main.py", "-V"], True),
    (["main.py"], False),
    (["main.py", "/path/to/file.dcm"], False),
    (["main.py", "-psn_0_12345"], False),
])
def test_TC_VER_11_version_flag_recognised(argv, expected):
    """AC-039-7 — only an explicit version flag is a version request."""
    assert _requests_version(argv) is expected


# ── TC-VER-12 ────────────────────────────────────────────────────────────────

@pytest.mark.packaged
def test_TC_VER_12_plist_version_derives_from_the_constant(monkeypatch):
    """AC-039-8 — the macOS bundle states the same version, not a copy of it."""
    captured = setup_kwargs(monkeypatch)
    plist = captured["options"]["py2app"]["plist"]

    assert captured["version"] == __version__
    assert plist["CFBundleVersion"] == __version__
    assert plist["CFBundleShortVersionString"] == __version__
