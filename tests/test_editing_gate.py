"""SRS-043 — the editing gate (Unit / Widget / Integration / E2E).

Covers the resolver itself, the window built from it in each mode, the three
mutation paths that refuse independently of the commands that reach them, and
the two places the mode is reported: the status bar and the diagnostics report.

The suite runs in an editing session by default (see the ``_editing_session``
fixture in ``conftest.py``), which is what makes every *other* test file a
test of the editing half. This file sets the variable itself, through
``editing_env``, and is the only one that does.

TC-GATE-01 .. TC-GATE-18.
"""

from __future__ import annotations

import dataclasses
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import pydicom
import pytest
from PyQt6.QtCore import QEvent, QPointF, Qt
from PyQt6.QtGui import QAction, QKeySequence, QMouseEvent
from PyQt6.QtWidgets import QInputDialog

from dicomviewer.app import file_io as fileiomod
from dicomviewer.app.window import DicomViewerApp
from dicomviewer.diagnostics import (
    configure_logging, diagnostics_report, recent_problems, reset_logging,
)
from dicomviewer.editing import (
    EDITING_ENV, EditingMode, editing_enabled, editing_mode, resolve_editing,
)
from dicomviewer.sectors.panel import SectorPanel
from dicomviewer.sectors.widgets import RNFL12Widget
from factory import (
    ds_flat_multivr, ds_min, filler_item, rnfl_item, rnfl_payload, topcon_seq,
)

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")

REPO = Path(__file__).resolve().parent.parent


# ── helpers ──────────────────────────────────────────────────────────────────

def _app(qtbot):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    return a


def _save(ds, path):
    ds.save_as(str(path), enforce_file_format=False)
    return str(path)


def _actions(app):
    return {a.text() for a in app.findChildren(QAction)}


def _row(app, tag_text):
    root = app.tag_tree.invisibleRootItem()
    for i in range(root.childCount()):
        if root.child(i).text(0) == tag_text:
            return root.child(i)
    raise AssertionError(f"no row {tag_text}")


def _exploding_dialog(monkeypatch):
    """Install a TagEditDialog that fails the test if it is ever constructed."""
    def _boom(element, parent=None):
        raise AssertionError("the edit dialog was opened in a read-only session")
    monkeypatch.setattr(fileiomod, "TagEditDialog", _boom)


def _press(widget, clock=0.0, frac=0.7):
    """Press the left button at polar (clock° CW from top, frac × radius)."""
    cx, cy, r, _ = widget._geometry()
    theta = math.radians(90 - clock)
    x = cx + frac * r * math.cos(theta)
    y = cy - frac * r * math.sin(theta)
    widget.mousePressEvent(QMouseEvent(
        QEvent.Type.MouseButtonPress, QPointF(x, y), QPointF(x, y),
        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier))


def _rnfl_ds():
    return topcon_seq(filler_item(), rnfl_item(rnfl_payload(total=95.0)))


def _sector_json(panel, item_idx=1):
    """The sector payload as the dataset currently holds it."""
    raw = panel._dataset[0x3F93, 0x101F].value[item_idx][0x3F93, 0x1023].value
    return json.loads(bytes(raw).decode()
                      if isinstance(raw, (bytes, bytearray)) else raw)


def _strip_values(app):
    return {caption.text().rstrip(":"): value.text()
            for caption, value in app.header_strip._cells}


@pytest.fixture
def problem_log(tmp_path):
    """Capture the session's problem record into a temp log directory."""
    state = configure_logging(directory=tmp_path / "logs", force=True)
    yield state
    reset_logging()


def _messages():
    return [problem.message for problem in recent_problems()]


# ── TC-GATE-01 ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("raw,enabled,source", [
    (None, False, "default"),
    ("", False, "default"),
    ("   ", False, "default"),
    ("1", True, "environment"),
    ("true", True, "environment"),
    ("TRUE", True, "environment"),
    ("Yes", True, "environment"),
    (" on ", True, "environment"),
    ("0", False, "environment"),
    ("false", False, "environment"),
    ("NO", False, "environment"),
    ("off", False, "environment"),
])
def test_TC_GATE_01_resolver_reads_the_documented_spellings(raw, enabled, source):
    """AC-043-1 — on only for a recognised truthy value, in any case."""
    mode = resolve_editing(raw)
    assert mode.enabled is enabled
    assert mode.source == source
    assert mode.unrecognised is None      # none of these is a mistake


# ── TC-GATE-02 ───────────────────────────────────────────────────────────────

def test_TC_GATE_02_unrecognised_value_is_off_and_is_reported():
    """AC-043-2 — a value that is neither on nor off names itself."""
    mode = resolve_editing("maybe")
    assert mode.enabled is False
    assert mode.unrecognised == "maybe"
    assert mode.source == "default"
    assert mode.label == "Read-only"


# ── TC-GATE-03 ───────────────────────────────────────────────────────────────

def test_TC_GATE_03_mode_is_read_once(editing_env, monkeypatch):
    """AC-043-3 — the environment is read once; later changes do not apply."""
    assert editing_env("1").enabled is True

    monkeypatch.setenv(EDITING_ENV, "0")        # no reset: this is a live session
    assert editing_enabled() is True
    assert editing_mode() is editing_mode()     # the same resolved object


# ── TC-GATE-04 ───────────────────────────────────────────────────────────────

def test_TC_GATE_04_resolved_mode_is_immutable():
    """AC-043-3 — a mode that could be reassigned could outvote the menus."""
    mode = EditingMode(enabled=False, source="default")
    with pytest.raises(dataclasses.FrozenInstanceError):
        mode.enabled = True
    assert EditingMode(enabled=True, source="environment").label == "Editing enabled"


# ── TC-GATE-05 ───────────────────────────────────────────────────────────────

def test_TC_GATE_05_window_exposes_the_mode_read_only(qtbot, editing_env):
    """AC-043-4 — the session property states the mode and cannot be set."""
    editing_env(None)
    app = _app(qtbot)

    assert app.editing_enabled is False
    with pytest.raises(AttributeError):
        app.editing_enabled = True


# ── TC-GATE-06 ───────────────────────────────────────────────────────────────

def test_TC_GATE_06_read_only_window_has_no_save_commands(qtbot, editing_env):
    """AC-043-5 — absent, not disabled: nothing greyed-out to ask about."""
    editing_env(None)
    app = _app(qtbot)

    assert app.save_action is None and app.save_as_action is None
    assert "&Save" not in _actions(app)
    assert "Save &As…" not in _actions(app)

    save_key = QKeySequence(QKeySequence.StandardKey.Save)
    assert not [a for a in app.findChildren(QAction) if a.shortcut() == save_key]


# ── TC-GATE-07 ───────────────────────────────────────────────────────────────

def test_TC_GATE_07_editing_window_has_them_and_enables_them_on_load(
        qtbot, editing_env, tmp_path):
    """AC-043-10 — the other state of the same construction."""
    editing_env("1")
    app = _app(qtbot)

    assert {"&Save", "Save &As…"} <= _actions(app)
    assert not app.save_action.isEnabled()      # nothing open yet

    app.load_file(_save(ds_min(), tmp_path / "study.dcm"))
    assert app.save_action.isEnabled() and app.save_as_action.isEnabled()


# ── TC-GATE-08 ───────────────────────────────────────────────────────────────

def test_TC_GATE_08_read_only_session_still_reads(qtbot, editing_env, tmp_path):
    """AC-043-11 — the gate withholds mutation, not inspection."""
    editing_env(None)
    path = _save(ds_flat_multivr(), tmp_path / "study.dcm")
    expected = len(pydicom.dcmread(path, force=True))
    app = _app(qtbot)

    app.load_file(path)

    assert app.tag_tree.invisibleRootItem().childCount() == expected
    assert path in app.status_label.text()
    assert _strip_values(app)["Patient"] == "Multi^VR"
    app.tag_tree.filter("Patient")
    assert app.tag_tree.match_count > 0


# ── TC-GATE-09 ───────────────────────────────────────────────────────────────

def test_TC_GATE_09_double_click_is_not_an_edit_gesture(
        qtbot, editing_env, tmp_path, monkeypatch):
    """AC-043-6 — the tree neither asks for an edit nor opens a dialog."""
    editing_env(None)
    _exploding_dialog(monkeypatch)
    app = _app(qtbot)
    app.load_file(_save(ds_min(), tmp_path / "study.dcm"))

    asked = []
    app.tag_tree.edit_requested.connect(lambda *a: asked.append(a))
    app.tag_tree._on_double_click(_row(app, "(0010,0010)"), 3)

    assert asked == []
    assert app._modified is False


# ── TC-GATE-10 ───────────────────────────────────────────────────────────────

def test_TC_GATE_10_edit_dispatch_refuses_on_its_own(
        qtbot, editing_env, tmp_path, monkeypatch, problem_log):
    """AC-043-8 — reached directly, the edit path still refuses, and says so."""
    editing_env(None)
    _exploding_dialog(monkeypatch)
    app = _app(qtbot)
    app.load_file(_save(ds_min(), tmp_path / "study.dcm"))

    row = _row(app, "(0010,0010)")
    element = app._dataset[0x0010, 0x0010]
    app._on_edit_requested(element, row)

    assert str(element.value) == "Synthetic^Test"
    assert app._modified is False
    assert any("read-only" in m for m in _messages())


# ── TC-GATE-11 ───────────────────────────────────────────────────────────────

def test_TC_GATE_11_save_refuses_on_its_own(
        qtbot, editing_env, tmp_path, problem_log):
    """AC-043-8 — the one place bytes are written asks the mode itself."""
    editing_env(None)
    path = _save(ds_min(), tmp_path / "study.dcm")
    before = open(path, "rb").read()
    app = _app(qtbot)
    app.load_file(path)

    # Every save entry point, including the ones no command can reach here.
    app._dataset.PatientID = "CHANGED"
    app._modified = True
    app.save_file()
    app._write_dataset(str(tmp_path / "elsewhere.dcm"))

    assert open(path, "rb").read() == before
    assert not (tmp_path / "elsewhere.dcm").exists()
    assert any("Save refused" in m for m in _messages())


# ── TC-GATE-12 ───────────────────────────────────────────────────────────────

def test_TC_GATE_12_sector_wheel_offers_no_edit(qtbot, editing_env):
    """AC-043-7 — no click signal, and no cursor promising one."""
    editing_env(None)
    widget = RNFL12Widget()
    qtbot.addWidget(widget)
    widget.resize(316, 336)
    widget.set_editable(False)

    clicked = []
    widget.sector_clicked.connect(clicked.append)
    _press(widget, clock=0)

    assert clicked == []
    assert widget.cursor().shape() == Qt.CursorShape.ArrowCursor


# ── TC-GATE-13 ───────────────────────────────────────────────────────────────

def test_TC_GATE_13_sector_write_back_refuses_on_its_own(
        qtbot, editing_env, monkeypatch, problem_log):
    """AC-043-8 — the sector path edits the dataset, so it checks too."""
    editing_env(None)
    panel = SectorPanel(editable=False)
    qtbot.addWidget(panel)
    panel.load_dataset(_rnfl_ds())
    before = _sector_json(panel)

    monkeypatch.setattr(QInputDialog, "getText",
                        staticmethod(lambda *a, **k: ("999", True)))
    modified = []
    panel.data_modified.connect(lambda: modified.append(1))

    panel._on_rnfl_sector_clicked(0)

    assert _sector_json(panel) == before
    assert modified == []
    assert any("read-only" in m for m in _messages())


# ── TC-GATE-14 ───────────────────────────────────────────────────────────────

def test_TC_GATE_14_sector_panel_still_shows_its_values(qtbot, editing_env):
    """AC-043-11 — a read-only panel is still a panel: the numbers are there."""
    editing_env(None)
    panel = SectorPanel(editable=False)
    qtbot.addWidget(panel)

    assert panel.load_dataset(_rnfl_ds()) is True
    assert any(v is not None for v in panel._rnfl_widget._values)


# ── TC-GATE-15 ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("value,label", [(None, "Read-only"), ("1", "Editing enabled")])
def test_TC_GATE_15_status_bar_states_the_mode(qtbot, editing_env, value, label):
    """AC-043-9 — a session is never ambiguous about what it may do."""
    editing_env(value)
    app = _app(qtbot)

    assert app.mode_label.text() == label
    if value is None:
        assert EDITING_ENV in app.mode_label.toolTip()


# ── TC-GATE-16 ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("value,label", [(None, "Read-only"), ("1", "Editing enabled")])
def test_TC_GATE_16_diagnostics_report_names_the_mode(editing_env, value, label):
    """AC-043-12 — "could this session have changed the file?", answered."""
    editing_env(value)
    assert f"Mode: {label}" in diagnostics_report()


# ── TC-GATE-17 ───────────────────────────────────────────────────────────────

def test_TC_GATE_17_startup_logs_the_mode(tmp_path):
    """AC-043-12 — the running application says which mode it started in."""
    stderr = _selftest(tmp_path, editing=None)
    assert "Mode: Read-only (from default)" in stderr


# ── TC-GATE-18 ───────────────────────────────────────────────────────────────

def test_TC_GATE_18_startup_reports_an_unrecognised_value(tmp_path):
    """AC-043-2 — set it wrongly and the application tells you, rather than
    leaving you to hunt for a menu entry that was never built."""
    stderr = _selftest(tmp_path, editing="maybe")
    assert f"Unrecognised {EDITING_ENV} value 'maybe'" in stderr
    assert "Read-only" in stderr


def _selftest(tmp_path, editing) -> str:
    """Start the real application headless through the self-test seam."""
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["DICOMVIEWER_SELFTEST"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["DICOMVIEWER_LOG_DIR"] = str(tmp_path / "logs")
    if editing is None:
        env.pop(EDITING_ENV, None)
    else:
        env[EDITING_ENV] = editing
    result = subprocess.run([sys.executable, "main.py"], cwd=REPO, env=env,
                            capture_output=True, timeout=60)
    assert result.returncode == 0
    return result.stderr.decode("utf-8", "replace")
