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

# Headless Qt must be set before any Qt import happens.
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
from dicomviewer.editing import (  # noqa: E402
    EDITING_ENV, editing_mode, reset_editing_mode,
)
from PySide6.QtWidgets import QFileDialog, QMessageBox, QInputDialog  # noqa: E402
from PySide6.QtCore import QSettings  # noqa: E402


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


@pytest.fixture(autouse=True)
def _delete_windows(monkeypatch):
    """Delete every main window a test leaves behind, once the test is over.

    ``qtbot`` closes the windows it was given but does not delete them, and
    each one left alive is restyled again by every later theme change, so
    the theme tests slow down as the run goes on. Torn down after ``qtbot``
    (an autouse fixture is set up first) and before ``monkeypatch`` undoes the
    test's stubs, which it depends on so that a close here still meets them.
    """
    yield
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication
    windows = [w for w in QApplication.topLevelWidgets()
               if isinstance(w, appmod.DicomViewerApp)]
    for window in windows:
        if window.isVisible():
            window.close()
        window.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


class _MemoryKeyring:
    """A credential store that lives in the test, never the machine's own."""

    priority = 1

    def __init__(self):
        self.passwords: dict[tuple[str, str], str] = {}

    def get_password(self, service, user):
        return self.passwords.get((service, user))

    def set_password(self, service, user, password):
        self.passwords[(service, user)] = password

    def delete_password(self, service, user):
        import keyring.errors
        if self.passwords.pop((service, user), None) is None:
            raise keyring.errors.PasswordDeleteError(user)


@pytest.fixture(autouse=True)
def memory_keyring(monkeypatch):
    """Every test's PACS passwords in memory (SRS-062): the suite never reads
    or writes the real Keychain or Credential Manager."""
    from keyring.backend import KeyringBackend
    import keyring

    store = _MemoryKeyring()
    backend = type("MemoryKeyring", (KeyringBackend,), {
        "priority": 1,
        "get_password": lambda self, s, u: store.get_password(s, u),
        "set_password": lambda self, s, u, p: store.set_password(s, u, p),
        "delete_password": lambda self, s, u: store.delete_password(s, u),
    })()
    previous = keyring.get_keyring()
    keyring.set_keyring(backend)
    yield store
    keyring.set_keyring(previous)


@pytest.fixture
def app_module():
    """The module holding the main window (``dicomviewer.app.window``)."""
    return appmod


# ── Editing gate (SRS-043) ───────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def _editing_session(monkeypatch):
    """Run every test in an editing session, and never leak the resolved mode.

    The suite was written against a build in which editing was unconditional,
    and the behaviour it verifies -- SRS-017 to SRS-022, SRS-032, SRS-034,
    SRS-035 -- is the behaviour of an editing session. SRS-043 made that a
    session mode with the opposite default, so the mode is set here rather
    than repeated in every test that edits; the gate's own tests
    (``tests/test_editing_gate.py``) set it themselves through ``editing_env``.

    The reset on both sides matters more than the variable: the mode is
    resolved once per process and cached, so a test that left it resolved
    would decide the mode for every test after it.
    """
    monkeypatch.setenv(EDITING_ENV, "1")
    reset_editing_mode()
    yield
    reset_editing_mode()


@pytest.fixture
def editing_env(monkeypatch):
    """Return a helper setting ``DICOMVIEWER_EDITING`` for one test.

    ``editing_env(value)`` puts *value* in the environment -- ``None`` removes
    the variable -- drops the cached mode so the next read resolves afresh, and
    returns the resolved :class:`~dicomviewer.editing.EditingMode`.
    """
    def _install(value):
        if value is None:
            monkeypatch.delenv(EDITING_ENV, raising=False)
        else:
            monkeypatch.setenv(EDITING_ENV, value)
        reset_editing_mode()
        return editing_mode()
    return _install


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
