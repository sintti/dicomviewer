"""The bottom panel, and the findings it and the window show (D1, SRS-046).

The panel sits under the slots and describes the active slot. Its first tab,
Problems, lists what the SRS-046 rules found in that slot's file; the status
bar and each slot's header carry the counts, and each element row the rules
found fault with carries a mark. Activating a finding selects its element in
the tags panel.

Where the panel sits is decided in one place, :meth:`_place_bottom_panel`,
so that moving it is a change to that method alone.
"""

from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QSplitter

from dicomviewer.app import settings_store
from dicomviewer.core.header import sop_class_name
from dicomviewer.ui.bottom_panel import MAX_SHARE, MIN_HEIGHT, BottomPanel
from dicomviewer.ui.problems_view import ProblemCounts, ProblemsView
from dicomviewer.ui.tags_panel import OPEN

PROBLEMS = settings_store.PROBLEMS_TAB
#: Qt's QWIDGETSIZE_MAX: no maximum height.
_NO_MAXIMUM = 16777215


class ProblemsMixin:
    """Builds, places and drives the bottom panel and the findings."""

    def _setup_bottom_panel(self):
        """Build the panel, its Problems tab, and the status bar's counts."""
        self.bottom_panel = BottomPanel()
        self.problems_view = ProblemsView()
        self.bottom_panel.add_tab(PROBLEMS, "Problems", self.problems_view,
                                  self.problems_view.controls)
        self.bottom_panel.close_requested.connect(lambda: self.set_bottom_panel_shown(False))
        self.bottom_panel.escape_pressed.connect(self._focus_active_slot)
        self.bottom_panel.maximise_toggled.connect(self._on_panel_maximised)
        self.bottom_panel.tab_changed.connect(
            lambda key: self.store.set(settings_store.PANEL_TAB, key))
        self.problems_view.jump_requested.connect(self._jump_to_finding)
        self.problems_view.filters_changed.connect(self._on_problem_filters)
        self.problem_counts = ProblemCounts()
        self.problem_counts.clicked.connect(self._on_counts_clicked)
        self.problem_counts.hide()
        #: The filter a jump took off, for Restore; None when there is none.
        self._cleared_filter: str | None = None
        self._clearing_filter = False

    def _place_bottom_panel(self):
        """Put the panel under the slot grid, as wide as it, and above the
        status bar; the explorer and the tool rail keep their full height.

        The one place that decides where the panel goes (D1's recommended
        placement): the slot grid and the panel share a vertical splitter,
        which takes the grid's place in the viewer row.
        """
        self._viewer_column = QSplitter(Qt.Orientation.Vertical)
        self._viewer_column.setChildrenCollapsible(False)
        self._viewer_column.addWidget(self.slot_grid)
        self._viewer_column.addWidget(self.bottom_panel)
        self._viewer_column.setStretchFactor(0, 1)
        self._viewer_column.setStretchFactor(1, 0)
        self._viewer_column.splitterMoved.connect(self._on_panel_dragged)
        self.bottom_panel.hide()
        self._viewer_row.addWidget(self._viewer_column, stretch=1)

    # ── Showing and hiding ────────────────────────────────────────────────────

    @property
    def bottom_panel_shown(self) -> bool:
        return not self.bottom_panel.isHidden()

    def set_bottom_panel_shown(self, shown: bool, focus: bool = True,
                               remember: bool = True):
        """Show or hide the panel: Ctrl+J, View › Panel, the title bar.

        With *focus*, focus goes into the panel as it opens, and back to the
        active slot as it closes if it was in the panel.
        """
        shown = bool(shown)
        was_in_panel = self._focus_in_panel()
        if not shown and self.bottom_panel.maximised:
            self.bottom_panel.set_maximised(False)
        self.bottom_panel.setVisible(shown)
        self.panel_toggle_action.setChecked(shown)
        if shown:
            self._clamp_bottom_panel()
            self._size_bottom_panel()
            self._refresh_differences()     # compared only while it is open
            if focus:
                self.bottom_panel.focus_page()
        elif focus and was_in_panel:
            self._focus_active_slot()
        if remember:
            self.store.set(settings_store.PANEL_SHOWN, shown)

    def toggle_bottom_panel(self):
        self.set_bottom_panel_shown(not self.bottom_panel_shown)

    def show_problems(self):
        """Open the panel on Problems."""
        self.bottom_panel.set_current(PROBLEMS)
        self.set_bottom_panel_shown(True)

    def _on_counts_clicked(self):
        """The status bar's counts toggle the panel on Problems."""
        if self.bottom_panel_shown and self.bottom_panel.current == PROBLEMS:
            self.set_bottom_panel_shown(False)
        else:
            self.show_problems()

    def _focus_in_panel(self) -> bool:
        widget = self.focusWidget()
        while widget is not None:
            if widget is self.bottom_panel:
                return True
            widget = widget.parentWidget()
        return False

    def _focus_active_slot(self):
        """Focus back on the active slot: its tags if open, else its file."""
        if self.tags_dock.state == OPEN and self.tag_tree.isVisible():
            self.tag_tree.setFocus(Qt.FocusReason.OtherFocusReason)
        else:
            self.file_strip.focus_current()

    # ── Size ──────────────────────────────────────────────────────────────────

    def _clamp_bottom_panel(self):
        """At most MAX_SHARE of the window's height, unless maximised."""
        if not self.bottom_panel.maximised:
            self.bottom_panel.setMaximumHeight(
                max(MIN_HEIGHT, int(self.height() * MAX_SHARE)))

    def _size_bottom_panel(self):
        """Give the open panel the height it was last dragged to."""
        height = min(self.store.get(settings_store.PANEL_HEIGHT),
                     self.bottom_panel.maximumHeight())
        total = sum(self._viewer_column.sizes())
        if total > 0:
            self._viewer_column.setSizes([max(total - height, 0), height])

    def _on_panel_dragged(self, _pos, _index):
        height = self._viewer_column.sizes()[1]
        if not self.bottom_panel.maximised and height >= MIN_HEIGHT:
            self.store.set(settings_store.PANEL_HEIGHT, height)

    def _on_panel_maximised(self, maximised: bool):
        """Maximised, the panel takes the slots' height; they keep their
        headers, to choose which slot it describes."""
        self.slot_grid.set_folded(maximised)
        for slot in self.slots[:self.slot_layout]:
            slot.show_header(maximised or self.slot_layout > 1)
        if maximised:
            self.bottom_panel.setMaximumHeight(_NO_MAXIMUM)
            self._fit_folded_slots()
        else:
            self.slot_grid.setMinimumHeight(0)
            self._clamp_bottom_panel()
            self._size_bottom_panel()

    def _fit_folded_slots(self):
        """Under a maximised panel, the slot grid is as tall as its headers in
        the arrangement in force (side by side, or stacked), and the panel
        has the rest."""
        grid = self.slot_grid.widget()
        for slot in self.slots:             # laid out now, for their new height
            slot.layout().activate()
        grid.layout().activate()
        heads = grid.minimumSizeHint().height()
        # As short as the headers: a scroll area would keep room for more.
        self.slot_grid.setMinimumHeight(heads)
        total = sum(self._viewer_column.sizes())
        self._viewer_column.setSizes([heads, max(total - heads, 0)])

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "bottom_panel"):
            if self.bottom_panel.maximised:
                self._fit_folded_slots()
            else:
                self._clamp_bottom_panel()

    def _restore_bottom_panel(self):
        self.bottom_panel.set_current(self.store.get(settings_store.PANEL_TAB))
        self.problems_view.set_filters(self.store.get(settings_store.PROBLEMS_ERRORS),
                                       self.store.get(settings_store.PROBLEMS_WARNINGS))
        self.set_bottom_panel_shown(self.store.get(settings_store.PANEL_SHOWN),
                                    focus=False, remember=False)

    def showEvent(self, event):
        super().showEvent(event)
        # Sized once the window has its height: before, the splitter has none.
        if self.bottom_panel_shown:
            self._clamp_bottom_panel()
            self._size_bottom_panel()

    def _on_problem_filters(self, errors: bool, warnings: bool):
        self.store.set(settings_store.PROBLEMS_ERRORS, errors)
        self.store.set(settings_store.PROBLEMS_WARNINGS, warnings)

    # ── The findings ──────────────────────────────────────────────────────────

    def _mark_findings(self, slot=None):
        """Mark the rows of *slot*'s tags (the active one's by default) that
        its findings are about, and say so wherever the counts are shown."""
        slot = slot or self.active_slot
        result = slot.document.validation
        slot.tag_tree.set_findings(result.findings if result is not None else ())
        slot.refresh_header()
        if slot is self.active_slot:
            self._describe_findings()
        self._differences_changed(slot)     # either file of the pair (D5)

    def _describe_findings(self):
        """The status bar's counts, the Problems tab and the panel's context,
        for the active slot."""
        slot = self.active_slot
        doc = slot.document
        result = doc.validation
        self.problem_counts.setVisible(result is not None)
        if result is not None:
            self.problem_counts.set_counts(result.errors, result.warnings)
        if not doc.path:
            why = f"No file is open in slot {slot.letter}."
        elif doc.dataset is None:
            why = f"{doc.label or 'This file'} has no DICOM elements to check."
        else:
            why = ("The checks could not be run on this file; Help › Recent "
                   "Problems has the details.")
        self.problems_view.show_result(
            result, sop_class_name(doc.dataset) if doc.dataset is not None else "",
            jumpable=slot.tag_tree.finding_rows, no_result=why)
        self.bottom_panel.set_badge(PROBLEMS, len(result.findings) if result is not None else 0)
        name = os.path.basename(doc.path) if doc.path else "no file"
        self.bottom_panel.set_context(f"Slot {slot.letter} · {name}")

    def _jump_to_finding(self, finding):
        """Select *finding*'s element in the active slot's tags panel.

        The panel opens if it is a rail or hidden; a filter that hides the
        row is taken off, and the notice under it offers it back. Focus
        stays in the Problems table, to walk on to the next finding.
        """
        if finding is None or finding.path is None:
            return
        tree = self.tag_tree
        item = tree.item_for_path(finding.path)
        if item is None:
            return
        if self.tags_dock.state != OPEN:
            self.tags_dock.reveal()
        if self._hidden_by_filter(item):
            cleared = self.filter_box.text()
            self._clearing_filter = True
            try:
                self.filter_box.setText("")
                self._apply_filter()
            finally:
                self._clearing_filter = False
            self._cleared_filter = cleared
            self.tags_panel.show_filter_notice(cleared)
        tree.show_row(item)

    @staticmethod
    def _hidden_by_filter(item) -> bool:
        while item is not None:
            if item.isHidden():
                return True
            item = item.parent()
        return False

    def _restore_filter(self):
        """The notice's Restore: the filter the jump took off goes back."""
        cleared = self._cleared_filter
        self._forget_cleared_filter()
        if cleared:
            self.filter_box.setText(cleared)

    def _forget_cleared_filter(self):
        """The filter was edited, or the file changed: the notice goes."""
        self._cleared_filter = None
        for slot in self.slots:
            slot.tags_panel.show_filter_notice(None)

    def _move_filter_notice(self, old, new):
        """The notice follows the filter to the active slot's panel."""
        old.tags_panel.show_filter_notice(None)
        new.tags_panel.show_filter_notice(self._cleared_filter)

