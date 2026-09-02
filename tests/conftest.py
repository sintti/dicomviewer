"""Shared pytest fixtures for the DICOM Viewer suite.

Runs headless (``QT_QPA_PLATFORM=offscreen``) so widget/integration/E2E tests
need no display. ``pytest-qt`` provides the ``qtbot`` fixture and a session
``QApplication``; the helpers here add monkeypatch shims for the native Qt
dialogs and an isolated ``QSettings`` scope, per TEST_PLAN §5–§6.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Headless Qt must be set before any PyQt import happens.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# Make the application module importable (repo root is the parent of tests/).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

import pydicom  # noqa: E402
# Strict read validation: a device value that violates its VR (e.g. a DS with a
# comma decimal) must raise on access, which is the SRS-013 "unreadable element"
# contract the spec was reverse-engineered against. pydicom 3 defaults to WARN;
# the suite pins RAISE so that contract is exercised deterministically.
pydicom.config.settings.reading_validation_mode = pydicom.config.RAISE

from dicomviewer.app import window as appmod  # noqa: E402  (holds the
# window's QSettings reference, which iso_settings redirects)
from PyQt6.QtWidgets import QFileDialog, QMessageBox, QInputDialog  # noqa: E402
from PyQt6.QtCore import QSettings  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _qapp_session(qapp):
    """Ensure a single headless QApplication for the whole session."""
    return qapp


@pytest.fixture(scope="session", autouse=True)
def _default_discard_on_close(_qapp_session):
    """Give ``QMessageBox.question`` a non-blocking default for the whole session.

    Finding D1's fix runs the unsaved-edit guard from ``closeEvent``, and
    ``qtbot`` closes registered widgets *after* the per-test ``monkeypatch``
    stubs have been undone -- so a test that ends dirty would reach the real
    modal there and hang the run. Installing the default directly (not via
    monkeypatch) means a test's own ``qmb`` stub still takes precedence and is
    restored to this safe default rather than to the blocking original.
    """
    QMessageBox.question = staticmethod(
        lambda *a, **k: QMessageBox.StandardButton.Discard)


@pytest.fixture
def app_module():
    """The module holding the main window (``dicomviewer.app.window``)."""
    return appmod


# ── Native-dialog monkeypatch helpers (TEST_PLAN §2 / §5) ─────────────────────

@pytest.fixture
def qfd(monkeypatch):
    """Return a helper to stub QFileDialog static methods to a fixed path.

    ``qfd(path)`` makes ``getOpenFileName`` and ``getSaveFileName`` return
    ``(path, "")``. An empty string models a cancelled dialog.
    """
    def _install(path):
        ret = (str(path), "")
        monkeypatch.setattr(QFileDialog, "getOpenFileName",
                            staticmethod(lambda *a, **k: ret))
        monkeypatch.setattr(QFileDialog, "getSaveFileName",
                            staticmethod(lambda *a, **k: ret))
        return ret
    return _install


@pytest.fixture
def qmb(monkeypatch):
    """Return a helper to stub QMessageBox.question/warning/critical.

    ``qmb(button)`` makes ``question`` return ``button`` (a StandardButton) and
    records every call. Returns the call-record list.
    """
    calls = []

    def _install(button=None):
        def _rec(name):
            def _f(*a, **k):
                calls.append((name, a, k))
                return button
            return staticmethod(_f)
        monkeypatch.setattr(QMessageBox, "question", _rec("question"))
        monkeypatch.setattr(QMessageBox, "warning", _rec("warning"))
        monkeypatch.setattr(QMessageBox, "critical", _rec("critical"))
        monkeypatch.setattr(QMessageBox, "information", _rec("information"))
        return calls
    return _install


@pytest.fixture
def qid(monkeypatch):
    """Return a helper to stub QInputDialog.getText.

    ``qid(text, ok)`` makes ``getText`` return ``(text, ok)``.
    """
    def _install(text, ok=True):
        monkeypatch.setattr(QInputDialog, "getText",
                            staticmethod(lambda *a, **k: (text, ok)))
        return (text, ok)
    return _install


@pytest.fixture
def iso_settings(monkeypatch, tmp_path):
    """Isolate QSettings to a temp INI scope so tests never touch the real one."""
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                      str(tmp_path))
    monkeypatch.setattr(
        appmod, "QSettings",
        lambda *a, **k: QSettings(QSettings.Format.IniFormat,
                                  QSettings.Scope.UserScope,
                                  "DicomViewerTest", "DicomViewerTest"),
        raising=False,
    )
    return tmp_path
