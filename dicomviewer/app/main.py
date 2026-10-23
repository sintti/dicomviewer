"""Command-line entry point and the headless self-test seam."""

import os
import sys

from PySide6.QtCore import QSettings
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMessageBox

from dicomviewer.app import settings_store
from dicomviewer.app.application import DicomApplication
from dicomviewer.app.window import DicomViewerApp
from dicomviewer.diagnostics import (
    LOG_LEVEL_ENV, configure_logging, environment_decides, environment_line,
    get_logger, install_excepthook, set_log_preferences, set_token_key,
)
from dicomviewer.editing import EDITING_ENV, editing_mode
from dicomviewer.platform import resource_path
from dicomviewer.version import version_string

_VERSION_FLAGS = ("--version", "-V")


def _requests_version(argv) -> bool:
    """Whether the argument list asks for the version and nothing else.

    Only the first argument is considered, matching how the path argument
    below is read: a version request is a whole invocation, not a modifier.
    """
    return len(argv) > 1 and argv[1] in _VERSION_FLAGS


def main():
    # Answered before any Qt object exists, so `--version` works on a machine
    # that cannot open a display.
    if _requests_version(sys.argv):
        print(version_string())
        return

    # Before the window, so that a failure while building it is in the log, and
    # before the hook, so the hook has somewhere to write.
    # The settings' log detail, unless DICOMVIEWER_LOG_LEVEL says otherwise.
    store = settings_store.SettingsStore(QSettings("DicomViewer", "DicomViewer"))
    detailed = store.get(settings_store.LOG_DETAIL) == settings_store.LOG_DETAILED
    configure_logging(level=None if environment_decides(LOG_LEVEL_ENV) or not detailed
                      else "debug")
    set_log_preferences(paths=store.get(settings_store.LOG_PATHS))
    install_excepthook()
    log = get_logger(__name__)
    # The environment is repeated at the head of every session: a log read a
    # week later has to say which build produced it without the reader having
    # to ask, and a rotation can drop the line that said so.
    log.info("Starting %s", version_string())
    log.info("Environment: %s", environment_line())

    app = DicomApplication(sys.argv)
    app.setApplicationName("DicomViewer")
    app.setOrganizationName("DicomViewer")
    app.setApplicationDisplayName("DICOM Viewer")
    app.setWindowIcon(QIcon(resource_path("icon.svg")))

    # macOS: closing the window (red dot / Cmd+W) should not quit the app —
    # it stays running in the Dock, and reactivating reopens the window.
    # Other platforms keep the standard "quit on last window closed" behavior.
    if sys.platform == "darwin":
        app.setQuitOnLastWindowClosed(False)

    # Before anything logs a path: the tokens in this session's log are keyed
    # with this installation's own secret.
    set_token_key(_install_token_key())

    window = DicomViewerApp()
    app.set_window(window)

    # Logged once the window has resolved it -- the remembered menu choice is
    # read with the window's settings -- and before any file is opened, so the
    # line saying which mode the session started in sits at the head of the
    # log. "Could this user have changed the file?" is a support question.
    mode = editing_mode()
    if mode.unrecognised is not None:
        log.warning("Unrecognised %s value %r; this session is %s",
                    EDITING_ENV, mode.unrecognised, mode.label)
    log.info("Mode: %s (from %s)", mode.label, mode.source)
    window.show()

    # Headless self-test seam: when DICOMVIEWER_SELFTEST is set, replace the
    # blocking message boxes with stdout-printing shims, report the window
    # title / tree state once the event loop is running, then quit. Lets a
    # subprocess exercise the command-line argument path without a hung loop.
    if os.environ.get("DICOMVIEWER_SELFTEST"):
        # Said in the log, because in this mode every message box is answered
        # without being shown: a session that ran it by accident must say so.
        # Info, not a warning: the packaged smoke test (TC-E2E-09) runs in this
        # mode and fails on any warning.
        log.info("Self-test mode: message boxes are answered automatically")
        _install_selftest_hooks(app, window)

    # Platforms pass option tokens of their own here (macOS' -psn_0_... among
    # them) and those must not pop a dialog. Anything not shaped like an option
    # is treated as a path, so a genuine but missing path still reports itself
    # rather than being swallowed.
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        window.load_file(sys.argv[1])

    sys.exit(app.exec())


#: Where the path-token key is kept, in the application's settings.
TOKEN_KEY_SETTING = settings_store.TOKEN_KEY.key


def _install_token_key(settings=None) -> bytes:
    """This installation's path-token key, made on first use and kept."""
    import secrets

    store = settings_store.SettingsStore(settings or QSettings("DicomViewer", "DicomViewer"))
    stored = store.get(settings_store.TOKEN_KEY)
    try:
        key = bytes.fromhex(stored)
    except ValueError:
        key = b""
    if len(key) != 32:
        key = secrets.token_bytes(32)
        store.set(settings_store.TOKEN_KEY, key.hex())
    return key


def _selftest_emit(line):
    """Write one self-test report line to stdout and, if named, to a file.

    A windowed frozen build has no stdout at all -- PyInstaller sets
    ``sys.stdout`` to None when ``console=False`` -- so the packaged-build
    smoke test (TC-E2E-09) names a file in ``DICOMVIEWER_SELFTEST_OUT``
    and reads the report from there instead.
    """
    print(line, flush=True)
    out = os.environ.get("DICOMVIEWER_SELFTEST_OUT")
    if out:
        with open(out, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")


def _install_selftest_hooks(app, window):
    from PySide6.QtCore import QTimer

    def _shim(*args, **kwargs):
        title = args[1] if len(args) > 1 else kwargs.get("title", "")
        _selftest_emit(f"DIALOG={title}")
        return QMessageBox.StandardButton.Ok

    for _name in ("warning", "critical", "information", "question"):
        setattr(QMessageBox, _name, staticmethod(_shim))

    def _report():
        # Timers fire while a file is read off the UI thread; report on the
        # window as it stands once the command-line file has been opened.
        if window._loading:
            QTimer.singleShot(20, _report)
            return
        root = window.tag_tree.invisibleRootItem()
        row0 = root.child(0).text(0) if root.childCount() else ""
        icon = "present" if os.path.exists(resource_path("icon.svg")) else "missing"
        _selftest_emit(f"TITLE={window.windowTitle()}")
        _selftest_emit(f"TREE_ROW0={row0}")
        _selftest_emit(f"ICON={icon}")
        app.quit()

    QTimer.singleShot(0, _report)
