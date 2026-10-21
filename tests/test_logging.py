"""SRS-042 — structured logging and the diagnostics view (Unit / Widget / Integration).

Covers the configuration seam (level, directory, rotation, failure), the
redaction rule that makes a log safe to send, the recent-problems record, the
per-file context, the report the dialog copies, and the application call sites
that feed all of it.

TC-LOG-01 .. TC-LOG-37.
"""

from __future__ import annotations

import logging
import sys

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QGuiApplication

from dicomviewer import diagnostics
from dicomviewer.app.window import DicomViewerApp
from dicomviewer.diagnostics import (
    LOG_BACKUP_COUNT, LOG_DIR_ENV, LOG_FILENAME, LOG_LEVEL_ENV, LOG_PATHS_ENV,
    MAX_LOG_BYTES, PROBLEM_LEVEL, RECENT_PROBLEMS_LIMIT, clear_problems,
    configure_logging, context_summary, current_state, describe_dataset,
    diagnostics_report, get_logger, install_excepthook, log_directory,
    path_for_log, path_token, recent_problems, redact, reset_logging,
    resolve_level, scrub_values,
)
from dicomviewer.ui.problems_dialog import ProblemsDialog
from dicomviewer.version import diagnostics_text
from pydicom.dataelem import DataElement

from factory import ds_bad_element, ds_min, ds_monochrome2

pytestmark = pytest.mark.usefixtures("qapp")


# ── helpers ──────────────────────────────────────────────────────────────────

@pytest.fixture
def logging_env(tmp_path, monkeypatch):
    """Configure logging into a temp directory, with the env vars cleared.

    Logging is process-global, so every test that touches it has to leave the
    tree as it found it; the teardown removes the handlers this installed.
    """
    for name in (LOG_LEVEL_ENV, LOG_PATHS_ENV, LOG_DIR_ENV):
        monkeypatch.delenv(name, raising=False)
    directory = tmp_path / "logs"
    state = configure_logging(directory=directory, force=True)
    yield state
    reset_logging()


def _log_text(state=None) -> str:
    state = state or current_state()
    return state.log_path.read_text(encoding="utf-8")


def _window(qtbot):
    window = DicomViewerApp()
    qtbot.addWidget(window)
    return window


def _dicom(tmp_path, ds=None, name="a.dcm"):
    path = tmp_path / name
    (ds or ds_min()).save_as(str(path), enforce_file_format=False)
    return str(path)


def _comma_ds_file(path):
    """A file on disk whose DS element (0028,1051) stores '1,5 ', as TC-E2E-08.

    Written valid and then edited in place: a comma decimal cannot be written
    through pydicom under the suite's strict validation, which is the point --
    this is a file a device produced, not one this application would write.
    """
    ds = ds_min()
    ds.add(DataElement(0x00281051, "DS", "1.5 "))
    ds.save_as(str(path), enforce_file_format=False)
    path.write_bytes(path.read_bytes().replace(b"1.5 ", b"1,5 "))
    return str(path)


def _row_with_vr(window, vr):
    """The first top-level tree row holding an element of *vr*, and its element."""
    root = window.tag_tree.invisibleRootItem()
    for i in range(root.childCount()):
        item = root.child(i)
        element = item.data(0, Qt.ItemDataRole.UserRole)
        if element is not None and element.VR == vr:
            return item, element
    raise AssertionError(f"no {vr} row in the tree")

# ── TC-LOG-01 ────────────────────────────────────────────────────────────────

def test_TC_LOG_01_level_names_and_numbers_resolve():
    """AC-042-1 — the documented names, any case, and a numeric level."""
    assert resolve_level("debug") == (logging.DEBUG, None)
    assert resolve_level("WARNING") == (logging.WARNING, None)
    assert resolve_level(" Error ") == (logging.ERROR, None)
    assert resolve_level("25") == (25, None)


# ── TC-LOG-02 ────────────────────────────────────────────────────────────────

def test_TC_LOG_02_unset_level_is_the_default_and_no_complaint():
    """AC-042-1 — unset and empty are not mistakes and are not reported."""
    assert resolve_level(None) == (diagnostics.DEFAULT_LEVEL, None)
    assert resolve_level("   ") == (diagnostics.DEFAULT_LEVEL, None)


# ── TC-LOG-03 ────────────────────────────────────────────────────────────────

def test_TC_LOG_03_unrecognised_level_falls_back_and_says_so(tmp_path, monkeypatch):
    """AC-042-2 — the unrecognised value and the level actually in force."""
    monkeypatch.delenv(LOG_PATHS_ENV, raising=False)
    monkeypatch.setenv(LOG_LEVEL_ENV, "verbose")
    state = configure_logging(directory=tmp_path / "logs", force=True)
    try:
        assert state.level == diagnostics.DEFAULT_LEVEL
        problems = recent_problems()
        assert len(problems) == 1
        assert "verbose" in problems[0].message
        assert "INFO" in problems[0].message
        assert LOG_LEVEL_ENV in problems[0].message
    finally:
        reset_logging()


# ── TC-LOG-04 ────────────────────────────────────────────────────────────────

def test_TC_LOG_04_log_directory_is_per_user_and_per_platform(monkeypatch, tmp_path):
    """AC-042-3 — each platform's own location, and an explicit override."""
    monkeypatch.delenv(LOG_DIR_ENV, raising=False)

    monkeypatch.setattr(sys, "platform", "darwin")
    assert log_directory().parts[-3:-1] == ("Library", "Logs")

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "AppData" / "Local"))
    assert log_directory().parts[-1] == "Logs"
    assert str(tmp_path) in str(log_directory())

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    assert log_directory() == tmp_path / "state" / "dicomviewer" / "logs"

    monkeypatch.setenv(LOG_DIR_ENV, str(tmp_path / "elsewhere"))
    assert log_directory() == tmp_path / "elsewhere"


# ── TC-LOG-05 ────────────────────────────────────────────────────────────────

def test_TC_LOG_05_rotating_file_is_created_and_written(logging_env):
    """AC-042-3, AC-042-4 — a bounded rotating file, and lines reach it."""
    assert logging_env.log_path.name == LOG_FILENAME
    assert logging_env.log_path.parent.is_dir()

    handlers = [h for h in logging_env.handlers
                if isinstance(h, logging.handlers.RotatingFileHandler)]
    assert len(handlers) == 1
    assert handlers[0].maxBytes == MAX_LOG_BYTES
    assert handlers[0].backupCount == LOG_BACKUP_COUNT

    get_logger("dicomviewer.test").info("hello from the suite")
    text = _log_text(logging_env)
    assert "hello from the suite" in text
    assert "INFO" in text and "dicomviewer.test" in text


# ── TC-LOG-06 ────────────────────────────────────────────────────────────────

def test_TC_LOG_06_configuration_is_idempotent(logging_env, tmp_path):
    """AC-042-5 — a second call changes nothing; only force rebuilds."""
    tree = logging.getLogger("dicomviewer")
    again = configure_logging(directory=tmp_path / "other")
    assert again is logging_env
    assert all(handler in tree.handlers for handler in logging_env.handlers)

    get_logger("dicomviewer.test").warning("said once")
    assert _log_text(logging_env).count("said once") == 1

    rebuilt = configure_logging(directory=tmp_path / "other", force=True)
    assert rebuilt is not logging_env
    assert rebuilt.log_path.parent == tmp_path / "other"
    # The old handlers went with the old state rather than being left attached.
    assert not any(handler in tree.handlers for handler in logging_env.handlers)
    assert all(handler in tree.handlers for handler in rebuilt.handlers)


# ── TC-LOG-07 ────────────────────────────────────────────────────────────────

def test_TC_LOG_07_unwritable_directory_costs_only_the_file(tmp_path, monkeypatch):
    """AC-042-6 — no raise, no file, and the failure is itself a problem."""
    for name in (LOG_LEVEL_ENV, LOG_PATHS_ENV, LOG_DIR_ENV):
        monkeypatch.delenv(name, raising=False)
    blocked = tmp_path / "logs"
    blocked.write_text("a file where the directory should be")

    state = configure_logging(directory=blocked, force=True)
    try:
        assert state.log_path is None
        assert state.file_error
        get_logger("dicomviewer.test").error("still recorded")
        messages = [p.message for p in recent_problems()]
        assert any("No log file this session" in m for m in messages)
        assert "still recorded" in messages[-1]
    finally:
        reset_logging()


# ── TC-LOG-08 ────────────────────────────────────────────────────────────────

def test_TC_LOG_08_paths_are_replaced_by_a_stable_token(logging_env):
    """AC-042-7 — POSIX and Windows paths out, one stable token per path."""
    posix = "/Volumes/Studies/SMITH^JOHN/scan.dcm"
    windows = r"C:\Studies\SMITH^JOHN\scan.dcm"

    assert redact(f"could not read {posix}") == f"could not read {path_token(posix)}"
    assert path_token(windows) in redact(f"could not read {windows}")
    assert "SMITH" not in redact(f"{posix} and {windows}")

    # Same file, same handle -- two lines about one file must be tied together.
    assert redact(posix) == redact(posix)
    assert redact(posix) != redact("/Volumes/Studies/OTHER/scan.dcm")


# ── TC-LOG-09 ────────────────────────────────────────────────────────────────

def test_TC_LOG_09_non_paths_survive_redaction(logging_env):
    """AC-042-7 — a slash inside a token is not a path, and is left alone."""
    text = "MONOCHROME1/2 and/or a 1/2 ratio at 10:30"
    assert redact(text) == text
    assert redact("Element (0010,0010) VR PN") == "Element (0010,0010) VR PN"


# ── TC-LOG-10 ────────────────────────────────────────────────────────────────

def test_TC_LOG_10_redaction_covers_exception_text_and_tracebacks(logging_env):
    """AC-042-8 — third-party text is redacted by the formatter, not the caller."""
    secret = "/srv/exports/DOE^JANE/IMG0001.dcm"
    try:
        raise FileNotFoundError(f"No such file or directory: '{secret}'")
    except FileNotFoundError:
        get_logger("dicomviewer.test").error("open failed", exc_info=True)

    text = _log_text(logging_env)
    assert "DOE^JANE" not in text
    assert path_token(secret) in text
    assert "Traceback" in text                 # the traceback is still there
    assert "DOE^JANE" not in recent_problems()[-1].message


# ── TC-LOG-11 ────────────────────────────────────────────────────────────────

def test_TC_LOG_11_log_paths_env_turns_redaction_off(tmp_path, monkeypatch):
    """AC-042-9 — the documented escape hatch, off unless explicitly on."""
    monkeypatch.delenv(LOG_LEVEL_ENV, raising=False)
    monkeypatch.setenv(LOG_PATHS_ENV, "1")
    state = configure_logging(directory=tmp_path / "logs", force=True)
    try:
        get_logger("dicomviewer.test").warning("opening /tmp/study/one.dcm")
        assert "/tmp/study/one.dcm" in _log_text(state)
    finally:
        reset_logging()

    monkeypatch.setenv(LOG_PATHS_ENV, "maybe")      # unrecognised reads as off
    assert redact("/tmp/study/one.dcm") == path_token("/tmp/study/one.dcm")


# ── TC-LOG-12 ────────────────────────────────────────────────────────────────

def test_TC_LOG_12_only_warnings_and_worse_are_problems(logging_env):
    """AC-042-10 — the record holds what went wrong, not what merely happened."""
    log = get_logger("dicomviewer.test")
    log.debug("noise")
    log.info("routine")
    log.warning("first")
    log.error("second")

    problems = recent_problems()
    assert [p.message for p in problems] == ["first", "second"]
    assert [p.level for p in problems] == ["WARNING", "ERROR"]
    assert all(p.source == "dicomviewer.test" for p in problems)
    assert all(p.when for p in problems)
    assert logging.getLevelName(PROBLEM_LEVEL) == "WARNING"


# ── TC-LOG-13 ────────────────────────────────────────────────────────────────

def test_TC_LOG_13_problem_record_is_bounded(logging_env):
    """AC-042-10 — a file that fails per element costs bounded memory."""
    log = get_logger("dicomviewer.test")
    for i in range(RECENT_PROBLEMS_LIMIT + 25):
        log.warning("problem %d", i)

    problems = recent_problems()
    assert len(problems) == RECENT_PROBLEMS_LIMIT
    assert problems[-1].message == f"problem {RECENT_PROBLEMS_LIMIT + 24}"
    assert problems[0].message == "problem 25"      # oldest first, earliest dropped


# ── TC-LOG-14 ────────────────────────────────────────────────────────────────

def test_TC_LOG_14_clearing_the_record_leaves_the_log_file(logging_env):
    """AC-042-11 — Clear empties the view's record, never the log."""
    get_logger("dicomviewer.test").warning("keep me on disk")
    clear_problems()
    assert recent_problems() == []
    assert "keep me on disk" in _log_text(logging_env)


# ── TC-LOG-15 ────────────────────────────────────────────────────────────────

def test_TC_LOG_15_dataset_context_names_the_technical_identity(logging_env, tmp_path):
    """AC-042-12 — SOP class, transfer syntax and the device that wrote it."""
    ds = ds_monochrome2()
    ds.Manufacturer = "Topcon"
    ds.ManufacturerModelName = "Maestro2"
    path = _dicom(tmp_path, ds)

    context = describe_dataset(ds, path)
    assert context["SOP Class"].startswith("1.2.840.10008.5.1.4.1.1.7")
    assert "(" in context["SOP Class"]              # the registered name too
    assert "1.2.840.10008.1.2.1" in context["Transfer Syntax"]
    assert context["Manufacturer"] == "Topcon"
    assert context["Model"] == "Maestro2"
    assert context["Photometric"] == "MONOCHROME2"
    assert context["Rows"] == "8" and context["Columns"] == "8"
    assert int(context["Elements"]) == len(ds)
    assert context["Bytes"]
    assert context["File"] == path_token(path)      # the name is not in it


# ── TC-LOG-16 ────────────────────────────────────────────────────────────────

def test_TC_LOG_16_dataset_context_carries_no_identifiers(logging_env):
    """AC-042-13 — an allowlist: patient fields cannot reach a report."""
    ds = ds_min()
    ds.PatientName = "SENTINEL^PATIENT"
    ds.PatientID = "SENTINEL-ID"
    ds.InstitutionName = "SENTINEL CLINIC"
    ds.DeviceSerialNumber = "SENTINEL-SERIAL"
    ds.StudyDate = "20260101"

    rendered = context_summary(describe_dataset(ds))
    assert "SENTINEL" not in rendered
    assert "20260101" not in rendered
    allowed = {"File", "Bytes", "SOP Class", "Transfer Syntax", "Elements"}
    allowed.update(label for label, _ in diagnostics._TECHNICAL_FIELDS)
    assert set(describe_dataset(ds)) <= allowed


# ── TC-LOG-17 ────────────────────────────────────────────────────────────────

def test_TC_LOG_17_dataset_context_tolerates_a_broken_dataset(logging_env):
    """AC-042-14 — the dataset a report is about is the one that raises."""
    context = describe_dataset(ds_bad_element("undecodable_un"))
    assert context["SOP Class"]
    assert "1.2.840.10008.1.2.1" in context["Transfer Syntax"]

    from pydicom.dataset import Dataset
    bare = describe_dataset(Dataset())
    assert bare["SOP Class"] == "not present"
    assert bare["Transfer Syntax"] == "not present"     # no file meta at all
    assert describe_dataset(None)["SOP Class"] == "not present"      # no raise


# ── TC-LOG-18 ────────────────────────────────────────────────────────────────

def test_TC_LOG_18_report_joins_environment_file_and_problems(logging_env, tmp_path):
    """AC-042-15 — the report is About's block plus what 12 adds around it."""
    get_logger("dicomviewer.test").warning("something odd")
    context = describe_dataset(ds_min(), _dicom(tmp_path))

    report = diagnostics_report(context)
    for line in diagnostics_text().splitlines():
        assert line in report                   # About's block, unchanged
    assert f"Log file: {logging_env.log_path}" in report
    assert "Log level: INFO" in report
    assert "Current file:" in report
    assert "SOP Class: " in report
    assert "Recent problems (1):" in report
    assert "something odd" in report


# ── TC-LOG-19 ────────────────────────────────────────────────────────────────

def test_TC_LOG_19_report_without_problems_or_file_says_so(logging_env):
    """AC-042-15 — a quiet session reports quietly rather than omitting a section."""
    report = diagnostics_report()
    assert "Recent problems: none recorded." in report
    assert "Current file:" not in report


# ── TC-LOG-20 ────────────────────────────────────────────────────────────────

def test_TC_LOG_20_excepthook_logs_then_chains(logging_env):
    """AC-042-16 — a crash is logged before the interpreter's hook sees it."""
    seen = []
    original = sys.excepthook
    sys.excepthook = lambda *args: seen.append(args[0])
    try:
        hook = install_excepthook()
        assert install_excepthook() is hook          # installed once, not twice

        hook(ValueError, ValueError("boom"), None)
        assert seen == [ValueError]
        assert "Unhandled ValueError" in recent_problems()[-1].message
        assert recent_problems()[-1].level == "CRITICAL"

        # Ctrl-C is not a crash: it passes through without being reported.
        before = len(recent_problems())
        hook(KeyboardInterrupt, KeyboardInterrupt(), None)
        assert seen == [ValueError, KeyboardInterrupt]
        assert len(recent_problems()) == before
    finally:
        sys.excepthook = original


# ── TC-LOG-21 ────────────────────────────────────────────────────────────────

def test_TC_LOG_21_loggers_stay_inside_the_application_tree(logging_env):
    """AC-042-17 — one level and one set of handlers govern every module."""
    assert get_logger("dicomviewer.app.file_io").name == "dicomviewer.app.file_io"
    assert get_logger("render").name == "dicomviewer.render"
    assert logging.getLogger("dicomviewer").propagate is False


# ── TC-LOG-22 ────────────────────────────────────────────────────────────────

def test_TC_LOG_22_help_menu_opens_the_problems_dialog(qtbot, iso_settings, logging_env,
                                                       monkeypatch):
    """AC-042-18 — the view is reachable from the menu bar."""
    window = _window(qtbot)
    actions = [a for menu in window.menuBar().findChildren(type(window.menuBar().addMenu("x")))
               for a in menu.actions() if isinstance(a, QAction)]
    assert any("Recent" in a.text() and "Problems" in a.text() for a in actions)

    opened = []
    monkeypatch.setattr(ProblemsDialog, "exec", lambda self: opened.append(self))
    monkeypatch.setattr("dicomviewer.app.window.ProblemsDialog", ProblemsDialog)
    window.problems_action.trigger()
    assert len(opened) == 1


# ── TC-LOG-23 ────────────────────────────────────────────────────────────────

def test_TC_LOG_23_dialog_lists_the_record_oldest_first(qtbot, logging_env):
    """AC-042-18 — every recorded problem, with its time, level and source."""
    log = get_logger("dicomviewer.test")
    log.warning("first thing")
    log.error("second thing")

    dialog = ProblemsDialog()
    qtbot.addWidget(dialog)
    assert dialog.table.rowCount() == 2
    assert dialog.table.item(0, 2).text() == "first thing"
    assert dialog.table.item(1, 1).text() == "ERROR"
    assert dialog.table.item(0, 0).text()                    # a timestamp
    assert "dicomviewer.test" in dialog.table.item(0, 2).toolTip()
    assert "2 problems" in dialog.summary_label.text()
    assert str(logging_env.log_path) in dialog.log_label.text()


# ── TC-LOG-24 ────────────────────────────────────────────────────────────────

def test_TC_LOG_24_dialog_empty_state(qtbot, logging_env):
    """AC-042-18 — nothing wrong is stated, not left blank."""
    dialog = ProblemsDialog()
    qtbot.addWidget(dialog)
    assert dialog.table.rowCount() == 0
    assert "No problems" in dialog.summary_label.text()
    assert not dialog.clear_button.isEnabled()


# ── TC-LOG-25 ────────────────────────────────────────────────────────────────

def test_TC_LOG_25_dialog_copies_the_whole_report(qtbot, logging_env, tmp_path):
    """AC-042-19 — one click produces the block a bug report needs."""
    get_logger("dicomviewer.test").warning("a reportable thing")
    context = describe_dataset(ds_min(), _dicom(tmp_path))

    dialog = ProblemsDialog(dataset_context=context)
    qtbot.addWidget(dialog)
    QGuiApplication.clipboard().clear()
    dialog.copy_button.click()

    pasted = QGuiApplication.clipboard().text()
    assert "a reportable thing" in pasted
    assert "Current file:" in pasted
    assert "Python: " in pasted


# ── TC-LOG-26 ────────────────────────────────────────────────────────────────

def test_TC_LOG_26_dialog_clear_empties_the_record(qtbot, logging_env):
    """AC-042-11 — Clear empties the view and the record behind it."""
    get_logger("dicomviewer.test").warning("transient")
    dialog = ProblemsDialog()
    qtbot.addWidget(dialog)
    assert dialog.table.rowCount() == 1

    dialog.clear_button.click()
    assert dialog.table.rowCount() == 0
    assert recent_problems() == []
    assert "transient" in _log_text(logging_env)


# ── TC-LOG-27 ────────────────────────────────────────────────────────────────

def test_TC_LOG_27_opening_a_file_logs_its_context(qtbot, iso_settings, logging_env,
                                                   tmp_path):
    """AC-042-20 — the open is recorded with the file's technical identity."""
    window = _window(qtbot)
    window.load_file(_dicom(tmp_path, ds_monochrome2()))

    text = _log_text(logging_env)
    assert "Opened" in text
    assert "SOP Class=1.2.840.10008.5.1.4.1.1.7" in text
    assert "Photometric=MONOCHROME2" in text
    assert window._dataset_context["SOP Class"]


# ── TC-LOG-28 ────────────────────────────────────────────────────────────────

def test_TC_LOG_28_no_element_value_reaches_the_log(qtbot, iso_settings, logging_env,
                                                    tmp_path, qmb):
    """AC-042-21 — values stay out of the log, and so do file names."""
    qmb()
    ds = ds_min()
    ds.PatientName = "SENTINEL^PATIENT"
    ds.PatientID = "SENTINEL-ID"
    path = _dicom(tmp_path, ds, name="SENTINEL-FILENAME.dcm")

    window = _window(qtbot)
    window.load_file(path)
    window.load_file(str(tmp_path / "SENTINEL-MISSING.dcm"))    # a warning path

    text = _log_text(logging_env)
    assert "SENTINEL" not in text
    assert path_token(path) in text
    assert any("File not found" in p.message for p in recent_problems())


# ── TC-LOG-29 ────────────────────────────────────────────────────────────────

def test_TC_LOG_29_an_edit_logs_the_tag_and_vr_only(qtbot, iso_settings, logging_env,
                                                    tmp_path, monkeypatch):
    """AC-042-21 — the line that says a file was altered names the tag, not the value."""
    from PySide6.QtWidgets import QDialog
    from dicomviewer.app import file_io as fileiomod

    window = _window(qtbot)
    window.load_file(_dicom(tmp_path))
    item, element = _row_with_vr(window, "PN")

    class _Dlg:
        def __init__(self, *a, **k):
            pass

        def exec(self):
            return QDialog.DialogCode.Accepted

        def get_result_value(self):
            return "SENTINEL^EDITED"

    monkeypatch.setattr(fileiomod, "TagEditDialog", _Dlg)
    window._on_edit_requested(element, item)

    text = _log_text(logging_env)
    assert "Edited element" in text
    assert f"VR {element.VR}" in text
    assert "SENTINEL^EDITED" not in text


# ── TC-LOG-30 ────────────────────────────────────────────────────────────────

def test_TC_LOG_30_render_and_decode_failures_become_problems(qtbot, iso_settings,
                                                              logging_env, tmp_path):
    """AC-042-22 — what the viewer reports in place, it also records."""
    window = _window(qtbot)
    window.load_file(_comma_ds_file(tmp_path / "comma.dcm"))

    messages = [p.message for p in recent_problems()]
    # The undecodable DS element the tree reports in red (SRS-013).
    assert any("(0028,1051)" in m for m in messages)
    # ds_min carries no pixel data, so the image panel reports that too.
    assert any("Pixel data could not be decoded" in m for m in messages)


# ── TC-LOG-31 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("path", [
    "/Users/drx/Patients/Doe John 1957/OCT scan.dcm",
    r"C:\Users\clinic\Exports\Jane Smith\rnfl.dcm",
    "/data/Smith, John/a.dcm",
    r"\\server\share\Doe John\a.dcm",
    "~/Patients/Doe John/a.dcm",
])
def test_TC_LOG_31_a_path_with_spaces_or_commas_is_redacted_whole(logging_env, path):
    """AC-042-7 — a folder named after a patient routinely has spaces and commas in it."""
    for text in (f"could not read {path}",
                 f"could not read {path}: InvalidDicomError: bad header",
                 f"No such file or directory: '{path}'"):
        redacted = redact(text)
        assert path_token(path) in redacted
        for name in ("Doe", "John", "Jane", "Smith", "scan"):
            assert name not in redacted
    # The error after the path is the diagnosis, and is kept.
    assert redact(f"could not read {path}: InvalidDicomError: bad header").endswith(
        ": InvalidDicomError: bad header")
    # A path holding a quote is wrapped in the other kind, and still ends at it.
    quoted = redact('''No such file or directory: "/data/O'Brien Mary/a.dcm"''')
    assert "Brien" not in quoted and "Mary" not in quoted


# ── TC-LOG-32 ────────────────────────────────────────────────────────────────

def test_TC_LOG_32_application_paths_are_logged_as_tokens(logging_env, monkeypatch):
    """AC-042-7 — the application's own messages do not leave a path to the backstop."""
    path = "/srv/Doe John/a.dcm"
    assert path_for_log(path) == path_token(path)
    monkeypatch.setenv(LOG_PATHS_ENV, "1")
    assert path_for_log(path) == path


# ── TC-LOG-33 ────────────────────────────────────────────────────────────────

def test_TC_LOG_33_exception_text_keeps_its_diagnosis_but_not_its_values(logging_env):
    """AC-042-21 — a decoder names the value it rejected; the log keeps the rest."""
    element_line = "(0010,0010) Patient's Name                      PN: 'SENTINEL^NAME'"
    assert scrub_values(element_line).endswith("PN: <value>")
    assert scrub_values("Invalid value for VR DS: '1,5'") == "Invalid value for VR DS: <value>"
    assert scrub_values("value is b'SENTINEL'") == "value is <value>"
    assert scrub_values("Can't decode 'SENTINEL'") == "Can't decode <value>"

    log = get_logger("dicomviewer.test")
    error = OSError(f"required argument is not an integer\nfor data_element:\n{element_line}")
    log.error("Could not save %s: %s: %s", "<path:1234abcd>", type(error).__name__, error)
    # Built from variables: a traceback quotes the raising source line, which
    # in the application is code, never a value.
    value, where = "SENTINEL^TRACEBACK", "/srv/exports/DOE^JANE/IMG0001.dcm"
    try:
        raise ValueError(f"Invalid value for VR PN: {value!r} in {where!r}")
    except ValueError:
        log.error("open failed", exc_info=True)

    text = _log_text(logging_env)
    assert "SENTINEL" not in text
    assert "DOE^JANE" not in text
    assert "required argument is not an integer" in text      # the diagnosis
    assert "Invalid value for VR PN: <value>" in text
    assert path_token("/srv/exports/DOE^JANE/IMG0001.dcm") in text
    assert "Traceback" in text
    assert all("SENTINEL" not in p.message for p in recent_problems())


# ── TC-LOG-34 ────────────────────────────────────────────────────────────────

def test_TC_LOG_34_failed_save_and_spaced_folder_leave_no_identifiers(
        qtbot, iso_settings, logging_env, tmp_path, qmb):
    """AC-042-21 — the save that fails on an element names its tag, not its value."""
    calls = qmb()
    folder = tmp_path / "SENTINEL PATIENT, 1957"
    folder.mkdir()
    path = _dicom(folder, name="SENTINEL SCAN.dcm")
    window = _window(qtbot)
    window.load_file(path)
    window.load_file(str(folder / "SENTINEL MISSING.dcm"))       # a warning path

    # A value pydicom cannot encode; its error renders the element, value included.
    element = window._dataset[0x00280010] if 0x00280010 in window._dataset else None
    if element is None:
        window._dataset.add(DataElement(0x00280010, "US", 1))
        element = window._dataset[0x00280010]
    element._value = "SENTINEL^VALUE"
    window._modified = True
    window.save_file()

    text = _log_text(logging_env)
    assert "SENTINEL" not in text
    assert "Could not save" in text and "(0028,0010)" in text
    # The user, who can see the file, is told the whole of it.
    crit = [c for c in calls if c[0] == "critical"]
    assert crit and "SENTINEL^VALUE" in crit[-1][1][2]



# ── TC-LOG-35 .. 37 : hardening (audit P3 item 25) ───────────────────────────

def test_TC_LOG_35_path_tokens_are_keyed_with_the_installation_secret(monkeypatch):
    """An unkeyed digest let a log plus a list of guessed names confirm which
    files had been opened; without the key, a guess cannot be checked."""
    import hashlib

    path = "/Patients/Doe John 1957/scan.dcm"
    unkeyed = hashlib.sha256(path.encode()).hexdigest()[:8]
    monkeypatch.setattr(diagnostics, "_token_key", diagnostics._token_key)
    diagnostics.set_token_key(b"\x01" * 32)
    first = path_token(path)
    assert first == path_token(path)                    # stable for one key
    assert first != f"<path:{unkeyed}>"
    diagnostics.set_token_key(b"\x02" * 32)
    assert path_token(path) != first                    # another install's key


def test_TC_LOG_36_the_key_is_made_once_and_kept_in_the_settings(tmp_path):
    from PySide6.QtCore import QSettings
    from dicomviewer.app.main import TOKEN_KEY_SETTING, _install_token_key

    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    key = _install_token_key(settings)
    assert len(key) == 32
    assert _install_token_key(settings) == key          # the same next session
    assert settings.value(TOKEN_KEY_SETTING) == key.hex()
    settings.setValue(TOKEN_KEY_SETTING, "not hex")      # damaged: made afresh
    assert len(_install_token_key(settings)) == 32


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes")
def test_TC_LOG_37_the_log_is_readable_by_its_owner_only(tmp_path, monkeypatch):
    import os
    import stat

    for name in (LOG_LEVEL_ENV, LOG_PATHS_ENV, LOG_DIR_ENV):
        monkeypatch.delenv(name, raising=False)
    directory = tmp_path / "logs"
    directory.mkdir(mode=0o755)
    old = directory / diagnostics.LOG_FILENAME
    old.write_text("from an earlier version\n")
    os.chmod(old, 0o644)
    try:
        state = configure_logging(directory=directory, force=True)
        assert stat.S_IMODE(directory.stat().st_mode) == 0o700
        assert stat.S_IMODE(state.log_path.stat().st_mode) == 0o600
        handler = next(h for h in state.handlers
                       if isinstance(h, diagnostics._PrivateRotatingFileHandler))
        handler.doRollover()                            # a fresh file after rotation
        assert stat.S_IMODE(state.log_path.stat().st_mode) == 0o600
    finally:
        reset_logging()
