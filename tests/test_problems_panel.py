"""SRS-074 — the bottom panel; SRS-046 AC-046-10 to 14 — its Problems tab.

TC-PANEL-01 .. TC-PANEL-07 drive the panel (Widget / Integration);
TC-PROB-01 .. TC-PROB-10 the findings in it, in the status bar, the slot
headers and the tags panel. The design is
``aidocs/design/improvements/D1-validation-panel.md``.
"""

from __future__ import annotations

import pydicom
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from pydicom.dataset import Dataset
from pydicom.sequence import Sequence

from dicomviewer.app import settings_store as ss
from dicomviewer.app.window import DicomViewerApp
from dicomviewer.core.validate import ERROR, WARNING
from dicomviewer.ui import theme as themes
from dicomviewer.ui.bottom_panel import DEFAULT_HEIGHT, MAX_SHARE, MIN_HEIGHT
from dicomviewer.ui.problems_view import (
    JUMP_ROLE, MISSING_JUMP, NO_FILE_JUMP, NO_ROW_JUMP,
)
from dicomviewer.ui.tag_tree import FINDING_ROLE, FINDING_TIP_ROLE
from dicomviewer.ui.tags_panel import HIDDEN, OPEN, RAIL
from factory import ds_min, ds_topcon
from test_validation import _grey, conforming, raw, write

pytestmark = pytest.mark.usefixtures("qapp", "iso_settings")

PROBLEMS = ss.PROBLEMS_TAB


@pytest.fixture
def lenient(monkeypatch):
    """Read as the application does (pydicom's WARN), so a bad DA reaches
    VAL-DA rather than failing to convert."""
    monkeypatch.setattr(pydicom.config.settings, "reading_validation_mode",
                        pydicom.config.WARN)


def _app(qtbot, show=True):
    a = DicomViewerApp()
    qtbot.addWidget(a)
    if show:
        a.resize(1300, 900)
        a.show()
        a.activateWindow()
        qtbot.waitExposed(a)
    return a


def _topcon(tmp_path, name="t.dcm"):
    """Nine findings: META-02 and META-04 errors (about File Meta elements),
    META-01 at File, and six PRIV-01 warnings in and under (3F93,101F)."""
    path = tmp_path / name
    ds_topcon("rnfl").save_as(str(path), enforce_file_format=False)
    return path


def _bad_date(tmp_path, name="d.dcm"):
    """One VAL-DA error, two sequences down; nothing else."""
    inner = Dataset()
    raw(inner, 0x00080020, "DA", b"20240231")               # 31 February
    outer = Dataset()
    outer.ReferencedSeriesSequence = Sequence([Dataset(), inner])
    ds = conforming(ds_min())
    ds.ReferencedStudySequence = Sequence([outer])
    return write(ds, tmp_path / name)


def _clean(tmp_path, name="c.dcm"):
    return write(_grey(), tmp_path / name)


# ── TC-PANEL-01 ──────────────────────────────────────────────────────────────

def test_TC_PANEL_01_hidden_at_first_and_three_ways_to_open_it(qtbot):
    """AC-074-1: hidden on first run; View › Panel (Ctrl+J), the title bar
    toggle after the tags toggle, and Close show and hide it."""
    a = _app(qtbot)
    assert not a.bottom_panel_shown
    action = a.panel_toggle_action
    assert action.shortcut().toString() == "Ctrl+J"
    view = [act for act in a.menuBar().actions() if act.text() == "&View"][0].menu()
    assert action in view.actions()
    bar = a.title_bar.actions()
    assert bar.index(action) == bar.index(a.tags_toggle_action) + 1
    assert not action.icon().isNull()
    action.trigger()
    assert a.bottom_panel_shown and action.isChecked()
    action.trigger()
    assert not a.bottom_panel_shown and not action.isChecked()
    a.toggle_bottom_panel()
    a.bottom_panel.close_button.click()
    assert not a.bottom_panel_shown and not action.isChecked()
    assert a.bottom_panel.current == PROBLEMS
    assert a.bottom_panel.tabs.tabText(0) == "PROBLEMS"


# ── TC-PANEL-02 ──────────────────────────────────────────────────────────────

def test_TC_PANEL_02_open_state_height_and_tab_are_remembered(qtbot, tmp_path):
    """AC-074-2: the next window opens the panel as this one left it."""
    a = _app(qtbot)
    a.load_file(str(_topcon(tmp_path)))
    a.set_bottom_panel_shown(True)
    qtbot.waitUntil(lambda: a.bottom_panel.height() > 0)
    total = sum(a._viewer_column.sizes())
    a._viewer_column.moveSplitter(total - 300, 1)            # dragged to 300 high
    assert a.store.get(ss.PANEL_HEIGHT) == a.bottom_panel.height()
    dragged = a.bottom_panel.height()
    assert abs(dragged - 300) <= a._viewer_column.handleWidth()
    a.problems_view.warnings_button.click()
    a.close()

    b = _app(qtbot)
    assert b.bottom_panel_shown and b.panel_toggle_action.isChecked()
    qtbot.waitUntil(lambda: b.bottom_panel.height() == dragged)
    assert b.bottom_panel.current == PROBLEMS
    assert b.problems_view.shows_errors and not b.problems_view.shows_warnings
    b.set_bottom_panel_shown(False)
    assert b.store.get(ss.PANEL_SHOWN) is False


# ── TC-PANEL-03 ──────────────────────────────────────────────────────────────

def test_TC_PANEL_03_its_height(qtbot):
    """AC-074-3: 260 high at first, never under 120, never over 70% of
    the window."""
    a = _app(qtbot)
    a.set_bottom_panel_shown(True)
    qtbot.waitUntil(lambda: a.bottom_panel.height() == DEFAULT_HEIGHT)
    assert a.bottom_panel.minimumHeight() == MIN_HEIGHT
    assert a.bottom_panel.maximumHeight() == int(a.height() * MAX_SHARE)
    total = sum(a._viewer_column.sizes())
    a._viewer_column.moveSplitter(0, 1)                      # as tall as it goes
    assert a.bottom_panel.height() <= int(a.height() * MAX_SHARE)
    a._viewer_column.moveSplitter(total, 1)                  # as short
    assert a.bottom_panel.height() == MIN_HEIGHT
    a.resize(1300, 700)
    qtbot.waitUntil(lambda: a.bottom_panel.maximumHeight() == int(a.height() * MAX_SHARE))


# ── TC-PANEL-04 ──────────────────────────────────────────────────────────────

def test_TC_PANEL_04_focus(qtbot, tmp_path):
    """AC-074-4: Ctrl+J puts focus in the panel and, closing it, back in the
    slot; Esc in the panel goes back to the slot and leaves it open."""
    a = _app(qtbot)
    a.load_file(str(_topcon(tmp_path)))
    a.tag_tree.setFocus()
    a.panel_toggle_action.trigger()
    assert QApplication.focusWidget() is a.problems_view.table
    QTest.keyClick(a.problems_view.table, Qt.Key.Key_Escape)
    assert a.bottom_panel_shown
    assert QApplication.focusWidget() is a.tag_tree
    a.problems_view.table.setFocus()
    a.panel_toggle_action.trigger()                          # closed, focus out
    assert not a.bottom_panel_shown
    assert QApplication.focusWidget() is a.tag_tree


# ── TC-PANEL-05 ──────────────────────────────────────────────────────────────

def test_TC_PANEL_05_it_describes_the_active_slot(qtbot, tmp_path):
    """AC-074-5: what is listed, and the context named, follow activation."""
    a = _app(qtbot)
    a.set_slot_layout(2)
    a.load_file(str(_topcon(tmp_path)))
    a.activate_slot(a.slots[1])
    assert a.bottom_panel.context.text() == "Slot B · no file"
    assert a.problems_view.findings == []
    a.load_file(str(_clean(tmp_path)))
    assert a.bottom_panel.context.text() == "Slot B · c.dcm"
    assert a.problems_view.findings == []
    a.activate_slot(a.slots[0])
    assert a.bottom_panel.context.text() == "Slot A · t.dcm"
    assert len(a.problems_view.findings) == 9
    assert a.bottom_panel.badge(PROBLEMS) == "9"


# ── TC-PANEL-06 ──────────────────────────────────────────────────────────────

def test_TC_PANEL_06_maximise(qtbot, tmp_path):
    """AC-074-6: maximised, the panel takes the slots' height and the slots
    keep their headers, one slot too; restored, all is as it was."""
    a = _app(qtbot)
    a.load_file(str(_topcon(tmp_path)))
    a.show_problems()
    qtbot.waitUntil(lambda: a.bottom_panel.height() == DEFAULT_HEIGHT)
    a.bottom_panel.maximise_button.click()
    assert a.bottom_panel.maximised
    slot = a.slots[0]
    assert slot.header.isVisible() and not slot.body.isVisible()
    assert a._viewer_column.sizes()[0] == slot.header.height()
    a.bottom_panel.maximise_button.click()
    assert not slot.header.isVisible() and slot.body.isVisible()
    qtbot.waitUntil(lambda: a.bottom_panel.height() == DEFAULT_HEIGHT)
    a.bottom_panel.set_maximised(True)
    a.set_bottom_panel_shown(False)                          # closing restores
    assert not a.bottom_panel.maximised and slot.body.isVisible()


@pytest.mark.parametrize("layout", [4, 3])
def test_TC_PANEL_06b_maximise_with_the_slots_stacked(qtbot, tmp_path, layout):
    """AC-074-6: in a window too narrow for two columns the slots stack; a
    maximised panel still gets all but their headers."""
    a = _app(qtbot)
    a.resize(1100, 700)
    a.set_slot_layout(layout)
    qtbot.waitUntil(lambda: a.slot_grid.stacked)
    a.load_file(str(_topcon(tmp_path)))
    a.show_problems()
    qtbot.waitUntil(lambda: a.bottom_panel.height() == DEFAULT_HEIGHT)
    total = sum(a._viewer_column.sizes())
    a.bottom_panel.set_maximised(True)
    heads = sum(s.header.height() for s in a.slots[:layout]) + (layout - 1)
    assert a._viewer_column.sizes() == [heads, total - heads]
    a.set_slot_layout(2)                                    # fewer headers
    heads = 2 * a.slots[0].header.height() + 1
    assert a._viewer_column.sizes() == [heads, total - heads]
    a.bottom_panel.set_maximised(False)
    qtbot.waitUntil(lambda: a.bottom_panel.height() == DEFAULT_HEIGHT)
    assert all(s.minimumHeight() == 0 or s.minimumHeight() > s.header.height()
               for s in a.slots[:2])


# ── TC-PANEL-07 ──────────────────────────────────────────────────────────────

def test_TC_PANEL_07_where_it_sits(qtbot):
    """AC-074-7: under the slot grid and as wide, over the status bar; the
    tool rail and the explorer keep their full height."""
    a = _app(qtbot)
    a.set_explorer_shown(True)
    a.set_bottom_panel_shown(True)
    qtbot.waitUntil(lambda: a.bottom_panel.height() > 0)
    at = lambda w: w.mapTo(a, QPoint(0, 0))
    grid, panel = a.slot_grid, a.bottom_panel
    assert at(panel).x() == at(grid).x() and panel.width() == grid.width()
    assert at(panel).y() > at(grid).y() + grid.height() - 1
    bottom = at(panel).y() + panel.height()
    assert bottom == at(a.status_bar).y()
    assert at(a.tool_rail).y() == at(grid).y()
    for column in (a.tool_rail, a.explorer):
        assert at(column).y() + column.height() == bottom


# ── TC-PROB-01 ───────────────────────────────────────────────────────────────

def test_TC_PROB_01_the_counts(qtbot, tmp_path):
    """AC-046-10: the status bar's counts, 0 included, and nothing without a
    DICOM file; the slot header's only with a finding; the tab's total."""
    a = _app(qtbot)
    counts = a.problem_counts
    assert not counts.isVisible()
    a.load_file(str(_clean(tmp_path)))
    assert counts.isVisible() and (counts.errors, counts.warnings) == (0, 0)
    assert counts.toolTip() == "0 errors, 0 warnings. Show problems"
    assert a.bottom_panel.badge(PROBLEMS) == ""
    assert (a.slots[0].header.errors, a.slots[0].header.warnings) == (0, 0)
    a.load_file(str(_topcon(tmp_path)))
    assert (counts.errors, counts.warnings) == (2, 7)
    assert counts.toolTip() == "2 errors, 7 warnings. Show problems"
    assert a.bottom_panel.badge(PROBLEMS) == "9"
    a.set_slot_layout(2)
    header = a.slots[0].header
    assert (header.errors, header.warnings) == (2, 7)
    header.repaint()
    assert not header.counts_rect.isEmpty()
    assert "2 errors, 7 warnings" in header.accessibleName()
    assert counts.x() < a.notice_label.x()                   # before the notice
    from PySide6.QtGui import QImage
    png = tmp_path / "p.png"
    image = QImage(4, 4, QImage.Format.Format_RGB32)
    image.fill(0)
    image.save(str(png))
    a.load_file(str(png))
    assert not counts.isVisible()


# ── TC-PROB-02 ───────────────────────────────────────────────────────────────

def test_TC_PROB_02_loading_never_opens_moves_or_focuses(qtbot, tmp_path, monkeypatch):
    """AC-046-11: a file with findings leaves the panel shut, its tab as it
    was and focus where it was; SRS-033's automatic tab choice still works."""
    a = _app(qtbot)
    a.filter_box.setFocus()
    a.load_file(str(_topcon(tmp_path)))
    assert not a.bottom_panel_shown
    assert QApplication.focusWidget() is a.filter_box
    assert a._right_tabs.currentIndex() == 1                # sector analysis
    a.set_bottom_panel_shown(True, focus=False)
    from dataclasses import replace
    monkeypatch.setattr(ss, "PANEL_TAB", replace(ss.PANEL_TAB, choices=(PROBLEMS, "other")))
    a.bottom_panel.add_tab("other", "Other", type(a.problems_view)())
    a.bottom_panel.set_current("other")
    a.filter_box.setFocus()
    a.load_file(str(_bad_date(tmp_path)))
    assert a.bottom_panel.current == "other"
    assert QApplication.focusWidget() is a.filter_box


# ── TC-PROB-03 ───────────────────────────────────────────────────────────────

def test_TC_PROB_03_the_list(qtbot, tmp_path):
    """AC-046-12: errors first, then warnings, each in document order;
    severity by icon and word, rule, location with ›, and the message, whole
    in its tooltip."""
    a = _app(qtbot)
    a.load_file(str(_topcon(tmp_path)))
    view = a.problems_view
    assert [view.table.headerItem().text(c) for c in range(4)] == [
        "Severity", "Rule", "Location", "Message"]
    rows = [(r.text(0), r.text(1), r.text(2)) for r in view.rows()]
    assert rows[:3] == [("Error", "META-02", "(0002,0001)"),
                        ("Error", "META-04", "(0002,0003)"),
                        ("Warning", "META-01", "File")]
    assert [r[2] for r in rows[3:]] == [
        "(3F93,101F)", "(3F93,101F)[0] › (3F93,1020)", "(3F93,101F)[0] › (3F93,1021)",
        "(3F93,101F)[1] › (3F93,1020)", "(3F93,101F)[1] › (3F93,1021)",
        "(3F93,101F)[1] › (3F93,1023)"]
    first = view.rows()[1]
    assert not first.icon(0).isNull()
    assert first.text(3) in first.toolTip(3)
    severities = [f.severity for f in view.findings]
    assert severities == sorted(severities, key=lambda s: s != ERROR)


# ── TC-PROB-04 ───────────────────────────────────────────────────────────────

def test_TC_PROB_04_nothing_found_is_not_a_clean_bill(qtbot, tmp_path):
    """AC-046-13: the empty state names the rules run and what was not
    checked, never conformance; a list has a footer with the same facts."""
    a = _app(qtbot)
    a.load_file(str(_clean(tmp_path)))
    view = a.problems_view
    text = view.empty.text()
    assert view._stack.currentWidget() is view.empty
    assert text.startswith("No findings from the 22 rules that were run.")
    assert "Required elements for Secondary Capture Image Storage are not checked" in text
    assert "does not show that the file conforms" in text
    assert "no problems" not in text.lower()
    a.load_file(str(_topcon(tmp_path)))
    assert view._stack.currentWidget() is view.table and not view.footer.isHidden()
    assert view.footer.text() == ("22 rules checked. Required elements for Secondary "
                                  "Capture Image Storage are not checked.")


def test_TC_PROB_04b_checks_that_could_not_be_completed(qtbot, tmp_path):
    """AC-046-13, AC-046-8: the footer says how many checks did not finish."""
    a = _app(qtbot)
    a.load_file(str(_topcon(tmp_path)))
    a.document.validation.incomplete = 2
    a._describe_findings()
    assert a.problems_view.footer.text() == (
        "22 rules checked. 2 checks could not be completed; Help › Recent Problems "
        "has the details. Required elements are not checked.")


# ── TC-PROB-05 ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("state", [RAIL, HIDDEN])
def test_TC_PROB_05_jump_to_the_tag(qtbot, tmp_path, lenient, state):
    """AC-046-14: Enter selects the element in the tags panel, its ancestors
    expanded and scrolled to, the panel opened; focus stays in the list."""
    a = _app(qtbot)
    a.load_file(str(_bad_date(tmp_path)))
    a.tags_dock.set_state(state)
    a.tag_tree.collapseAll()
    a.show_problems()
    table = a.problems_view.table
    assert QApplication.focusWidget() is table
    table.setCurrentItem(a.problems_view.rows()[0])
    QTest.keyClick(table, Qt.Key.Key_Return)
    assert a.tags_dock.state == OPEN
    row = a.tag_tree.currentItem()
    assert row.text(0) == "(0008,0020)"
    item = row.parent()
    assert item.text(0) == "Item 1" and item.isExpanded()
    assert item.parent().text(0) == "(0008,1115)" and item.parent().isExpanded()
    assert a.tag_tree.visualItemRect(row).intersects(a.tag_tree.viewport().rect())
    assert QApplication.focusWidget() is table


# ── TC-PROB-06 ───────────────────────────────────────────────────────────────

def test_TC_PROB_06_a_filter_that_hides_the_tag(qtbot, tmp_path, lenient):
    """AC-046-14: the filter is cleared and says so, with Restore; the notice
    goes when the filter is edited or the file changes."""
    a = _app(qtbot)
    a.load_file(str(_bad_date(tmp_path)))
    a.filter_box.setText("patient")
    a._apply_filter()
    finding = a.problems_view.findings[0]
    a._jump_to_finding(finding)
    assert a.filter_box.text() == ""
    panel = a.tags_panel
    assert panel.filter_notice.isVisible()
    assert panel.filter_notice_label.text() == "Filter “patient” cleared to show this tag."
    assert a.tag_tree.currentItem().text(0) == "(0008,0020)"
    panel.restore_button.click()
    assert a.filter_box.text() == "patient" and not panel.filter_notice.isVisible()

    a._jump_to_finding(finding)
    assert panel.filter_notice.isVisible()
    a.filter_box.setText("x")                              # edited: gone
    assert not panel.filter_notice.isVisible()
    a.filter_box.setText("patient")
    a._jump_to_finding(finding)
    a.load_file(str(_clean(tmp_path)))                      # another file: gone
    assert not panel.filter_notice.isVisible()
    a.filter_box.setText("")
    a.load_file(str(_bad_date(tmp_path)))
    a._jump_to_finding(finding)                             # not hidden: no notice
    assert not panel.filter_notice.isVisible()


# ── TC-PROB-07 ───────────────────────────────────────────────────────────────

def test_TC_PROB_07_findings_with_no_tag_to_show(qtbot, tmp_path):
    """AC-046-14: a finding at File, about a missing element, or about an
    element the tags panel does not list offers no jump, and says why."""
    a = _app(qtbot)
    a.load_file(str(_topcon(tmp_path)))
    rows = {r.text(1): r for r in a.problems_view.rows()}
    assert rows["META-01"].toolTip(0) == NO_FILE_JUMP
    assert rows["META-02"].toolTip(0) == MISSING_JUMP
    assert rows["META-04"].toolTip(0) == NO_ROW_JUMP
    for rule in ("META-01", "META-02", "META-04"):
        assert not rows[rule].data(0, JUMP_ROLE)
    assert rows["PRIV-01"].data(0, JUMP_ROLE)
    table = a.problems_view.table
    asked = []
    table.jump_requested.connect(asked.append)
    table.setCurrentItem(rows["META-01"])
    QTest.keyClick(table, Qt.Key.Key_Return)
    assert asked == []
    table.setCurrentItem(rows["PRIV-01"])
    QTest.keyClick(table, Qt.Key.Key_Enter)
    assert len(asked) == 1


# ── TC-PROB-08 ───────────────────────────────────────────────────────────────

def test_TC_PROB_08_marks_in_the_tags_panel_follow_edits(qtbot, tmp_path,
                                                        editing_env, lenient):
    """AC-046-14, AC-046-15: a row with findings is marked with the worse
    severity and lists them; after an edit the marks, counts and list follow,
    and the current row stays current."""
    editing_env("1")
    ds = _grey()
    ds.SliceThickness = "1.5"
    ds.StudyDate = "20240101"
    path = write(ds, tmp_path / "e.dcm")
    a = _app(qtbot)
    a.load_file(str(path))
    assert a.problems_view.findings == []
    for tag, bad in ((0x00180050, "n/a"), (0x00080020, "2024-01-01")):
        elem = a._dataset[tag]
        elem._value = bad
        a._mark_modified(a.tag_tree, elem)
    view = a.problems_view
    assert [f.rule for f in view.findings] == ["VAL-DA", "VAL-DS"]
    view.table.setCurrentItem(view.rows()[1])
    rows = a.tag_tree.finding_rows
    row = rows[(0x00180050,)]
    assert row.data(0, FINDING_ROLE) == ERROR
    assert row.data(0, FINDING_TIP_ROLE).startswith("Error VAL-DS: ")
    assert a.problem_counts.errors == 2

    elem = a._dataset[0x00080020]
    elem._value = "20240101"
    a._mark_modified(a.tag_tree, elem)
    assert [f.rule for f in view.findings] == ["VAL-DS"]
    assert view.table.currentItem().text(1) == "VAL-DS"     # kept
    assert set(a.tag_tree.finding_rows) == {(0x00180050,)}
    marked = [r for r in _all_rows(a.tag_tree) if r.data(0, FINDING_ROLE)]
    assert marked == [row]
    assert a.problem_counts.errors == 1 and a.bottom_panel.badge(PROBLEMS) == "1"


def _all_rows(tree):
    out = []

    def walk(item):
        for i in range(item.childCount()):
            out.append(item.child(i))
            walk(item.child(i))
    walk(tree.invisibleRootItem())
    return out


def test_TC_PROB_08b_one_row_two_findings(qtbot, tmp_path):
    """AC-046-14: several findings on one row: the worse severity, all listed."""
    from dicomviewer.core.validate import Finding
    a = _app(qtbot)
    a.load_file(str(_clean(tmp_path)))
    path = (0x00100020,)
    a.tag_tree.set_findings([Finding("VM-01", WARNING, "(0010,0020)", "w", path),
                             Finding("VAL-LEN", ERROR, "(0010,0020)", "e", path)])
    row = a.tag_tree.finding_rows[path]
    assert row.data(0, FINDING_ROLE) == ERROR
    assert row.data(0, FINDING_TIP_ROLE) == "Warning VM-01: w\nError VAL-LEN: e"


# ── TC-PROB-09 ───────────────────────────────────────────────────────────────

def test_TC_PROB_09_errors_and_warnings_toggles(qtbot, tmp_path):
    """AC-046-12: "Errors N" and "Warnings N" hide a severity, and are kept."""
    a = _app(qtbot)
    a.load_file(str(_topcon(tmp_path)))
    view = a.problems_view
    assert view.errors_button.text() == "Errors 2"
    assert view.warnings_button.text() == "Warnings 7"
    view.warnings_button.click()
    assert [r.text(0) for r in view.rows()] == ["Error", "Error"]
    assert a.store.get(ss.PROBLEMS_WARNINGS) is False
    view.errors_button.click()
    assert view.rows() == [] and view._stack.currentWidget() is view.empty
    assert not view.footer.isHidden()
    view.errors_button.click()
    view.warnings_button.click()
    assert len(view.rows()) == 9


# ── TC-PROB-10 ───────────────────────────────────────────────────────────────

def test_TC_PROB_10_counts_open_problems(qtbot, tmp_path):
    """AC-046-10: the status bar's counts toggle the panel on Problems; a
    slot header's activate that slot and open Problems."""
    a = _app(qtbot)
    a.set_slot_layout(2)
    a.load_file(str(_topcon(tmp_path)))
    a.activate_slot(a.slots[1])
    a.problem_counts.click()
    assert a.bottom_panel_shown and a.bottom_panel.current == PROBLEMS
    a.problem_counts.click()
    assert not a.bottom_panel_shown

    header = a.slots[0].header
    header.repaint()
    QTest.mouseClick(header, Qt.MouseButton.LeftButton, pos=header.counts_rect.center())
    assert a.active_slot is a.slots[0]
    assert a.bottom_panel_shown and a.bottom_panel.current == PROBLEMS
    assert a.bottom_panel.context.text() == "Slot A · t.dcm"


# ── The two colours ──────────────────────────────────────────────────────────

def _luminance(color: str) -> float:
    c = QColor(color)

    def channel(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * channel(c.red()) + 0.7152 * channel(c.green()) + 0.0722 * channel(c.blue())


def _contrast(a: str, b: str) -> float:
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_TC_PROB_11_error_and_warning_colours_pass_where_used(qtbot):
    """The D1 tokens: 4.5:1 on chrome-bg and editor-bg in both themes. The
    status bar draws its counts in status-fg instead, which passes there."""
    for theme in themes.THEMES.values():
        for token in ("error-fg", "warning-fg"):
            for ground in ("chrome-bg", "editor-bg"):
                assert _contrast(theme[token], theme[ground]) >= 4.5, (theme.id, token, ground)
        assert _contrast(theme["status-fg"], theme["status-bg"]) >= 4.5
