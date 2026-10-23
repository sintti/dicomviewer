"""The Changes tab: the active slot's edit history (D7, SRS-080).

One row for the saved state, then one for each step, oldest first. Steps done
since the saved state wear a filled marker; steps undone stay, muted and in
italics, until a new edit replaces them. Choosing a row moves the history to
it, as Qt's ``QUndoView`` does. The window says which history; this module
only shows it.
"""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QPushButton,
    QStackedWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from dicomviewer.ui import theme as themes
from dicomviewer.ui.plain_text import plain_tooltip

#: The history index a row stands for.
INDEX_ROLE = Qt.ItemDataRole.UserRole
#: The markers: a step done (filled), the saved state and undone steps (hollow).
DONE, HOLLOW = "●", "○"
#: Values longer than this are cut in the cell; the tooltip has them whole.
CELL_LIMIT = 80
COLUMNS = ("", "Time", "Element", "Name", "Before → after", "Made in")

EDITING_OFF = "Editing is off. File › Enable Editing to make changes."
NO_FILE = "Open a DICOM file to see its changes."


def _cut(text: str) -> str:
    return text if len(text) <= CELL_LIMIT else text[:CELL_LIMIT - 1] + "…"


def _hhmm(when: datetime | None) -> str:
    return when.strftime("%H:%M") if when is not None else ""


class ChangesTable(QTreeWidget):
    """The rows; a click, or Enter, moves the history to the row."""

    #: The history index chosen.
    index_chosen = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setColumnCount(len(COLUMNS))
        self.setHeaderLabels(list(COLUMNS))
        self.setRootIsDecorated(False)
        self.setUniformRowHeights(True)
        self.setAllColumnsShowFocus(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.setAccessibleName("Changes")
        header = self.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for column, width in enumerate((28, 56, 220, 180, 320, 110)):
            header.resizeSection(column, width)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.itemClicked.connect(lambda item, _column: self._choose(item))

    def _choose(self, item):
        if item is not None:
            self.index_chosen.emit(item.data(0, INDEX_ROLE))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._choose(self.currentItem())
            return
        if event.key() == Qt.Key.Key_Escape:
            event.ignore()              # the panel's: back to the slot
            return
        super().keyPressEvent(event)


class ChangesView(QWidget):
    """The Changes tab's page, and Revert File… right of the tabs."""

    index_chosen = Signal(int)
    revert_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.controls = QWidget()
        row = QHBoxLayout(self.controls)
        row.setContentsMargins(0, 0, 0, 0)
        self.revert_button = QPushButton("Revert File…")
        self.revert_button.setToolTip("Read the file again from disk, discarding unsaved changes")
        self.revert_button.clicked.connect(self.revert_requested)
        row.addWidget(self.revert_button)

        self.table = ChangesTable()
        self.table.index_chosen.connect(self.index_chosen)
        self.empty = QLabel()
        self.empty.setObjectName(themes.MUTED_TEXT)
        self.empty.setTextFormat(Qt.TextFormat.PlainText)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        self.pages = QStackedWidget()
        self.pages.addWidget(self.table)
        self.pages.addWidget(self.empty)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.pages)
        self.show_nothing(NO_FILE)

    def show_nothing(self, text: str):
        self.table.clear()
        self.empty.setText(text)
        self.pages.setCurrentWidget(self.empty)
        self.revert_button.setEnabled(False)

    def show_history(self, changes, index: int, saved_index: int,
                     saved_at: datetime | None, opened_at: datetime | None = None):
        """List *changes*, the history at *index*, its saved marker at
        *saved_index* (-1 when no state on it is the saved one)."""
        self.revert_button.setEnabled(index != saved_index)
        if not changes:
            self.show_nothing(
                f"No changes since it was saved at {_hhmm(saved_at)}." if saved_at
                else "No changes since the file was opened.")
            return
        table = self.table
        table.blockSignals(True)
        table.clear()
        muted = themes.color("fg-muted")
        marker_ink = themes.color("modified-fg")
        first = QTreeWidgetItem(
            [HOLLOW, _hhmm(saved_at if saved_index == 0 and saved_at else opened_at),
             f"Saved {_hhmm(saved_at)}" if saved_index == 0 and saved_at
             else "Opened from disk", "", "", ""])
        first.setData(0, INDEX_ROLE, 0)
        first.setForeground(0, marker_ink)
        first.setToolTip(0, "The state the file was opened or saved in")
        rows = [first]
        for number, change in enumerate(changes, 1):
            done = number <= index
            before_after = f"{change.before_text} → {change.after_text}"
            item = QTreeWidgetItem([DONE if done else HOLLOW, _hhmm(change.time),
                                    change.location, change.name, _cut(before_after),
                                    change.origin + (f" · saved {_hhmm(saved_at)}"
                                                     if number == saved_index else "")])
            item.setData(0, INDEX_ROLE, number)
            item.setToolTip(4, plain_tooltip(before_after))
            item.setToolTip(2, plain_tooltip(change.location))
            item.setForeground(0, marker_ink)
            item.setToolTip(0, "Done" if done else "Undone: choose it to redo")
            if not done:
                for column in range(1, len(COLUMNS)):
                    item.setForeground(column, muted)
                    font = item.font(column)
                    font.setItalic(True)
                    item.setFont(column, font)
            rows.append(item)
        table.addTopLevelItems(rows)
        table.setCurrentItem(rows[index])
        table.scrollToItem(rows[index])
        table.blockSignals(False)
        self.pages.setCurrentWidget(table)

    def rows(self) -> list[list[str]]:
        """The rows' texts, for a reader or a test."""
        return [[self.table.topLevelItem(i).text(c) for c in range(len(COLUMNS))]
                for i in range(self.table.topLevelItemCount())]
