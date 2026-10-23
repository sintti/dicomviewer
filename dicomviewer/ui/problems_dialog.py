"""The Recent Problems dialog: what went wrong, and something to send.

The user of a file inspector meets trouble as a file that will not open, an
image that will not render or a save that will not complete. Each of those
already says something in place, then disappears the moment the next file is
opened. This dialog is where they accumulate, and the Copy Diagnostics button
is what turns the accumulation into a bug report: the build environment, the
open file's technical identity, and the problems themselves in one block.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QHeaderView, QLabel,
    QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from dicomviewer.diagnostics import (
    clear_problems, current_state, diagnostics_report, recent_problems,
)
from dicomviewer.platform import monospace_font
from dicomviewer.ui.plain_text import plain_label, plain_tooltip


class ProblemsDialog(QDialog):
    """Lists the warnings and errors recorded since the application started."""

    COLUMNS = ["Time", "Level", "Message"]

    def __init__(self, parent=None, dataset_context: dict | None = None,
                 validation: list[str] | None = None):
        super().__init__(parent)
        self._dataset_context = dataset_context or {}
        #: The open file's Validation section (SRS-046), or None.
        self._validation = validation
        self.setWindowTitle("Recent Problems")
        self.setModal(True)

        layout = QVBoxLayout(self)

        self.summary_label = QLabel()
        layout.addWidget(self.summary_label)

        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setFont(monospace_font(11))
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, stretch=1)

        # Where the full history is, for the user who is about to be asked for
        # it. Selectable because the next thing they do with it is paste it.
        self.log_label = plain_label(self._log_location())
        self.log_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        self.log_label.setWordWrap(True)
        layout.addWidget(self.log_label)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.copy_button = buttons.addButton(
            "Copy Diagnostics", QDialogButtonBox.ButtonRole.ActionRole)
        self.copy_button.clicked.connect(self._copy_diagnostics)
        self.clear_button = buttons.addButton(
            "Clear", QDialogButtonBox.ButtonRole.ActionRole)
        self.clear_button.clicked.connect(self._clear)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.reload()
        self.resize(760, 420)

    # ── Contents ──────────────────────────────────────────────────────────────

    def reload(self):
        """Refill the table from the current record, oldest problem first."""
        problems = recent_problems()
        self.table.setRowCount(len(problems))
        for row, problem in enumerate(problems):
            first_line = problem.message.split("\n", 1)[0]
            for column, text in enumerate((problem.when, problem.level, first_line)):
                cell = QTableWidgetItem(text)
                # The message may carry an exception's traceback; the table
                # shows its first line and the tooltip the whole of it, beside
                # the logger the record came from.
                cell.setToolTip(plain_tooltip(f"{problem.source}\n{problem.message}"))
                self.table.setItem(row, column, cell)
        self.table.resizeRowsToContents()

        if problems:
            self.summary_label.setText(
                f"{len(problems)} problem{'' if len(problems) == 1 else 's'} "
                "recorded in this session, oldest first.")
        else:
            self.summary_label.setText(
                "No problems recorded in this session.")
        self.clear_button.setEnabled(bool(problems))

    def _log_location(self) -> str:
        state = current_state()
        if state is None:
            return "Log file: logging is not configured for this session."
        if state.log_path is None:
            return f"Log file: none this session ({state.file_error})."
        return f"Log file: {state.log_path}"

    # ── Actions ───────────────────────────────────────────────────────────────

    def _copy_diagnostics(self):
        """Put the whole report — environment, file, problems — on the clipboard."""
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(diagnostics_report(self._dataset_context, self._validation))

    def _clear(self):
        """Empty the in-memory record. The log file keeps its own copy."""
        clear_problems()
        self.reload()
