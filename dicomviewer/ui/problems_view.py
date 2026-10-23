"""The Problems tab, and the error and warning counts that open it (D1).

What the SRS-046 rules found in the active slot's file: errors first, then
warnings, each in document order. A finding about an element the tags panel
shows can be jumped to; one about the file as a whole, or about an element
that is missing, cannot, and says why.

An empty list is never "no problems": it names how many rules ran and what
they do not check, because nothing here shows that a file conforms.
"""

from __future__ import annotations

from collections.abc import Container

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractItemView, QHBoxLayout, QHeaderView, QLabel,
    QSizePolicy, QStackedWidget, QToolButton, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from dicomviewer.core.validate import ERROR, FILE, WARNING
from dicomviewer.platform import monospace_font
from dicomviewer.ui import theme as themes
from dicomviewer.ui.icons import icon
from dicomviewer.ui.plain_text import plain_tooltip

#: Each severity's icon and the token it is drawn in where that passes.
SEVERITY_ICONS = {ERROR: "error", WARNING: "alert"}
SEVERITY_TOKENS = {ERROR: "error-fg", WARNING: "warning-fg"}

#: The finding a row shows, for the jump and for keeping the current row.
FINDING_ROLE = Qt.ItemDataRole.UserRole
#: Whether the row's finding can be jumped to.
JUMP_ROLE = Qt.ItemDataRole.UserRole + 1

NO_FILE_JUMP = "A finding about the file as a whole: there is no tag to show."
MISSING_JUMP = "The element is missing, so there is no tag to show."
NO_ROW_JUMP = "The tags panel does not list this element, so there is no tag to show."


def counts_text(errors: int, warnings: int) -> str:
    """"2 errors, 5 warnings": the counts, each said separately."""
    return (f"{errors} error{'' if errors == 1 else 's'}, "
            f"{warnings} warning{'' if warnings == 1 else 's'}")


def display_location(location: str) -> str:
    """The location as the panel shows it, a › between the steps."""
    return location.replace(" > ", " › ")


def sorted_findings(findings) -> list:
    """Errors first, then warnings, each in the order the rules found them,
    which is document order."""
    order = {ERROR: 0, WARNING: 1}
    return sorted(findings, key=lambda f: order.get(f.severity, 2))


def _key(finding) -> tuple:
    return (finding.rule, finding.location, finding.message)


class ProblemsTable(QTreeWidget):
    """The findings, four columns. Enter on a row asks for the jump."""

    #: The row's finding.
    jump_requested = Signal(object)

    COLUMNS = ["Severity", "Rule", "Location", "Message"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName(themes.PROBLEMS_TABLE)
        self.setColumnCount(len(self.COLUMNS))
        self.setHeaderLabels(self.COLUMNS)
        self.setRootIsDecorated(False)
        self.setUniformRowHeights(True)
        self.setAllColumnsShowFocus(True)
        self.setMouseTracking(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        header = self.header()
        header.setStretchLastSection(True)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for column, width in enumerate((96, 80, 260)):
            header.resizeSection(column, width)
        self.itemDoubleClicked.connect(lambda item, _column: self._ask(item))

    def _ask(self, item: QTreeWidgetItem | None):
        if item is not None and item.data(0, JUMP_ROLE):
            self.jump_requested.emit(item.data(0, FINDING_ROLE))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._ask(self.currentItem())
            return
        if event.key() == Qt.Key.Key_Escape:
            event.ignore()              # the panel's: back to the slot
            return
        super().keyPressEvent(event)


class ProblemsView(QWidget):
    """The Problems tab's page, and its Errors and Warnings toggles."""

    #: Jump to this finding's element in the active slot's tags panel.
    jump_requested = Signal(object)
    #: The toggles changed: (errors shown, warnings shown).
    filters_changed = Signal(bool, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._findings: list = []
        self._jumpable: Container = ()
        self._result = None

        self.table = ProblemsTable()
        self.table.jump_requested.connect(self.jump_requested)
        mono = monospace_font(12)
        mono.setPixelSize(12)
        self._mono = mono
        # In place of the table when there is nothing to list.
        self.empty = QLabel()
        self.empty.setObjectName(themes.MUTED_TEXT)
        self.empty.setTextFormat(Qt.TextFormat.PlainText)
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.empty.setContentsMargins(12, 10, 12, 10)
        self._stack = QStackedWidget()
        self._stack.addWidget(self.table)
        self._stack.addWidget(self.empty)
        self.footer = QLabel()
        self.footer.setObjectName(themes.PROBLEMS_FOOTER)
        self.footer.setTextFormat(Qt.TextFormat.PlainText)
        self.footer.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._stack, stretch=1)
        layout.addWidget(self.footer)
        self.setFocusProxy(self.table)

        # The tab's controls, which the panel shows right of its tabs.
        self.controls = QWidget()
        row = QHBoxLayout(self.controls)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        self.errors_button = self._toggle("Show errors")
        self.warnings_button = self._toggle("Show warnings")
        for button in (self.errors_button, self.warnings_button):
            button.toggled.connect(self._on_toggled)
            row.addWidget(button)
        self._paint_icons()
        self.show_result(None, "")

    @staticmethod
    def _toggle(name: str) -> QToolButton:
        button = QToolButton()
        button.setCheckable(True)
        button.setChecked(True)
        button.setAutoRaise(True)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        button.setIconSize(QSize(14, 14))
        button.setToolTip(name)
        button.setAccessibleName(name)
        button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        return button

    # ── Filters ───────────────────────────────────────────────────────────────

    @property
    def shows_errors(self) -> bool:
        return self.errors_button.isChecked()

    @property
    def shows_warnings(self) -> bool:
        return self.warnings_button.isChecked()

    def set_filters(self, errors: bool, warnings: bool):
        """Set the toggles, as a previous session left them, without news."""
        for button, on in ((self.errors_button, errors), (self.warnings_button, warnings)):
            button.blockSignals(True)
            button.setChecked(bool(on))
            button.blockSignals(False)
        self._fill()

    def _on_toggled(self, _checked):
        self._fill()
        self.filters_changed.emit(self.shows_errors, self.shows_warnings)

    # ── Contents ──────────────────────────────────────────────────────────────

    def show_result(self, result, sop_class: str, jumpable: Container = (),
                    no_result: str = ""):
        """List *result*'s findings (a ValidationResult, or None).

        *sop_class* names the file's SOP class, for what was not checked.
        *jumpable* holds the paths the tags panel has a row for. With no
        *result*, *no_result* says why there is none.
        """
        self._result = result
        self._findings = sorted_findings(result.findings) if result is not None else []
        self._jumpable = jumpable
        self._sop_class = sop_class or "this SOP class"
        self._no_result = no_result
        errors = result.errors if result is not None else 0
        warnings = result.warnings if result is not None else 0
        self.errors_button.setText(f"Errors {errors}")
        self.warnings_button.setText(f"Warnings {warnings}")
        self.controls.setEnabled(result is not None)
        self._fill()

    @property
    def findings(self) -> list:
        """The findings, in the order listed, filters aside."""
        return list(self._findings)

    def rows(self) -> list[QTreeWidgetItem]:
        return [self.table.topLevelItem(i) for i in range(self.table.topLevelItemCount())]

    def _fill(self):
        current = self.table.currentItem()
        keep = _key(current.data(0, FINDING_ROLE)) if current is not None else None
        result = self._result
        self.table.clear()
        if result is None:
            self.empty.setText(self._no_result or "Nothing to check: no DICOM file is open.")
            self._stack.setCurrentWidget(self.empty)
            self.footer.hide()
            return
        n = result.rules_checked
        if result.incomplete:
            self.footer.setText(
                f"{n} rules checked. {result.incomplete} "
                f"check{'' if result.incomplete == 1 else 's'} could not be completed; "
                "Help › Recent Problems has the details. Required elements are not checked.")
        else:
            self.footer.setText(
                f"{n} rules checked. Required elements for {self._sop_class} are not checked.")
        if not self._findings:
            text = (f"No findings from the {n} rules that were run. Required elements "
                    f"for {self._sop_class} are not checked, so this does not show "
                    "that the file conforms.")
            if result.incomplete:
                text += (f" {result.incomplete} check"
                         f"{' was' if result.incomplete == 1 else 's were'} not completed.")
            self.empty.setText(text)
            self._stack.setCurrentWidget(self.empty)
            self.footer.hide()
            return
        self.footer.show()
        shown = {ERROR: self.shows_errors, WARNING: self.shows_warnings}
        listed = [f for f in self._findings if shown.get(f.severity, True)]
        if not listed:
            self.empty.setText("The findings are hidden: turn on Errors or Warnings "
                               "to list them.")
            self._stack.setCurrentWidget(self.empty)
            return
        self._stack.setCurrentWidget(self.table)
        theme = themes.active_theme()
        icons = {s: icon(name, theme[SEVERITY_TOKENS[s]]) for s, name in SEVERITY_ICONS.items()}
        items = []
        restore = None
        for finding in listed:
            item = QTreeWidgetItem([finding.severity, finding.rule,
                                    display_location(finding.location), finding.message])
            item.setIcon(0, icons.get(finding.severity, icons[WARNING]))
            item.setFont(1, self._mono)
            item.setFont(2, self._mono)
            item.setData(0, FINDING_ROLE, finding)
            jumps = finding.path is not None and finding.path in self._jumpable
            item.setData(0, JUMP_ROLE, jumps)
            if jumps:
                why = "Double-click or press Enter to show the tag."
            elif finding.path is not None:
                why = NO_ROW_JUMP
            elif finding.location == FILE:
                why = NO_FILE_JUMP
            else:
                why = MISSING_JUMP
            for column in range(3):
                item.setToolTip(column, why)
            item.setToolTip(3, plain_tooltip(f"{finding.message}\n\n{why}"))
            items.append(item)
            if keep is not None and _key(finding) == keep:
                restore = item
        self.table.addTopLevelItems(items)
        if restore is not None:
            self.table.setCurrentItem(restore)

    def _paint_icons(self):
        theme = themes.active_theme()
        self.errors_button.setIcon(icon("error", theme["error-fg"]))
        self.warnings_button.setIcon(icon("alert", theme["warning-fg"]))

    def changeEvent(self, event):
        if event.type() == event.Type.PaletteChange:
            self._paint_icons()
            self._fill()
        super().changeEvent(event)


class ProblemCounts(QAbstractButton):
    """The status bar's error and warning counts, which open Problems.

    Drawn in the status bar's own colour: the error and warning colours do
    not pass on the light theme's status bar, so the icons' shapes tell the
    severities apart there, as the words in the tooltip do.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.errors = 0
        self.warnings = 0
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.set_counts(0, 0)

    def set_counts(self, errors: int, warnings: int):
        self.errors, self.warnings = errors, warnings
        text = counts_text(errors, warnings)
        self.setToolTip(f"{text}. Show problems")
        self.setAccessibleName(f"Problems: {text}")
        self.updateGeometry()
        self.update()

    def _font(self) -> QFont:
        font = QFont(self.font())
        font.setPixelSize(12)
        return font

    def sizeHint(self) -> QSize:
        metrics = QFontMetrics(self._font())
        width = 6 + 16 + 4 + metrics.horizontalAdvance(str(self.errors)) + 10 \
            + 16 + 4 + metrics.horizontalAdvance(str(self.warnings)) + 6
        return QSize(width, 22)

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event):
        theme = themes.active_theme()
        ink = theme["status-fg"]
        p = QPainter(self)
        if self.underMouse() or self.isDown():
            p.fillRect(self.rect(), themes.color("hover"))
        p.setFont(self._font())
        p.setPen(themes.color("status-fg"))
        x = 6
        top = (self.height() - 16) // 2
        for name, count in (("error", self.errors), ("alert", self.warnings)):
            icon(name, ink).paint(p, QRect(x, top, 16, 16))
            x += 20
            width = p.fontMetrics().horizontalAdvance(str(count))
            p.drawText(QRect(x, 0, width + 2, self.height()),
                       Qt.AlignmentFlag.AlignVCenter, str(count))
            x += width + 10
        if self.hasFocus():
            p.setPen(themes.color("status-fg"))
            p.drawRect(self.rect().adjusted(0, 0, -1, -1))
        p.end()
