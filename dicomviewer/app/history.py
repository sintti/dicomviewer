"""Undo, redo and the Changes tab, as the window drives them (D7, SRS-080).

Each slot's document keeps its own history. Undo and Redo act on the active
slot; every view follows a step as it follows an edit, and the changed
element becomes the tags panel's current row. The Edit menu, like Save,
exists only in an editing session.
"""

from __future__ import annotations

import dataclasses
import os
import sys

import shiboken6
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QMessageBox

from dicomviewer.app import settings_store as ss
from dicomviewer.app.file_io import OPENED
from dicomviewer.core.history import (
    SECTOR_WHEEL, change_for, edited_paths, location_of, unchanged,
)
from dicomviewer.diagnostics import get_logger
from dicomviewer.platform import key_hint
from dicomviewer.ui.changes_view import EDITING_OFF, NO_FILE, ChangesView

log = get_logger(__name__)

CHANGES = ss.CHANGES_TAB


def _sector_text(value) -> str:
    if isinstance(value, float):
        return f"{value:.2f}"
    return "" if value is None else str(value)


class HistoryMixin:
    """The Edit menu, the Changes tab, and each slot's history."""

    def _setup_changes(self):
        self.changes_view = ChangesView()
        self.bottom_panel.add_tab(CHANGES, "Changes", self.changes_view,
                                  self.changes_view.controls)
        self.changes_view.index_chosen.connect(self.move_history_to)
        self.changes_view.revert_requested.connect(self.revert_file)
        self.edit_menu = None
        self.undo_action = self.redo_action = None
        self.show_changes_action = self.revert_action = None

    def _wire_slot_history(self, slot):
        document = slot.document
        document.stepped.connect(
            lambda change, element: self._after_history_step(slot, change, element))
        document.history.indexChanged.connect(lambda _index: self._history_changed(slot))
        document.history.cleanChanged.connect(lambda _clean: self._history_changed(slot))
        slot.sector_panel.data_modified.connect(
            lambda element: self._on_sector_edited(slot, element))

    # ── The Edit menu ────────────────────────────────────────────────────────

    def _add_edit_menu(self):
        """Build the Edit menu, between File and View: editing sessions only."""
        menu = self.menuBar().addMenu("&Edit")
        self.menuBar().insertMenu(self._view_menu.menuAction(), menu)
        self.edit_menu = menu
        self.undo_action = QAction("&Undo", self)
        self.undo_action.setShortcut(QKeySequence.StandardKey.Undo)
        self.undo_action.triggered.connect(self.undo_edit)
        self.redo_action = QAction("&Redo", self)
        shortcuts = [QKeySequence("Ctrl+Shift+Z")]
        if sys.platform.startswith("win"):
            shortcuts.append(QKeySequence("Ctrl+Y"))
        self.redo_action.setShortcuts(shortcuts)
        self.redo_action.triggered.connect(self.redo_edit)
        self.show_changes_action = QAction("Show &Changes", self)
        self.show_changes_action.setShortcut(QKeySequence("Ctrl+Shift+H"))
        self.show_changes_action.setToolTip("Show this file's changes" + key_hint("Ctrl+Shift+H"))
        self.show_changes_action.triggered.connect(self.show_changes)
        self.revert_action = QAction("Re&vert File…", self)
        self.revert_action.triggered.connect(self.revert_file)
        menu.addAction(self.undo_action)
        menu.addAction(self.redo_action)
        menu.addSeparator()
        menu.addAction(self.show_changes_action)
        menu.addAction(self.revert_action)
        self._show_history_actions()

    def _remove_edit_menu(self):
        """Take the Edit menu, and its shortcuts, out of existence."""
        if self.edit_menu is None:
            return
        self.menuBar().removeAction(self.edit_menu.menuAction())
        for action in (self.undo_action, self.redo_action, self.show_changes_action,
                       self.revert_action):
            action.setParent(None)
        self.edit_menu.setParent(None)
        self.edit_menu = None
        self.undo_action = self.redo_action = None
        self.show_changes_action = self.revert_action = None

    def _show_history_actions(self):
        """Undo and Redo name the active slot's next steps."""
        if self.undo_action is None:
            return
        history = self.document.history
        undo, redo = history.undoText(), history.redoText()
        self.undo_action.setText(f"&Undo {undo}" if undo else "&Undo")
        self.undo_action.setEnabled(history.canUndo())
        self.redo_action.setText(f"&Redo {redo}" if redo else "&Redo")
        self.redo_action.setEnabled(history.canRedo())
        self.revert_action.setEnabled(bool(self.current_file) and self._modified
                                      and self._dataset is not None)

    # ── Moving through the history ───────────────────────────────────────────

    def undo_edit(self) -> bool:
        if not self.editing_enabled or not self.document.history.canUndo():
            return False
        self.document.history.undo()
        return True

    def redo_edit(self) -> bool:
        if not self.editing_enabled or not self.document.history.canRedo():
            return False
        self.document.history.redo()
        return True

    def move_history_to(self, index: int):
        """A Changes row: undo or redo as many steps as it takes."""
        if self.editing_enabled:
            self.document.history.setIndex(index)

    def _after_history_step(self, slot, change, element):
        """Every view of *slot* follows the step; the element becomes current."""
        if slot is not self.active_slot:
            self.activate_slot(slot)
        tree = slot.tag_tree
        item = tree.item_for_path(change.path)
        if item is not None and element is not None:
            if element.VR == "SQ":
                tree.rebuild_sequence(item, element)
            else:
                tree.refresh_row(item, element)
            tree.reapply_filter()
        log.info("History step on element %s", location_of(change.path))
        self._on_document_edited(tree, element)
        item = tree.item_for_path(change.path)
        if item is not None and not self._hidden_by_filter(item):
            tree.show_row(item)
        else:
            tree.clearSelection()           # filtered out: nothing is selected

    def _history_changed(self, slot):
        """The marker, the counts and the marks follow *slot*'s history."""
        document = slot.document
        if not (shiboken6.isValid(slot) and shiboken6.isValid(document.history)):
            return                          # the window is going
        if document.dataset is not None:
            history = document.history
            changes = [history.command(i).change for i in range(history.count())]
            slot.tag_tree.set_edited(edited_paths(
                document.dataset, changes, history.cleanIndex(), history.index()))
        else:
            slot.tag_tree.set_edited(())
        slot.refresh_header()
        if slot is self.active_slot:
            self._show_title()
            self._show_history_actions()
            self._show_changes()

    # ── The edits that make steps ────────────────────────────────────────────

    def _on_sector_edited(self, slot, element):
        """A wheel's value was written into the payload: one step."""
        self.activate_slot(slot)
        last = slot.sector_panel.last_edit
        if last is None or slot.document.dataset is None:
            self._mark_modified(slot.sector_panel, element)
            return
        before, label, old, new = last
        slot.sector_panel.last_edit = None
        if element is not None and unchanged(element, before):
            return                  # the value as it was: no step, not modified
        change = change_for(slot.document.dataset, element, before, SECTOR_WHEEL,
                            before_text=_sector_text(old), after_text=_sector_text(new),
                            label=label)
        if change is not None:
            parts = location_of(change.path).split(" › ")[:-1]
            change = dataclasses.replace(change, location=" › ".join(parts + [label]),
                                         name=label)
        self._mark_modified(slot.sector_panel, element, change)

    # ── The Changes tab ──────────────────────────────────────────────────────

    def show_changes(self):
        """Open the panel on Changes."""
        self.bottom_panel.set_current(CHANGES)
        self.set_bottom_panel_shown(True)
        self._show_changes()

    def _show_changes(self):
        """List the active slot's history, and its count as the tab's badge."""
        if not hasattr(self, "changes_view"):
            return
        document = self.document
        history = document.history
        steps = document.unsaved_steps if document.modified else 0
        self.bottom_panel.set_badge(CHANGES, steps)
        if not self.editing_enabled:
            self.changes_view.show_nothing(EDITING_OFF)
            return
        if document.dataset is None:
            self.changes_view.show_nothing(NO_FILE)
            return
        changes = [history.command(i).change for i in range(history.count())]
        self.changes_view.show_history(changes, history.index(), history.cleanIndex(),
                                       document.saved_at)
        self.changes_view.revert_button.setEnabled(document.modified)

    # ── Revert ───────────────────────────────────────────────────────────────

    def _confirm_revert(self, name: str, steps: int) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Revert File")
        box.setText(f"Revert {name}?")
        count = (f"Your {steps} unsaved change{'' if steps == 1 else 's'} are"
                 if steps > 0 else "Your unsaved changes are")
        if steps == 1:
            count = "Your unsaved change is"
        box.setInformativeText(f"{count} discarded and the file is read again from "
                               "disk. This cannot be undone.")
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        revert = box.addButton("Revert", QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(cancel)
        box.exec()
        return box.clickedButton() is revert

    def revert_file(self) -> bool:
        """Read the file again from disk, after asking once; the history goes."""
        path = self.current_file
        if not path or not self._modified or self._dataset is None:
            return False
        if not self._confirm_revert(os.path.basename(path), self.document.unsaved_steps):
            return False
        self._reverting = True
        try:
            outcome = self.load_file(path, recent=False)
        finally:
            self._reverting = False
        log.info("Reverted the open file: %s", outcome)
        return outcome == OPENED
